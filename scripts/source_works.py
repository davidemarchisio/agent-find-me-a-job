#!/usr/bin/env python3
"""The check "a source works", and the state of a region.

Python:  works(source, ads, today, check, ...)    the result of one test of one source
         record(source, result, today, country)   save the test of a source in its entry
         tested(items)                            how many sites passed, and why the others did not
         count_line(items)                        the one count of the sites, for each screen of the user
         region_state(items), count(items)        the state of a region from its saved tests
         save_state(pack, today, country)         find the state of a pack and save it
         follow_search(read, today)               the sources follow the scores that a search gave their ads
         page_live(check, url, closed), item_live(ad, today), from_links(address, links)
Command: source_works.py state PACK COUNTRY       save the state of the pack and print it

This file makes no request by itself. `check` is the page reader of scripts/job_fetch.py
(make_check): it refuses each address that must not be read. A page that the site refuses gives its status, and the
next page is read.

The rule, in one sentence (RULE): a source works when it gave at least one open ad in your
region for one of your titles.

The ads are the jobs that the reader gave, in the order of the source. Setup adds two marks to
each ad: "in_region" (the place of the ad is in the region) and "for_job" (the ad is for a title
of the user). An ad with both marks fits. How many other ads the source gave does not count: the
search drops them. Two ads with the same address are one ad. A test that fails has its cause in
one plain line ("why").

The rules:
- Live, for an ad with a page: the page is read, the site answers 200, and the text of the
  page holds no closed word of the pack (region.<pack>.closed_words). A page that is gone,
  that says closed, or that cannot be read is not live. The check opens the ads in the order
  of the source, stops at the first live ad, and opens 5 pages at most.
- Live, for an item of a feed or an API: an item with the full ad text ("jd") counts as an
  opened ad, and no page is read. It is live when it is in the feed of today and its closing
  date, if the feed gives one, has not passed. An item with no text is opened as a page.
- No age limit is set. The date of each ad is recorded ("dates"), also the date of an old ad.
- The search address of a website is never guessed: it is the address of a link of the site,
  with another search word (links). The host, the path and the names of the query are the ones
  of that link. The search word can be a part of the path ({q}): the path is compared without it. With another address the test fails, and no page is opened. An interface for
  programs (a feed, an API, an employer board) has no such link: links=None.
- List only (list_only=True): the source permits its list and not its ad pages. No ad page of
  the source is opened. An ad counts as live only at the own address of the employer
  ("employer_url", on another host than the source), and only when that address is permitted
  and the ad is live there. This holds also for an item with the full ad text.
- A search that needs a form (form=True): the state is "needs a reader". There is no form
  reader, no form is sent, and nothing is opened.

The state of a region, from the tests that are saved in the sources of the pack:
    ready          at least 3 sources work, at least 2 of them are local to the country with
                   allowed access or on by default, and the titles of the user gave a live ad
                   on at least 2
    limited        at least 1 source works, and the region is not ready
    by hand only   no source works
- A source counts only when its reader type is on (scripts/sources.py).
- Local is the mark "local": true of a source: setup sets it for a source of the country.
  A source with no mark is global, so a region is never ready with only global sources.
- Allowed access is the state allowed. A source that the user switched on counts as working,
  and never as local with allowed access. A reader that setup switched on by default (the mark
  "by_default" of its status: a reader of the five large sites, or a job site of the shared pack
  that an agent in a browser reads) counts as local when its entry has the mark "local". Its
  state stays as it is: unclear or forbidden.
- One such reader counts as local with no mark in its entry: the reader of a site of
  COUNTRY_SITES. Such a site has one site for each country, and the reader searches the site
  of the country of the pack: each ad that it gives has its link on that site. A site with one
  address and one list for each country (LinkedIn) is not in the list.
- Sources on one platform count as one. The platform is the field "platform" of a source,
  or its ATS, or its host.
- The state is saved as sources.<pack>.state with the date and the country of the test. It
  is the state of the region of one user on one date.
- The state follows a search (follow_search). A source that is on works from then on, whatever its
  test said, when one of its ads reached the limit of a job card (job_pass.THRESHOLD). Its test names
  that search as its cause. An ad that the search dropped does not count.
- A source that works by its test and whose ads got scores, none of which reached that limit, does
  not count for "ready" (the field "reached" of the source is false). Before its first score, its test
  counts. This rule switches no source off and stops no search, and it never makes a region "by hand
  only": such a region is "limited".

Test: python3 scripts/test_source_works.py
"""
import datetime as dt
import html
import re
import sys
import urllib.parse

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402
import sources  # noqa: E402

RULE = "A source works when it gave at least one open ad in your region for one of your titles."
COUNT = "Job sites that the search reads: {read}. Passed their test: {passed}. Did not pass: {failed}. Not tested: {untested}."
NO_CAUSE = "its test is from an earlier version: test it again"
OPENED = 5  # the pages that one test opens at most
READY = {"working": 3, "local": 2, "own_titles": 2}
COUNTRY_SITES = ("indeed",)  # a part of the host name, between two dots, as in sources.RESTRICTED
HIDDEN = re.compile(r"<!--.*?-->|<(script|style|template)\b.*?</\1\s*>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")


def _plain(text):
    """The text of a page that a reader sees, in one form: no script data, no tag, one space."""
    text = html.unescape(TAG.sub(" ", HIDDEN.sub(" ", text if isinstance(text, str) else "")))
    return " ".join(text.split()).casefold()


def page_live(check, url, closed=()):
    """True when the page of the ad was read and the ad is open. A page that cannot be read
    is not confirmed: it is not live."""
    try:
        status, text = check(url)
    except Exception:  # refused, blocked or dead: each is a "no"
        return False
    text = _plain(text)
    return status == 200 and not any(" ".join(word.split()).casefold() in text for word in closed if word.strip())


def item_live(ad, today):
    """True for an item in the feed of today with no closing date that has passed."""
    day = today.isoformat()
    return ad.get("read", day) == day and (not ad.get("deadline") or ad["deadline"] >= day)


def from_links(address, links):
    """True when the search address is a link of the site with another search word: the same
    scheme, host and path, and the same names in the query. A {q} in the path stands for one word of the link."""
    def form(url):
        try:
            parts = urllib.parse.urlsplit(url if isinstance(url, str) else "")
            names = sorted(name for name, _ in urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
            return parts.scheme, sources._host(url), parts.path, names
        except ValueError:
            return None

    wanted = form(address)
    if not (wanted and wanted[1]):
        return False
    path = re.compile("[^/]+".join(map(re.escape, wanted[2].split("{q}"))))
    return any(found and found[:2] == wanted[:2] and found[3] == wanted[3] and path.fullmatch(found[2])
               for found in map(form, links))


def _different(ads):
    """The ads with an address, each address one time, in the order of the source."""
    found = {}
    for ad in ads:
        if isinstance(ad, dict) and isinstance(ad.get("url"), str) and ad["url"]:
            found.setdefault(urllib.parse.urldefrag(ad["url"]).url, ad)
    return list(found.values())


def works(source, ads, today, check, closed=(), address=None, links=None, list_only=False, form=False, feed=None, given_all=None):
    """The result of one test (RULE): the state, the cause of a "fails" in one line, the number
    of ads that fit, the live sample link and the date of each ad that fits. links: the links of
    the site, for a website whose search address must be one of them. feed=True: the ads are the
    items of an API also when the source has no field "feed" or "ats" (a reader of the optional part).
    given_all: the number of ads that the site gave before the title filter of its reader, None when the
    reader does not count them. So the cause says if the site gave no ad, or ads of other jobs only."""
    result = {"state": "needs a reader", "why": "", "ads": 0, "samples": [], "dates": [],
              "list_only": bool(list_only), "own_titles": False}
    if form:
        return result
    given = _different(ads)
    fits = [ad for ad in given if ad.get("for_job") is True and ad.get("in_region") is True]
    result.update(state="fails", ads=len(fits), dates=[ad.get("posted") or "" for ad in fits])
    if not (links is None or from_links(address, links)):
        result["why"] = "the search address is no link of the website"
    elif not given and not given_all:
        result["why"] = "it gave no ad"
    elif not fits:
        jobs, places = (sum(ad.get(mark) is True for ad in given) for mark in ("for_job", "in_region"))
        count = max(len(given), given_all or 0)
        result["why"] = f"it gave {count} ad{'s' if count > 1 else ''}, none for your titles and places"
        if given:
            of = f"Of the {len(given)} that the test judged" if count > len(given) else "Of these"
            result["why"] += f". {of}: {jobs} for your titles, {places} in your region, none with both"
    else:
        feed = ("feed" in source or "ats" in source) if feed is None else feed
        host, opened = sources._host(source.get("address")), 0
        for ad in fits:
            if feed and ad.get("jd") and not list_only:
                open_, url = item_live(ad, today), ad["url"]
            else:
                url = ad.get("employer_url") if list_only else ad["url"]
                if (list_only and sources._host(url) in (None, host)) or opened == OPENED:
                    continue
                opened += 1
                open_ = page_live(check, url, closed)
            if open_:
                result.update(state="works", own_titles=True, samples=[url])
                break
        else:
            result["why"] = f"{len(fits)} of its ads fit, and none of them could be opened as an open ad"
    return result


def record(source, result, today, country):
    """Save the test of one source in its entry: the test date, the country of the test, the number of
    ads that fit, the sample link, the state with its cause, and the date of each ad."""
    source.update(tested=today.isoformat(), country=country.upper(), ads=result["ads"], samples=result["samples"])
    source["test"] = {name: result[name] for name in ("state", "why", "list_only", "dates", "own_titles")}


def sites(items):
    """{the name of a site in small letters: "" (it passed its test), the cause (it did not), None (no test)}: each
    site that is on. Two saved lists of one site are one site, and it passed when one of its lists passed."""
    found = {}
    for source in items:
        test = source["test"] if isinstance(source.get("test"), dict) else {}
        if sources.no_reader(source) or not sources.on(source.get("status", {}).get(source.get("reader"))):
            continue
        site = (source.get("name") or sources._host(source.get("address"))).casefold()
        result = {"works": "", "fails": test.get("why") or NO_CAUSE}.get(test.get("state"))
        if found.get(site) is None or result == "":
            found[site] = result
    return found


def tested(items):
    """(the number of sites that passed, [(name, cause)] of the sites that did not): see sites."""
    names = {name.casefold(): name for name in (s.get("name") or sources._host(s.get("address")) for s in items)}
    found = sites(items)
    return list(found.values()).count(""), [(names[site], why) for site, why in found.items() if why]


def count_line(items):
    """The one count of the sources for the user. Each command prints this line, so no two counts differ."""
    found = list(sites(items).values())
    passed, untested = found.count(""), found.count(None)
    return COUNT.format(read=len(found), passed=passed, failed=len(found) - passed - untested, untested=untested)


def _platform(source):
    for field in ("platform", "ats"):
        if isinstance(source.get(field), str) and source[field].strip():
            return field, source[field].strip().casefold()
    return "host", sources._host(source.get("address"))


def count(items):
    """The numbers of the rule "ready": the platforms with a working source, those of them
    that are local with allowed access or on by default, and those where the titles of the user gave a live ad.
    low: the platforms that passed their test only, because no scored ad of them reached the limit of a job card."""
    found, low = {}, set()
    for source in items:
        status = source.get("status", {}).get(source.get("reader"))
        test = source.get("test")
        if isinstance(test, dict) and test.get("state") == "works" and sources.on(status):
            if source.get("reached") is False:
                low.add(_platform(source))
                continue
            marks = found.setdefault(_platform(source), set())
            default = status.get("by_default") is True
            site = default and set(COUNTRY_SITES) & set((sources._host(source.get("address")) or "").split("."))
            if (source.get("local") is True and (sources.allowed_access(status) or default)) or site:
                marks.add("local")
            if test.get("own_titles") is True:
                marks.add("own_titles")
    return {"working": len(found), **{mark: sum(mark in marks for marks in found.values()) for mark in ("local", "own_titles")},
            "low": len(low - found.keys())}


def region_state(items):
    numbers = count(items)
    if all(numbers[name] >= least for name, least in READY.items()):
        return "ready"
    return "limited" if numbers["working"] or numbers["low"] else "by hand only"


def save_state(pack, today, country):
    """Find the state of the region from the sources of the pack and save it with the date
    and the country of the test."""
    if not isinstance(country, str) or not re.fullmatch(r"[A-Za-z]{2}", country):
        raise settings.SettingsError("not saved, the country is not a code of two letters")
    items = sources.load(pack)
    state = region_state(items)
    for name, value in (("country", country.upper()), ("date", today.isoformat()),
                        ("working", str(count(items)["working"])), ("state", state)):
        settings.set(f"sources.{pack}.state.{name}", value)
    return state


def follow_search(read, today):
    """The state of a pack follows the scores of a search. read: {pack: {address: (the number of ads that the search
    scored, True when an ad of the source reached the limit of a job card in this search or an earlier one)}}. A source
    that is on and has such an ad works from now on, also when it did not pass its test. A source with scored ads and
    none that reached the limit keeps its test, and it does not count for "ready". A source that gave no ad stays as it
    is: one search proves nothing. It gives (the names of the sources that work now and did not before, the names of
    the sources that passed their test and do not count from now on)."""
    changed, low = [], []
    for pack, counts in read.items():
        items, new = sources.load(pack), False
        for source in items:
            n, reached = counts.get(source.get("address"), (0, False))
            if not n or not sources.on(source.get("status", {}).get(source.get("reader"))):
                continue
            test = source["test"] if isinstance(source.get("test"), dict) else {}
            name = source.get("name") or sources._host(source.get("address"))
            if source.get("reached") is not reached:
                source["reached"], new = reached, True
                if not reached and test.get("state") == "works":
                    low.append(name)
            if reached and test.get("state") != "works":
                source["test"] = {"list_only": False, "dates": [], **test, "state": "works", "own_titles": True,
                                  "why": f"a search found {n} ad{'s' if n > 1 else ''} for your titles and places on it on {today.isoformat()}"}
                source["tested"] = today.isoformat()
                changed.append(name)
                new = True
        if new:
            settings.set(f"sources.{pack}.sources", items)
            try:
                save_state(pack, today, settings.get(f"sources.{pack}.state.country"))
            except settings.SettingsError:  # no setup test saved a state yet: the status reads the state from the sources
                pass
    return changed, low


def main(args):
    if args[:1] != ["state"] or len(args) != 3:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        print(save_state(args[1], dt.date.today(), args[2]))
    except (sources.SourcesError, settings.SettingsError) as error:
        print(f"source_works: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"source_works: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
