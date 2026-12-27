#!/usr/bin/env python3
"""The script reader for Indeed, Glassdoor and LinkedIn: one search through the library JobSpy. No login.

JobSpy is not a part of this repo and not a part of the base install. It is installed, not
copied: install_script_reader.py installs it, and only when one of these readers is on
(they are on by default, and the user can switch each off). This file imports it inside a search and nowhere else. Its notice is
THIRD-PARTY.md of this folder.

Commands: the search of the system runs the file with the name of a source, indeed.py or
          glassdoor.py. Each of them calls main() of this file. The reader linkedin.py calls
          reach() for the lists of its search, and reads the ad texts and the open titles itself:
              search PACK DAYS   one status line as JSON {"status", "error"}, then one line
                                 for each job: company, title, location, url, posted, jd
              page URL           always exit 3: this reader reads no page of one job
Python:   search(source, items, titles, days, words, skip, names, codes)   (status, error, leads)
          reach(...)                                                 the same, and the titles that
                                                                    the library did not reach.
                                                                    texts=False: the lists only
          switched_on(items, source)                                True when the reader is on
          rows(source, records)                                     the jobs of one answer of the library
          main(source, args)

The status of a search:
    ok        it was read
    done      the one search of today was made before: no request
    off       this reader is off: the user switched it off, or setup did not write it. No request
    blocked   the site refused a request, today or in this run: no new request
    failed    each other problem, also a library that is not installed

The library sends the requests itself, so they do not go through a door of conditions.py. The
eight conditions hold here in this way:
1. No login. The library gets the options of OPTIONS and no other. None of them carries a
   login, a cookie or a session, and conditions.check_options() reads each name.
2. A block is a "no". When the library reports a refusal (status 401, 403 or 429), for a
   list or for one ad text, the source is stopped for that day, for each reader of it. Each
   other error of the library ends the search too. No new try: the one search of the day is
   taken. The library reports a refusal only at the end of a call. For LinkedIn it would ask
   for each ad text in a request of its own, with no pause and with no stop after a refusal.
   So linkedin.py asks it for the lists only (texts=False), in pages of PAGE jobs, and reads
   each ad text itself through a door of conditions.py. One exception, for LinkedIn only: the first answer
   "too many requests" (429) for a list is a signal of the rate, as for a door. The search
   waits conditions.RATE_WAIT seconds and makes that one call one more time. A second 429,
   or a 429 for an ad text, is a block.
3. No proxy. The proxy option of the library is never passed, and check_options() refuses it.
   The library would also read a proxy from the environment: search() removes these variables
   first, so each request goes direct. No certificate file and no client name is passed.
4. Low volume. One search a day for each source. One search is one call of the library for
   each title of the user. The library asks for ROWS jobs, which is one page of its answer.
   For Indeed one call is one request, with no place. For Glassdoor one call is one request
   for the place of the pack (the library makes it also when no place is given), one request
   for the list, and then one request for the ad texts of each 25 jobs of that list: 6
   requests at most. For LinkedIn one call is one page of the list with the place of the
   pack: one request with the ad texts off, and PAGED_ROWS jobs at most for one title. Two
   calls are at least conditions.WAIT seconds apart, for LinkedIn conditions.SLOW seconds,
   and the command waits conditions.WAIT seconds before it ends. This count is true for the version of the library that
   script-reader-requirements.txt names. Another version is refused.
5. Own use only. The leads go to the caller and to no other place.
6. The status stays true. The search runs only when the reader type api is on for a source
   of that name in the pack: on by default, or switched on by the user. The state stays forbidden.
7. The client name. This is the one named exception of the plan: the library sends its own
   client forms. For Indeed it presents itself as the phone app of the site. For Glassdoor it
   copies the network signature of a browser. For LinkedIn it sends the client name of a
   browser. The fixed text of each source says so. This file passes no client name and cannot change these forms.
8. No contact data. From each job the reader takes six fields and drops each other field,
   also the list of email addresses that the library makes from an ad text. The ad text
   itself stays as the site gave it: it is the public text of the ad.

The ad text: Indeed gives it in the answer of the search, so "jd" holds it as HTML. Glassdoor
gives the ad texts in the requests that item 4 names. For LinkedIn with the ad texts off,
"jd" is null here, and linkedin.py reads the ad texts. A job whose ad text did not
come has "jd" null. Without the ad texts a job from Glassdoor cannot be scored, because this
reader reads no page of one job.

Test: python3 optional/restricted-sources/test_script_reader.py
"""
import datetime
import importlib.metadata
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conditions  # noqa: E402  (it adds the folder scripts to the path)
import fetch_ats  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

READER = "api"
SOURCES = ("indeed", "glassdoor", "linkedin")  # the sources of this reader
PAGED = ("linkedin",)  # a source where the library makes one request for each ad text: it is asked in small pages
PLACED = ("glassdoor",)  # a source whose search carries the place of the pack, in one call for each title
PAGE, PAGED_ROWS = 10, 50  # the jobs of one page of the list of such a source, and the most jobs for one title
PLACES = {"uk": "United Kingdom", "usa": "United States"}  # the place of a search, where it is not the country name of the library
PACKAGE = "python-jobspy"  # the name of the library in the package index
REQUIREMENTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "script-reader-requirements.txt")
ROWS = 100  # the jobs of one call: one page of the answer of the library, so one request
REFUSAL = re.compile(r"status code (401|403|429)\b")  # in the error text of the library
RATE = re.compile(r"status code %d\b" % conditions.RATE)  # "too many requests"
NETWORK = ("http_proxy", "https_proxy", "all_proxy")  # the proxy variables of the environment, in lower case
# The name of the library for a country code of a pack, for a pack with no country name that the library knows.
CODES = {"DE": "germany", "GB": "uk", "US": "usa", "DK": "denmark", "FI": "finland", "NO": "norway", "SE": "sweden"}
INSTALL = "the library of this reader is not installed: run optional/restricted-sources/install_script_reader.py run"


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


def rows(source, records):
    """The jobs of one answer of the library. A job with no title, no company or no link on a
    host of the source is left out. Six fields are taken, and each other field is dropped."""
    for row in records:
        if not isinstance(row, dict):
            continue
        text = lambda key, row=row: row[key].strip() if isinstance(row.get(key), str) else ""  # noqa: E731
        posted = row.get("date_posted")
        posted = posted.isoformat()[:10] if isinstance(posted, datetime.date) else text("date_posted")[:10]
        link = text("job_url")
        if text("title") and text("company") and link.startswith("https://") and source in (sources._host(link) or "").split("."):
            yield {"company": text("company"), "title": text("title"), "location": text("location"), "url": link,
                   "posted": posted if sources.DATE.fullmatch(posted) else None, "jd": text("description") or None}


def _call(scrape, source, options):
    """One call of the library: (its jobs, its error text, its warnings as one text)."""
    answer = scrape(**options)
    notes = getattr(answer, "attrs", None) or {}
    return (answer.to_dict("records"), str(notes.get("errors", {}).get(source) or ""),
            " ".join(map(str, notes.get("warnings", {}).get(source) or ())))


def reach(source, items, titles, days, words=(), skip=(), names=(), library=_library, today=None, sleep=time.sleep,
          environ=os.environ, codes=(), texts=True):
    """(status, error, leads, open) of the one search of today. open: the titles that the library
    did not reach, when the search failed. names: the country names of the pack. codes: its
    country codes, for a pack with no name that the library knows. The search is for one
    country: the first one that the library knows. After a block or an error the leads that
    were found before it are given. texts=False: the library reads the lists only, and the
    caller asks for the ad texts itself."""
    leads, left = {}, list(titles)
    done = lambda status, error: (status, error, list(leads.values()), left if status == "failed" else [])  # noqa: E731
    try:
        if source not in SOURCES or not switched_on(items, source):
            raise conditions.Refused("this reader is off")
        conditions.free(source, 1, today)  # before the import: a second search of the day loads no library
        for name in [name for name in environ if name.lower() in NETWORK]:
            del environ[name]  # condition 3: the library reads no network setting of the environment, also not when it loads
        scrape, countries = library()
        country = next((name for name in [*(str(n).lower() for n in names), *(CODES.get(str(c).upper(), "") for c in codes)]
                        if name in countries), None)
        if not country or not titles:
            return done("failed", "the library knows no country of this pack" if titles else "no title")
        conditions.claim(source, 1, today)
        paged = source in PAGED
        calls, again = 0, paged
        for title in titles:
            for start in range(0, PAGED_ROWS, PAGE) if paged else (None,):
                if calls:
                    sleep(conditions.SLOW if paged else conditions.WAIT)
                calls += 1
                options = {"site_name": source, "search_term": title, "country_indeed": country, "results_wanted": ROWS,
                           "hours_old": days * 24, "description_format": "html", "fetch_description": bool(texts), "verbose": 0}
                if paged:  # one call is one page of the list, and the place is a part of the same request
                    options.update(location=PLACES.get(country, country.title()), results_wanted=PAGE, offset=start)
                elif source in PLACED:  # the library asks the site for the place also when none is given: the place costs no request
                    options.update(location=PLACES.get(country, country.title()))
                conditions.check_options(options)
                records, error, warned = _call(scrape, source, options)
                if again and RATE.search(error):  # "too many requests" for a list: one wait and one more try, as a door does
                    again = False
                    sleep(conditions.RATE_WAIT)
                    records, error, warned = _call(scrape, source, options)
                for lead in rows(source, records):
                    if fetch_ats.on_track(lead["title"], words or titles, skip):
                        leads.setdefault(lead["url"], lead)
                refusal = REFUSAL.search(error + " " + warned)
                if refusal:  # also for one ad text: the library made the request, and the site said no
                    conditions.block(source, today)
                    return done("blocked", f"the site refused a request (status {refusal[1]}): the source is stopped for today")
                if error:
                    return done("failed", "the library reported an error")  # its text can hold a part of a page
                if len(records) < PAGE:
                    break  # the last page of the list for this title
            left.remove(title)
    except conditions.Done as error:
        return done("done", str(error))
    except conditions.Blocked as error:
        return done("blocked", str(error))
    except conditions.Refused as error:
        return done("off", str(error))
    except ImportError as error:
        return done("failed", str(error) if str(error).startswith(INSTALL) else "ImportError")
    except Exception as error:  # noqa: BLE001 - the code of another project: each error ends the search
        return done("failed", type(error).__name__)
    return done("ok", "")


def search(source, items, titles, days, *more, **named):
    """(status, error, leads) of the one search of today: reach() with no list of the open titles."""
    return reach(source, items, titles, days, *more, **named)[:3]


def main(source, args):
    optional = fetch_ats._optional
    try:
        if args[:1] == ["search"] and len(args) == 3 and args[2].isdigit() and int(args[2]) > 0:
            pack = args[1]
            try:
                status, error, leads = search(
                    source, sources.load(pack), optional("profile.targets.titles", []), int(args[2]),
                    optional("profile.targets.title_words", []), optional("profile.targets.skip_words", []),
                    optional(f"region.{pack}.country_names", []), codes=optional(f"region.{pack}.countries", []))
            finally:
                time.sleep(conditions.WAIT)  # the next request is a new call of this file: the wait is here
            print(json.dumps({"status": status, "error": error}))
            for lead in leads:
                print(json.dumps(lead))
            return 0
        if args[:1] == ["page"] and len(args) == 2:
            print(source + ": this reader reads no page of one job: no request", file=sys.stderr)
            return 3
    except (sources.SourcesError, settings.SettingsError, OSError, ValueError) as error:
        print(source + ":", type(error).__name__, file=sys.stderr)
        return 1
    print(__doc__.strip(), file=sys.stderr)
    return 2
