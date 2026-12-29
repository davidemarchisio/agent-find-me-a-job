#!/usr/bin/env python3
"""The script reader for Indeed, Glassdoor and LinkedIn: one search through the library JobSpy. No login.

JobSpy is not a part of this repo and not a part of the base install. It is installed, not
copied: install_script_reader.py installs it, and only when one of these readers is on
(they are on by default, and the user can switch each off). This file imports it inside a search and nowhere else. Its notice is
THIRD-PARTY.md of this folder.

Commands: the search of the system runs the file with the name of a source, indeed.py or
          glassdoor.py. Each of them calls main() of this file. The reader linkedin.py calls
          reach() for the first part of its search, and reads the open titles itself:
              search PACK DAYS   one status line as JSON {"status", "error"}, then one line
                                 for each job: company, title, location, url, posted, jd
              test PACK DAYS     the same, for the test of setup: the first title only, and
                                 conditions.TEST_JOBS jobs
              page URL           {"status", "text"} of the page of one job on a host of the
                                 source, as JSON. Exit 3: refused, with no request or after a
                                 refusal of the site. Exit 1: each other problem.
Python:   search(source, items, titles, days, words, skip, names, codes)   (status, error, leads)
          page(source, items, url)                                  (status, text)
          reach(...)                                                 the same, and the titles that
                                                                    the library did not reach
          switched_on(items, source)                                True when the reader is on
          rows(source, records)                                     the jobs of one answer of the library
          main(source, args)

The status of a search:
    ok        it was read. When the site refused a part of the searches, the error text says so
    off       this reader is off: the user switched it off, or setup did not write it. No request
    blocked   the site refused each search of this run, and no job was read
    failed    each other problem, also a library that is not installed

The search of each of the three sites works in one way: one call of the
library for each title, with the place and the country of the pack, ROWS jobs, the age in
hours, and the ad texts on. The library sends the requests itself, so they do not go through
a door of conditions.py. The eight conditions hold here in this way:
1. No login. The library gets the options of OPTIONS and no other. None of them carries a
   login, a cookie or a session, and conditions.check_options() reads each name.
2. This file asks for a refused search in no other way, and a refusal does not end the search. When the library reports
   a refusal for a list (status 401, 403 or 429), that title is left out and the next title
   is asked. The same call is not made a second time. A refusal for one ad text leaves that
   job with no ad text. A refusal stops no source for the day, and a search has no limit of
   the day: the next search asks again. linkedin.py has a second way: also after a refusal here,
   it runs one guest search of the same site for that title.
3. No proxy. The proxy option of the library is never passed, and check_options() refuses it.
   The library would also read a proxy from the environment: search() removes these variables
   first, so each request goes direct. No certificate file and no client name is passed.
4. Volume. One search is one call of the library for each title of the user, and two calls
   are at least conditions.WAIT seconds apart. In one call the library asks for the list,
   and for the ad texts in requests of its own: for LinkedIn one request for each job. The
   command waits conditions.WAIT seconds before it ends. This is true for the version of the
   library that script-reader-requirements.txt names. Another version is refused.
5. Own use only. The leads go to the caller and to no other place.
6. The status stays true. The search runs only when the reader type api is on for a source
   of that name in the pack: on by default, or switched on by the user. The state stays forbidden.
7. The client name. This is the one named exception: the library sends its own
   client forms. For Indeed it presents itself as the phone app of the site. For Glassdoor it
   copies the network signature of a browser. For LinkedIn it sends the client name of a
   browser. The fixed text of each source says so. This file passes no client name and cannot change these forms.
8. No contact data. From each job the reader takes six fields and drops each other field,
   also the list of email addresses that the library makes from an ad text. The ad text
   itself stays as the site gave it: it is the public text of the ad.

The link of a lead of each of the three sites is the link to the ad at the employer when the
site gives one, with no utm part. With none it is the job page of the site. The place of a
Glassdoor job with work at home is the region name of the site and the country of the search.

The read of one page (page URL) is for the expiry check and for a lead with no ad text: the
job page of the site of a lead that has no link to the employer. It does not use the library.
It is one plain request through a door of conditions.py, with the client name of the system,
and only when the robots.txt of the host permits the address. A 404 or a 410 says that the
ad is gone. A refusal of the site leaves the role as it is.

The ad text: "jd" holds it as HTML. A job whose ad text did not come has "jd" null. For
LinkedIn, linkedin.py then asks for the ad text of such a job itself.

Test: python3 optional/restricted-sources/test_script_reader.py
"""
import datetime
import importlib.metadata
import json
import os
import re
import sys
import time
import urllib.parse

sys.dont_write_bytecode = True  # a command writes nothing in this folder
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conditions  # noqa: E402  (it adds the folder scripts to the path)
import fetch_ats  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

READER = "api"
SOURCES = ("indeed", "glassdoor", "linkedin")  # the sources of this reader
PLACES = {"uk": "United Kingdom", "usa": "United States"}  # the place of a search, where it is not the country name of the library
PACKAGE = "python-jobspy"  # the name of the library in the package index
REQUIREMENTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "script-reader-requirements.txt")
ROWS = 50  # the jobs of one call for one title
DIRECT = SOURCES  # the sources whose lead takes the link to the ad at the employer first: each of the three
# The names of the regions that a site uses for jobs with work at home, in lower case: one for each country of the site.
REMOTE = {"glassdoor": ("home office", "heimarbeit", "trabalho remoto")}
REFUSAL = re.compile(r"status code (401|403|429)\b")  # in the error text of the library
NETWORK = ("http_proxy", "https_proxy", "all_proxy")  # the proxy variables of the environment, in lower case
# The name of the library for a country code of a pack, for a pack with no country name that the library knows.
CODES = {"DE": "germany", "GB": "uk", "US": "usa", "DK": "denmark", "FI": "finland", "NO": "norway", "SE": "sweden"}
INSTALL = "the library of this reader is not installed: run python3 optional/restricted-sources/install_script_reader.py run"


def pinned():
    """The one version of the library that this reader runs with."""
    with open(REQUIREMENTS, encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and not line.startswith("#")]
    name, _, version = lines[0].partition("==") if len(lines) == 1 else ("", "", "")
    if name != PACKAGE or not version:
        raise ValueError("the requirements file must name one fixed version of the library")
    return version


def _library():
    """(the search function of the library, the country names that it knows)."""
    try:
        installed = importlib.metadata.version(PACKAGE)
    except importlib.metadata.PackageNotFoundError:
        raise ImportError(INSTALL) from None
    if installed != pinned():
        raise ImportError(INSTALL + " (another version is installed)")
    import jobspy  # noqa: PLC0415 - only here: the base install and each other file never import it
    import jobspy.model  # noqa: PLC0415
    return jobspy.scrape_jobs, {country.value for country in jobspy.model.Country}


def switched_on(items, source):
    """True when the reader type api is on for a source of this name, by default or by the switch of the user."""
    return any(one.get("reader") == READER and source in (sources._host(one.get("address")) or "").split(".")
               and sources.covered(items, one["address"], READER) for one in items)


def _plain_link(url):
    """The link with no utm part in its query, so that one ad keeps one link."""
    parts = urllib.parse.urlsplit(url)
    query = [(key, value) for key, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=True) if not key.startswith("utm_")]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def rows(source, records, place=""):
    """The jobs of one answer of the library. A job with no title, no company or no link is left
    out. Six fields are taken, and each other field is dropped.
    The link, for a source of DIRECT (each of the three): the link to the ad at the employer when
    the site gives one. For a job with no link to the employer: the job page on a host of the source.
    The place, for the source of REMOTE: the site names its jobs with work at home by a region
    of its own with the country of that region, which is not the country of the search. Such a
    place becomes the region and `place`, the country of the search."""
    for row in records:
        if not isinstance(row, dict):
            continue
        text = lambda key, row=row: row[key].strip() if isinstance(row.get(key), str) else ""  # noqa: E731
        posted = row.get("date_posted")
        posted = posted.isoformat()[:10] if isinstance(posted, datetime.date) else text("date_posted")[:10]
        link = text("job_url")
        if not (link.startswith("https://") and source in (sources._host(link) or "").split(".")):
            link = ""
        direct = _plain_link(text("job_url_direct")) if source in DIRECT else ""
        if urllib.parse.urlsplit(direct).scheme in ("http", "https") and sources._host(direct):
            link = direct
        where = text("location")
        region = where.split(",")[0].strip()
        if source in REMOTE and place and region.lower() in REMOTE[source]:
            where = f"{region}, {place}"
        if text("title") and text("company") and link:
            yield {"company": text("company"), "title": text("title"), "location": where, "url": link,
                   "posted": posted if sources.DATE.fullmatch(posted) else None, "jd": text("description") or None}


def _call(scrape, source, options):
    """One call of the library: (its jobs, its error text, its warnings as one text)."""
    answer = scrape(**options)
    notes = getattr(answer, "attrs", None) or {}
    return (answer.to_dict("records"), str(notes.get("errors", {}).get(source) or ""),
            " ".join(map(str, notes.get("warnings", {}).get(source) or ())))


def reach(source, items, titles, days, words=(), skip=(), names=(), library=_library, today=None, sleep=time.sleep,
          environ=os.environ, codes=(), texts=True, most=ROWS):
    """(status, error, leads, open) of one search. open: the titles that the library did not
    reach. names: the country names of the pack. codes: its country codes, for a pack with no
    name that the library knows. The search is for one country: the first one that the library
    knows. A search that the site refuses, or that fails, is left out, and the next title is
    asked: the leads of each other title are given. today is not used: a search has no limit
    of the day. texts=False: the library reads the lists only. most: the jobs of one call."""
    leads, left, refused, failed = {}, list(titles), [], 0
    done = lambda status, error: (status, error, list(leads.values()), list(left))  # noqa: E731
    try:
        if source not in SOURCES or not switched_on(items, source):
            raise conditions.Refused("this reader is off")
        for name in [name for name in environ if name.lower() in NETWORK]:
            del environ[name]  # condition 3: the library reads no network setting of the environment, also not when it loads
        scrape, countries = library()
        country = next((name for name in [*(str(n).lower() for n in names), *(CODES.get(str(c).upper(), "") for c in codes)]
                        if name in countries), None)
        if not country or not titles:
            return done("failed", "the library knows no country of this pack" if titles else "no title")
        for number, title in enumerate(titles):
            if number:
                sleep(conditions.WAIT)
            place = PLACES.get(country, country.title())
            options = {"site_name": source, "search_term": title, "location": place,
                       "country_indeed": country, "results_wanted": most, "hours_old": days * 24,
                       "description_format": "html", "fetch_description": bool(texts), "verbose": 0}
            conditions.check_options(options)
            try:
                records, error, _ = _call(scrape, source, options)
            except Exception:  # noqa: BLE001 - the code of another project: this title is left out, the next is asked
                failed += 1
                continue
            for lead in rows(source, records, place):
                if fetch_ats.on_track(lead["title"], words or titles, skip):
                    leads.setdefault(lead["url"], lead)
            refusal = REFUSAL.search(error)
            if refusal:  # the site refused this list: the title stays open, and the next title is asked
                refused.append(refusal[1])
            elif error:
                failed += 1  # its text can hold a part of a page: it is not passed on
            else:
                left.remove(title)
    except conditions.Refused as error:
        return done("off", str(error))
    except ImportError as error:
        return done("failed", str(error) if str(error).startswith(INSTALL) else "ImportError")
    except Exception as error:  # noqa: BLE001 - the code of another project: each error ends the search
        return done("failed", type(error).__name__)
    notes = [f"the site refused {len(refused)} of {len(titles)} searches (status {', '.join(sorted(set(refused)))})"] if refused else []
    notes += [f"the library reported an error for {failed} of {len(titles)} searches"] if failed else []
    if len(left) < len(titles) or leads:
        return done("ok", "; ".join(notes))
    return done("blocked" if refused else "failed", "; ".join(notes))


def search(source, items, titles, days, *more, **named):
    """(status, error, leads) of one search: reach() with no list of the open titles."""
    return reach(source, items, titles, days, *more, **named)[:3]


def page(source, items, url, **door):
    """(status, text) of the page of one job on a host of the source: for the expiry check, and
    for a lead with no ad text. 404 and 410 say that the ad is gone. One plain request through a
    door of conditions.py, with the client name of the system, after the robots.txt of the host
    permitted the address. It raises conditions.Refused when the reader is off, when the address
    is on another host, or when robots.txt does not permit it, and conditions.Blocked when the
    site refused the request."""
    ask = conditions.door(items, source, READER, **door)

    def get(address):
        status, text = ask(address)
        return status, text.encode()

    if not robots.permitted(url, False, get):
        raise conditions.Refused(robots.refusal(url))
    return ask(url)


def main(source, args):
    optional = fetch_ats._optional
    try:
        if args[:1] in (["search"], ["test"]) and len(args) == 3 and args[2].isdigit() and int(args[2]) > 0:
            pack, titles, more = args[1], optional("profile.targets.titles", []), {}
            if args[0] == "test":
                titles, more = titles[:1], {"most": conditions.TEST_JOBS}
            try:
                status, error, leads = search(
                    source, sources.load(pack), titles, int(args[2]),
                    optional("profile.targets.title_words", []), optional("profile.targets.skip_words", []),
                    optional(f"region.{pack}.country_names", []), codes=optional(f"region.{pack}.countries", []), **more)
            finally:
                time.sleep(conditions.WAIT)  # the next request is a new call of this file: the wait is here
            print(json.dumps({"status": status, "error": error}))
            for lead in leads:
                print(json.dumps(lead))
            return 0
        if args[:1] == ["page"] and len(args) == 2:
            try:
                status, text = page(source, sources.load_all(), args[1])
            finally:
                time.sleep(conditions.WAIT)  # the next read is a new call of this file: the wait is here
            print(json.dumps({"status": status, "text": text}))
            return 0
    except PermissionError as error:  # Blocked and Refused
        print(source + ":", error, file=sys.stderr)
        return 3
    except (sources.SourcesError, settings.SettingsError, OSError, ValueError) as error:
        print(source + ":", type(error).__name__, file=sys.stderr)
        return 1
    print(__doc__.strip(), file=sys.stderr)
    return 2
