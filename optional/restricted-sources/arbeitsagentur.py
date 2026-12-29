#!/usr/bin/env python3
"""The reader for the Bundesagentur für Arbeit: the search of its job board, and the ad text of one job. No login.

It is the only reader for this site. After a refusal there is no second reader.

Commands: arbeitsagentur.py search PACK DAYS   one status line as JSON {"status", "error"}, then
                                               one line for each job: company, title, location,
                                               url, posted, jd (always null: see the rules)
          arbeitsagentur.py test PACK DAYS     the same, for the test of setup: the first title
                                               only, and one page of conditions.TEST_JOBS jobs
          arbeitsagentur.py page URL           {"status", "text"} of the ad of one job, as JSON.
                                               Exit 3: blocked or refused, with no request or
                                               after a refusal of the site. Exit 1: each other
                                               problem.
Python:   search(items, titles, days, words, skip)   (status, error, leads)
          page(items, url)                           (status, text)
          rows(answer)                               the jobs of one answer of the search

The status of a search:
    ok        it was read
    off       this reader is off: the user switched it off, or setup did not write it. No request
    blocked   the site refused a request in this run: no new request in this run
    failed    each other problem

The rules:
- Each request goes through one door of conditions.py: the eight conditions hold here. Two
  requests are at least PAUSE seconds apart: the least wait that conditions.LEAST names for
  this source, and this file cannot ask for less. Each command also waits that time before it
  ends, so the first request of the next call of this file is not earlier.
- A search has no limit of the day: each search asks the site. One search asks for each title
  of the user, in pages of ROWS jobs. It asks for the next page while a page is full and the
  site names more jobs, and for MAX_PAGES pages of one title at most. It asks for no ad text.
- An error ends the search. The door asks an address one more time after an error
  (conditions.py, condition 2). When the second answer is an error too, the search ends, and
  the jobs that it read before stay leads. The next search asks again: nothing is kept for the day.
- The ad text of one job is one request, and the search of the system asks for it only for a
  job that it took in and that has no ad text yet. The same command serves the weekly check
  that an ad is still open.
- The only key is CLIENT: the public client name of the web app of the agency. That web app
  sends this name with each request of its own search. It is no secret and it belongs to no
  user. No other key is in this file, and a door refuses each login header.
- No contact data. The agency keeps the contact data of an employer behind a puzzle on its
  website. This reader opens no page of that website. From the answer for one job it takes one
  field, the text of the ad, and it drops each other field.
- The link of a lead is the page of the job on the website of the agency. When the agency only
  passes on the ad of another job board, the link is the address of the ad there: the page
  reader of the base install reads it under the rules of that host.
- An address that is not the page of one job of this site is refused.

Test: python3 optional/restricted-sources/test_arbeitsagentur.py
"""
import base64
import html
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
import settings  # noqa: E402
import sources  # noqa: E402

SOURCE, READER = "arbeitsagentur", "api"
SITE = "https://www.arbeitsagentur.de/jobsuche/jobdetail/"
SEARCH = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs"
DETAIL = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobdetails/"
CLIENT = {"X-API-Key": "jobboerse-jobsuche", "Accept": "application/json"}
ROWS, MAX_PAGES = 100, 10  # the jobs of one page, and the most pages of one title
PAUSE = conditions.LEAST[SOURCE]  # the seconds between two requests
MAX_DAYS = 100  # the most days that the search takes
NUMBER = re.compile(r"[A-Za-z0-9-]+")  # the reference number of a job
PAGE = re.compile(r"(?:www\.)?arbeitsagentur\.de/jobsuche/jobdetail/([A-Za-z0-9-]+)/?")  # the host and the path of the page of one job


def _number(url):
    """The reference number of the job of a job page of this site, or None."""
    parts = urllib.parse.urlsplit(url if isinstance(url, str) else "")
    page = PAGE.fullmatch((parts.hostname or "").rstrip(".") + parts.path)
    return page[1] if page and parts.scheme in ("http", "https") else None


def rows(answer):
    """The jobs of one answer of the search. A job with no link, title or company is left out."""
    data = json.loads(answer)
    found = data.get("ergebnisliste") if isinstance(data, dict) else None
    for row in found if isinstance(found, list) else ():
        if not isinstance(row, dict):
            continue
        text = lambda key, row=row: row[key].strip() if isinstance(row.get(key), str) else ""  # noqa: E731
        places = row.get("stellenlokationen")
        place = places[0].get("adresse") if isinstance(places, list) and places and isinstance(places[0], dict) else None
        town = place.get("ort") if isinstance(place, dict) and isinstance(place.get("ort"), str) else ""
        other, number = text("externeURL") or text("externeUrl"), text("referenznummer")
        posted = text("datumErsteVeroeffentlichung")[:10]
        link = other if re.match(r"https?://", other, re.I) else SITE + number if NUMBER.fullmatch(number) else ""
        title, company = text("stellenangebotsTitel"), text("firma")
        if title and company and link:
            yield {"company": company, "title": title, "location": town.strip(), "url": link,
                   "posted": posted if sources.DATE.fullmatch(posted) else None, "jd": None}


def _more(answer, page):
    """True when the search has a next page: this page is full, and the site names no total that is reached."""
    data = json.loads(answer)
    found = data.get("ergebnisliste") if isinstance(data, dict) else None
    total = data.get("maxErgebnisse") if isinstance(data, dict) else None
    reached = isinstance(total, int) and not isinstance(total, bool) and page * ROWS >= total
    return isinstance(found, list) and len(found) >= ROWS and not reached


def search(items, titles, days, words=(), skip=(), small=False, **door):
    """(status, error, leads) of one search: each title, page after page. After an error or a
    block the search ends: the leads that were found before it are given.
    small: the size of the test of setup, for the first title."""
    leads, size = {}, conditions.TEST_JOBS if small else ROWS
    try:
        ask = conditions.door(items, SOURCE, READER, **{"wait": PAUSE, **door})
        for title in titles[:1] if small else titles:
            for page in range(1, MAX_PAGES + 1):
                query = {"was": title, "veroeffentlichtseit": min(days, MAX_DAYS), "angebotsart": 1, "size": size, "page": page}
                status, answer = ask(f"{SEARCH}?{urllib.parse.urlencode(query)}", CLIENT)
                if status != 200:
                    return "failed", f"status {status}", list(leads.values())
                for lead in rows(answer):
                    if fetch_ats.on_track(lead["title"], words or titles, skip):
                        leads.setdefault(lead["url"], lead)
                if small or not _more(answer, page):
                    break
    except conditions.Blocked as error:
        return "blocked", str(error), list(leads.values())
    except conditions.Refused as error:
        return "off", str(error), list(leads.values())
    except (OSError, ValueError) as error:
        return "failed", type(error).__name__, list(leads.values())
    return "ok", "", list(leads.values())


def page(items, url, **door):
    """(status, text) of the ad of one job: the ad text as HTML, and no other field of the answer.
    404 says that the ad is gone. It raises conditions.Refused for another address, and
    conditions.Blocked after a refusal of the site."""
    number = _number(url)
    if not number:
        raise conditions.Refused("not the page of one job of this source")
    code = base64.b64encode(number.encode()).decode()  # letters, digits and "=": a number holds no other sign
    status, answer = conditions.door(items, SOURCE, READER, **{"wait": PAUSE, **door})(DETAIL + code, CLIENT)
    if status != 200:
        return status, ""
    data = json.loads(answer)
    text = data.get("stellenangebotsBeschreibung") if isinstance(data, dict) else None
    return status, "<p>%s</p>" % html.escape(text).replace("\n", "<br>\n") if isinstance(text, str) and text.strip() else ""


def main(args):
    optional = fetch_ats._optional
    try:
        if args[:1] in (["search"], ["test"]) and len(args) == 3 and args[2].isdigit() and int(args[2]) > 0:
            try:
                status, error, leads = search(
                    sources.load(args[1]), optional("profile.targets.titles", []), int(args[2]),
                    optional("profile.targets.title_words", []), optional("profile.targets.skip_words", []),
                    small=args[0] == "test")
            finally:
                time.sleep(PAUSE)  # the next request is a new call of this file: the wait is here
            print(json.dumps({"status": status, "error": error}))
            for lead in leads:
                print(json.dumps(lead))
            return 0
        if args[:1] == ["page"] and len(args) == 2:
            try:
                status, text = page(sources.load_all(), args[1])
            finally:
                time.sleep(PAUSE)  # the same wait after the read of one ad
            print(json.dumps({"status": status, "text": text}))
            return 0
    except (conditions.Blocked, conditions.Refused) as error:
        print("arbeitsagentur:", error, file=sys.stderr)
        return 3
    except (sources.SourcesError, settings.SettingsError, OSError, ValueError) as error:
        print("arbeitsagentur:", type(error).__name__, file=sys.stderr)
        return 1
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
