#!/usr/bin/env python3
"""The check "a source works", and the state of a region.

Python:  works(source, ads, today, check, ...)    the result of one test of one source
         record(source, results, today, country)  save the tests of a source in its entry
         region_state(items), count(items)        the state of a region from its saved tests
         save_state(pack, today, country)         find the state of a pack and save it
         page_live(check, url, closed), item_live(ad, today), from_links(address, links)
Command: source_works.py state PACK COUNTRY       save the state of the pack and print it

This file makes no request by itself. `check` is the page reader of scripts/job_fetch.py
(make_check): it refuses each address that must not be read, and it stops after a block.

A source works when one test of it has each of these clauses:
    ads       at least 5 different ads for the tested job
    region    at least 80% of them are in the region
    first     at least 3 of the first 5 are for the searched job
    live      3 opened ads are live
    address   the search address comes from the links of the site

One test is one search for one job: a common job, or a title of the user (own=True). The ads
are the jobs that the reader gave, in the order of the source. Setup adds two marks to each
ad: "in_region" (the place of the ad is in the region) and "for_job" (the ad is for the
searched job). An ad with no mark does not count for that clause. Two ads with the same
address are one ad.

The rules:
- Live, for an ad with a page: the page is read, the site answers 200, and the text of the
  page holds no closed word of the pack (region.<pack>.closed_words). A page that is gone,
  that says closed, or that cannot be read is not live. The check opens the ads in the order
  of the source, stops at 3 live ads, and opens 5 pages at most.
- Live, for an item of a feed or an API: an item with the full ad text ("jd") counts as an
  opened ad, and no page is read. It is live when it is in the feed of today and its closing
  date, if the feed gives one, has not passed. An item with no text is opened as a page.
- No age limit is set. The date of each ad is recorded ("dates"), also the date of an old ad.
- The search address is never guessed: it is the address of a link of the site, with another
  search word. The host, the path and the names of the query are the ones of that link. With
  another address the test fails, and no page is opened.
- A source with no search by word (search=False: a feed, an employer board, a list) is tested
  on what it returns: the ads that count are only those for the titles of the user
  ("for_job"). The clauses first and address do not apply.
- List only (list_only=True): the source permits its list and not its ad pages. No ad page of
  the source is opened. An ad counts as live only at the own address of the employer
  ("employer_url", on another host than the source), and only when that address is permitted
  and the ad is live there. This holds also for an item with the full ad text.
- A search that needs a form (form=True): the state is "needs a reader". There is no form
  reader, no form is sent, and nothing is opened.
- No page is opened when another clause fails. One case is different: a test with a title
  of the user opens its ads also when it has too few of them, because one live ad for the
  title counts for the state of the region ("own_titles"). It opens none with a guessed address.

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

ADS, IN_REGION, FIRST, FOR_JOB, LIVE = 5, 0.8, 5, 3, 3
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
    scheme, host and path, and the same names in the query."""
    def form(url):
        try:
            parts = urllib.parse.urlsplit(url if isinstance(url, str) else "")
            names = sorted(name for name, _ in urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
            return parts.scheme, sources._host(url), parts.path, names
        except ValueError:
            return None

    wanted = form(address)
    return bool(wanted and wanted[1]) and any(form(link) == wanted for link in links)


def _different(ads):
    """The ads with an address, each address one time, in the order of the source."""
    found = {}
    for ad in ads:
        if isinstance(ad, dict) and isinstance(ad.get("url"), str) and ad["url"]:
            found.setdefault(urllib.parse.urldefrag(ad["url"]).url, ad)
    return list(found.values())


def works(source, ads, today, check, closed=(), search=True, address=None, links=(), list_only=False, form=False,
          own=False, feed=None):
    """The result of one test: the state, each clause (None: it does not apply, or it was not
    tested), the number of ads, the live sample links and the date of each ad. feed=True: the
    ads are the items of an API also when the source has no field "feed" or "ats" (a reader of
    the optional part)."""
    result = {"state": "needs a reader", "clauses": {}, "ads": 0, "samples": [], "dates": [],
              "list_only": bool(list_only), "own_titles": False}
    if form:
        return result
    items = _different(ads)
    if not search:
        items = [ad for ad in items if ad.get("for_job") is True]
    clauses = {
        "address": from_links(address, links) if search else None,
        "ads": len(items) >= ADS,
        "region": bool(items) and sum(ad.get("in_region") is True for ad in items) >= IN_REGION * len(items),
        "first": sum(ad.get("for_job") is True for ad in items[:FIRST]) >= FOR_JOB if search else None,
        "live": None,
    }
    result.update(clauses=clauses, ads=len(items), dates=[ad.get("posted") or "" for ad in items])
    if clauses["address"] is not False and (own or all(value is not False for value in clauses.values())):
        feed = ("feed" in source or "ats" in source) if feed is None else feed
        host, live, opened = sources._host(source.get("address")), [], 0
        for ad in items:
            if len(live) == LIVE:
                break
            if feed and ad.get("jd") and not list_only:
                open_, url = item_live(ad, today), ad["url"]
            else:
                url = ad.get("employer_url") if list_only else ad["url"]
                if (list_only and sources._host(url) in (None, host)) or opened == OPENED:
                    continue
                opened += 1
                open_ = page_live(check, url, closed)
            if open_:
                live.append((url, ad))
        clauses["live"] = len(live) == LIVE
        result["samples"] = [url for url, _ in live]
        result["own_titles"] = bool(own) and any(ad.get("for_job") is True for _, ad in live)
    result["state"] = "works" if all(value is not False for value in clauses.values()) else "fails"
    return result


def record(source, results, today, country):
    """Save the tests of one source in its entry: the test date, the country of the test, the
    number of ads, the sample links, the state and the date of each ad."""
    best = max(results, key=lambda r: (r["state"] == "works", r["state"] == "needs a reader", r["ads"]))
    source.update(tested=today.isoformat(), country=country.upper(), ads=best["ads"], samples=best["samples"])
    source["test"] = {"state": best["state"], "list_only": best["list_only"], "dates": best["dates"],
                      "own_titles": any(r["own_titles"] for r in results)}


def _platform(source):
    for field in ("platform", "ats"):
        if isinstance(source.get(field), str) and source[field].strip():
            return field, source[field].strip().casefold()
    return "host", sources._host(source.get("address"))


def count(items):
    """The numbers of the rule "ready": the platforms with a working source, those of them
    that are local with allowed access or on by default, and those where the titles of the user gave a live ad."""
    found = {}
    for source in items:
        status = source.get("status", {}).get(source.get("reader"))
        test = source.get("test")
        if isinstance(test, dict) and test.get("state") == "works" and sources.on(status):
            marks = found.setdefault(_platform(source), set())
            default = status.get("by_default") is True
            site = default and set(COUNTRY_SITES) & set((sources._host(source.get("address")) or "").split("."))
            if (source.get("local") is True and (sources.allowed_access(status) or default)) or site:
                marks.add("local")
            if test.get("own_titles") is True:
                marks.add("own_titles")
    return {"working": len(found), **{mark: sum(mark in marks for marks in found.values()) for mark in ("local", "own_titles")}}


def region_state(items):
    numbers = count(items)
    if all(numbers[name] >= least for name, least in READY.items()):
        return "ready"
    return "limited" if numbers["working"] else "by hand only"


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
