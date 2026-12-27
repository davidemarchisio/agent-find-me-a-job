#!/usr/bin/env python3
"""The reader for LinkedIn: the library first, then the guest search, and the read of one job page. No login.

A search has three parts. The first part is the library of the script reader
(script_reader.py), for the lists only: the ad texts are off, because the library would ask
for the ad text of each job of a list with no pause, and the site then refuses after few
jobs. The second part is the guest search of this file. It runs only for the titles that the
library did not reach: the library is not installed, it knows no country of the pack, or it
reported an error that is no refusal. The third part reads the ad text of each job that
passed the title filter, one request for each job, through the door of this reader and at
least conditions.SLOW seconds apart, with the same wait after the last request of the library. After a refusal of the site there is no next part: a
block is a "no" for each part of this reader.

Commands: linkedin.py search PACK DAYS    one status line as JSON {"status", "error"}, then one
                                          line for each job: company, title, location, url,
                                          posted, jd (the ad text, or null)
          linkedin.py page URL            {"status", "text"} of the page of one job, as JSON.
                                          Exit 3: blocked or refused, with no request or after
                                          the one refused request. Exit 1: each other problem.
Python:   search(items, titles, days, words, skip, place, codes)   (status, error, leads); place: one
                                                            country name, or the names of the pack;
                                                            codes: the country codes of the pack
          page(items, url)                                  (status, text)
          cards(page)                                       the jobs of one answer of the guest search

The status of a search:
    ok        it was read. When the guest search read a title, the error text says so
    done      the one search of today was made before: no request
    off       this reader is off: the user switched it off, or setup did not write it. No request
    blocked   the site refused a request, today or in this run: no new request
    failed    each other problem

The rules:
- One search a day, for all parts together. The library takes it, and the guest search and
  the ad texts after it are parts of the same search.
- The requests of the library do not go through a door: script_reader.py says how the eight
  conditions hold for them. Each request of the guest search, of an ad text and of the read
  of one page goes through one door of conditions.py.
- The guest search asks one time for each title: the first page of the answers, with no next
  page.
- An ad text is one request for each job that passed the title filter, from the library or
  from the guest search. A job that did not pass gets no request. After a block the jobs
  that were found stay leads, with the ad texts that were read before it.
- The place of the guest search is a country name of the pack. The site knows a country by one name
  only, and for a name that it does not know it answers with jobs of another country and
  gives no error. So the search asks with the names in their order, until an answer holds a
  job whose place ends with a country name of the pack. It keeps that name for the next
  titles. With a pack of two names this is one more request, or one more for each title when
  no answer holds such a job. With no such answer the jobs of the first name are taken.
- The read of one job page is for the expiry check and for a lead with no ad text, such as
  a lead from an alert email. It takes no search of the day. A block of today closes it too.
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
    """(status, error, leads) of the one search of today: the library first, for the lists,
    then the guest search for the titles that the library did not reach, then the ad texts.
    After a block the leads that were found before it are given, and no new request is made.
    A search where the guest search read a title says so in the error text, also with the
    status ok."""
    names = [name for name in ([place] if isinstance(place, str) else place) if isinstance(name, str) and name.strip()]
    today, sleep = door.get("today"), door.get("sleep", time.sleep)
    more = {name: value for name, value in (("library", library), ("environ", environ)) if value is not None}
    status, error, found, left = script_reader.reach(SOURCE, items, titles, days, words, skip, names, today=today,
                                                     sleep=sleep, codes=codes, texts=False, **more)
    if status not in ("ok", "failed") or (status == "failed" and not left):
        return status, error, found
    leads = {lead["url"]: lead for lead in found}
    door = {**door, "wait": max(door.get("wait", 0), conditions.SLOW)}  # this site refuses fast requests
    note = ""
    try:
        if left or any(lead["jd"] is None for lead in found):
            sleep(conditions.SLOW)  # the library made the last request, with no door: the first request of the door waits too
        if left:
            try:
                conditions.free(SOURCE, 1, today)
                taken = False
            except conditions.Done:
                taken = True  # the library took the search of today: the guest search is a part of the same search
            ask = conditions.door(items, SOURCE, READER, **{**door, "search": not taken})
            problem = _guest(ask, left, days, words or titles, skip, names, leads)
            if problem:
                return "failed", problem, list(leads.values())
            note = f"the guest search read {len(left)} of {len(titles)} titles ({error})"
        else:
            ask = conditions.door(items, SOURCE, READER, **{**door, "search": False})
        _texts(ask, list(leads.values()))
    except conditions.Done as stop:
        return "done", str(stop), list(leads.values())
    except conditions.Blocked as stop:
        return "blocked", str(stop), list(leads.values())
    except conditions.Refused as stop:
        return "off", str(stop), list(leads.values())
    except (OSError, ValueError) as stop:
        return "failed", type(stop).__name__, list(leads.values())
    return "ok", note, list(leads.values())


def page(items, url, **door):
    """(status, text) of the page of one job. 404 says that the ad is gone. It raises
    conditions.Refused for another address, and conditions.Blocked after a block."""
    number = _number(url)
    if not number:
        raise conditions.Refused("not the page of one job of this source")
    return conditions.door(items, SOURCE, READER, search=False, **door)(f"{GUEST}/jobPosting/{number}", ACCEPT)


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
