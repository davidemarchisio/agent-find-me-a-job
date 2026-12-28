#!/usr/bin/env python3
"""The reader for LinkedIn: the library first, then the guest search, and the read of one job page. No login.

A search has three parts. The
first part is the library of the script reader (script_reader.py), with the ad texts on: the
same call as for Indeed and Glassdoor. The second part is the guest search of this file. It
runs only for the titles that the library did not reach: the library is not installed, it
knows no country of the pack, the site refused that search, or the library reported an
error. The third part reads the ad text of each job that has none, one request for each job,
through the door of this reader and at least conditions.SLOW seconds apart.

Commands: linkedin.py search PACK DAYS    one status line as JSON {"status", "error"}, then one
                                          line for each job: company, title, location, url,
                                          posted, jd (the ad text, or null)
          linkedin.py page URL            {"status", "text"} of the page of one job, as JSON.
                                          Exit 3: blocked or refused, with no request or after
                                          a refusal of the site. Exit 1: each other problem.
Python:   search(items, titles, days, words, skip, place, codes)   (status, error, leads); place: one
                                                            country name, or the names of the pack;
                                                            codes: the country codes of the pack
          page(items, url)                                  (status, text)
          cards(page)                                       the jobs of one answer of the guest search

The status of a search:
    ok        jobs were read, or each search was read and found none. The error text names
              each part that the site refused, and a title that the guest search read
    off       this reader is off: the user switched it off, or setup did not write it. No request
    blocked   the site refused each part, and no job was read
    failed    each other problem

The rules:
- A search has no limit of the day, and a refusal in the library ends no search: that title
  goes to the guest search, and the next title is asked.
- The requests of the library do not go through a door: script_reader.py says how the eight
  conditions hold for them. Each request of the guest search, of an ad text and of the read
  of one page goes through one door of conditions.py. The door asks an address one more time
  after an error. A refusal at a door ends the parts of the door for this run only
  (conditions.py, condition 2): the jobs that were found stay leads, nothing is kept for the
  day, and the next search asks each part again.
- The guest search asks one time for each title: the first page of the answers, with no next
  page.
- An ad text through the door is one request for each job with no ad text. Each such job
  passed the title filter.
- The place of the guest search is a country name of the pack. The site knows a country by one name
  only, and for a name that it does not know it answers with jobs of another country and
  gives no error. So the search asks with the names in their order, until an answer holds a
  job whose place ends with a country name of the pack. It keeps that name for the next
  titles. With a pack of two names this is one more request, or one more for each title when
  no answer holds such a job. With no such answer the jobs of the first name are taken.
- The read of one job page is for the expiry check and for a lead with no ad text, such as
  a lead from an alert email. A refusal in a search does not close it: each read asks the site.
  An address that is not the page of one job on a host of this site is refused.
- All parts use the pages that the site shows to a visitor. The switch of this reader opens
  them for this script only (reader type api): the page reader and an agent in a browser
  stay closed for this site.
- The link of a lead is the job page on the host of the entry, with no part of the query.

Test: python3 optional/restricted-sources/test_linkedin.py
"""
import html
import json
import os
import re
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conditions  # noqa: E402  (it adds the folder scripts to the path)
import fetch_ats  # noqa: E402
import script_reader  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

SOURCE, READER = "linkedin", "api"
HOST = ".linkedin.com"  # the end of the host of a job page: the site itself, or a name below it
SITE = "https://www.linkedin.com"
GUEST = "https://www.linkedin.com/jobs-guest/jobs/api"
ACCEPT = {"Accept": "text/html"}
JOB = re.compile(r"[^/]*/jobs/view/(?:[^/]*-)?(\d+)/?")  # a host, then view/<number> or view/<words>-<number>
LINK = re.compile(r'base-card__full-link[^>]*href="([^"]+)"')
TITLE = re.compile(r'base-search-card__title">\s*(.*?)\s*</h3>', re.S)
COMPANY = re.compile(r'base-search-card__subtitle">(.*?)</h4>', re.S)  # a link, or plain text
PLACE = re.compile(r'job-search-card__location">\s*(.*?)\s*</span>', re.S)
POSTED = re.compile(r'job-search-card__listdate[^>]*datetime="(\d{4}-\d{2}-\d{2})"')
AD = re.compile(r'show-more-less-html__markup[^>]*>(.*?)</div>\s*<button class="show-more-less-html__button', re.S)
TAG = re.compile(r"<[^>]+>")


def _number(url):
    """The number of the job of a job page of this site, or None."""
    parts = urllib.parse.urlsplit(url if isinstance(url, str) else "")
    host = "." + (parts.hostname or "").rstrip(".")
    job = JOB.fullmatch(host + parts.path)
    return job[1] if job and parts.scheme in ("http", "https") and host.endswith(HOST) else None


def cards(page):
    """The jobs of one answer of the search. A card with no link, title or company is left out."""
    for card in page.split("<li>")[1:]:
        link, title, company, place, posted = (rule.search(card) for rule in (LINK, TITLE, COMPANY, PLACE, POSTED))
        number = link and _number(html.unescape(link[1]))
        text = lambda match: html.unescape(TAG.sub("", match[1])).strip() if match else ""  # noqa: E731
        if number and text(title) and text(company):
            yield {"company": text(company), "title": text(title), "location": text(place),
                   "url": f"{SITE}/jobs/view/{number}", "posted": posted[1] if posted else None, "jd": None}


def _guest(ask, titles, days, words, skip, names, leads):
    """The guest search for some titles: it adds the jobs that pass the title filter to leads."""
    countries = {name.strip().casefold() for name in names}
    for title in titles:
        first = None
        for name in names or [""]:
            query = {"keywords": title, **({"location": name} if name else {}), "f_TPR": f"r{days * 86400}", "start": 0}
            status, answer = ask(f"{GUEST}/seeMoreJobPostings/search?{urllib.parse.urlencode(query)}", ACCEPT)
            if status != 200:
                return f"status {status}"
            found = list(cards(answer))
            first = found if first is None else first
            if any(lead["location"].rsplit(",", 1)[-1].strip().casefold() in countries for lead in found):
                names, first = [name], found  # the site knows this name: the next titles ask with it only
                break
        for lead in first:
            if lead["url"] not in leads and fetch_ats.on_track(lead["title"], words or titles, skip):
                leads[lead["url"]] = lead
    return ""


def _texts(ask, leads):
    """The ad text of each job with none: one request for each. Each of them passed the title filter."""
    for lead in leads:
        number = _number(lead["url"]) if lead["jd"] is None else None
        if number:
            status, answer = ask(f"{GUEST}/jobPosting/{number}", ACCEPT)
            text = AD.search(answer) if status == 200 else None
            lead["jd"] = text[1].strip() if text else None


def search(items, titles, days, words=(), skip=(), place="", codes=(), library=None, environ=None, **door):
    """(status, error, leads) of one search: the library first, then the guest search for the
    titles that the library did not reach, then the ad text of each job that has none. A
    refusal at the door ends the parts of the door: the leads that were found are given."""
    names = [name for name in ([place] if isinstance(place, str) else place) if isinstance(name, str) and name.strip()]
    sleep = door.get("sleep", time.sleep)
    more = {name: value for name, value in (("library", library), ("environ", environ)) if value is not None}
    status, error, found, left = script_reader.reach(SOURCE, items, titles, days, words, skip, names,
                                                     sleep=sleep, codes=codes, **more)
    if status == "off":
        return status, error, found
    leads = {lead["url"]: lead for lead in found}
    door = {**door, "wait": max(door.get("wait", 0), conditions.SLOW)}  # this site refuses fast requests
    notes, read = [error] if error else [], status == "ok"
    try:
        if left or any(lead["jd"] is None for lead in found):
            sleep(conditions.SLOW)  # the library made the last request, with no door: the first request of the door waits too
            ask = conditions.door(items, SOURCE, READER, **door)
            if left:
                problem = _guest(ask, left, days, words or titles, skip, names, leads)
                read = read or not problem
                notes = [problem, *notes] if problem else [f"the guest search read {len(left)} of {len(titles)} titles", *notes]
            _texts(ask, list(leads.values()))
    except (conditions.Blocked, conditions.Refused) as stop:
        notes.insert(0, str(stop))
        if not leads and not read:
            return ("off" if isinstance(stop, conditions.Refused) else "blocked"), "; ".join(notes), []
    except (OSError, ValueError) as stop:
        notes.insert(0, type(stop).__name__)
    if leads or read:
        return "ok", "; ".join(notes), list(leads.values())
    return (status if status in ("blocked", "failed") else "failed"), "; ".join(notes), []


def page(items, url, **door):
    """(status, text) of the page of one job. 404 says that the ad is gone. It raises
    conditions.Refused for another address, and conditions.Blocked after a refusal of the site."""
    number = _number(url)
    if not number:
        raise conditions.Refused("not the page of one job of this source")
    return conditions.door(items, SOURCE, READER, **door)(f"{GUEST}/jobPosting/{number}", ACCEPT)


def main(args):
    optional = fetch_ats._optional
    try:
        if args[:1] == ["search"] and len(args) == 3 and args[2].isdigit() and int(args[2]) > 0:
            pack = args[1]
            status, error, leads = search(
                sources.load(pack), optional("profile.targets.titles", []), int(args[2]),
                optional("profile.targets.title_words", []), optional("profile.targets.skip_words", []),
                optional(f"region.{pack}.country_names", []), optional(f"region.{pack}.countries", []))
            print(json.dumps({"status": status, "error": error}))
            for lead in leads:
                print(json.dumps(lead))
            return 0
        if args[:1] == ["page"] and len(args) == 2:
            try:
                status, text = page(sources.load_all(), args[1])
            finally:
                time.sleep(conditions.WAIT)  # the next read is a new call of this command: the wait is here
            print(json.dumps({"status": status, "text": text}))
            return 0
    except PermissionError as error:  # Blocked and Refused
        print("linkedin:", error, file=sys.stderr)
        return 3
    except (sources.SourcesError, settings.SettingsError, OSError, ValueError) as error:
        print("linkedin:", type(error).__name__, file=sys.stderr)
        return 1
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
