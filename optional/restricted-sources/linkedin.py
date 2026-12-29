#!/usr/bin/env python3
"""The reader for LinkedIn: the library first, then the guest search, and the read of one job page. No login.

A search has three parts. The
first part is the library of the script reader (script_reader.py), with the ad texts on: the
same call as for Indeed and Glassdoor. The second part is the guest search of this file. It
runs only for the titles that the library did not reach: the library is not installed, it
knows no country of the pack, the site refused that search, or the library reported an
error. So a title that the library read is not asked a second time. This is the designed
fallback of this one reader: also after a refusal in the library, a title gets one guest
search of the same site. The library reads the same public job search with the client name
of a browser; the guest search sends a request of its own with the client name of this
system. The third part reads the ad text of each job that has none, one request for each job,
through the door of this reader and at least conditions.SLOW seconds apart.

Commands: linkedin.py search PACK DAYS    one status line as JSON {"status", "error"}, then one
                                          line for each job: company, title, location, url,
                                          posted, jd (the ad text, or null)
          linkedin.py test PACK DAYS      the same, for the test of setup: the first title only,
                                          conditions.TEST_JOBS jobs, one page of the guest
                                          search, and no request for an ad text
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
  after an error. A refusal at the door counts for its one request (conditions.py,
  condition 2): the request is left out and the search goes on. A refused page of the guest
  search ends its title, and the next title is asked. The jobs that were found stay leads,
  and nothing is kept for the day.
- The guest search reads each title page by page, up to MAX_PAGES pages. The next page starts
  after the cards of the pages before, and a page with no card ends the title.
- An ad text through the door is one request for each job with no ad text. Each such job
  passed the title filter. A request that the site refuses leaves that job with no ad text,
  and the ad text of the next job is asked.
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
- The link of a lead of the guest search is the job page on the host of the entry, with no part
  of the query. A lead of the library has the link to the ad at the employer when the site
  gives one (script_reader.rows): the search then reads the ad on the page of the employer.

Test: python3 optional/restricted-sources/test_linkedin.py
"""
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
import job_flags  # noqa: E402
import script_reader  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

SOURCE, READER = "linkedin", "api"
HOST = ".linkedin.com"  # the end of the host of a job page: the site itself, or a name below it
SITE = "https://www.linkedin.com"
GUEST = "https://www.linkedin.com/jobs-guest/jobs/api"
ACCEPT = {"Accept": "text/html"}
MAX_PAGES = 10  # the pages of the guest search for one title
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


def _guest(ask, titles, days, words, skip, names, leads, pages=MAX_PAGES):
    """The guest search for some titles: it adds the jobs that pass the title filter to leads.
    Each title is read page by page, up to `pages` pages: the next page starts after the cards
    of the pages before, and a page with no card ends the title. A request that the site refuses,
    or that fails, ends its title: the jobs of the pages before stay, and the next title is asked.
    Returns (the number of titles that were read to their end, the problems as texts)."""
    countries = {name.strip().casefold() for name in names}
    done, problems = 0, []

    def page(title, name, start):
        query = {"keywords": title, **({"location": name} if name else {}), "f_TPR": f"r{days * 86400}", "start": start}
        status, answer = ask(f"{GUEST}/seeMoreJobPostings/search?{urllib.parse.urlencode(query)}", ACCEPT)
        if status != 200:
            raise OSError(f"status {status}")
        return answer

    for title in titles:
        try:
            first = None
            for name in names or [""]:
                answer = page(title, name, 0)
                found = list(cards(answer))
                first = (name, answer, found) if first is None else first
                if any(lead["location"].rsplit(",", 1)[-1].strip().casefold() in countries for lead in found):
                    names, first = [name], (name, answer, found)  # the site knows this name: the next titles ask with it only
                    break
            name, answer, found = first
            start = 0
            for number in range(pages):
                for lead in found:
                    if lead["url"] not in leads and fetch_ats.on_track(lead["title"], words or titles, skip):
                        leads[lead["url"]] = lead
                start += answer.count("<li>")  # each card counts, also one that cannot be read: the next page must not move
                if "<li>" not in answer or number == pages - 1:
                    break
                answer = page(title, name, start)
                found = list(cards(answer))
            done += 1
        except conditions.Refused:
            raise
        except OSError as stop:  # also a refusal of the site (Blocked): this title ends here, the next title is asked
            problems.append(str(stop) if isinstance(stop, conditions.Blocked) or str(stop).startswith("status ") else type(stop).__name__)
    return done, problems


def _texts(ask, leads):
    """The ad text of each job with none: one request for each. Each of them passed the title filter. A job that the
    user excluded (job_flags.not_opened) gets no request, and the search does not take it in.
    A request that the site refuses, or that fails, leaves its job with no ad text, and the next job is asked."""
    for lead in leads:
        open_ = lead["jd"] is None and not job_flags.not_opened(lead["title"], lead["location"])
        number = _number(lead["url"]) if open_ else None
        if number:
            try:
                status, answer = ask(f"{GUEST}/jobPosting/{number}", ACCEPT)
            except conditions.Refused:
                raise
            except OSError:  # also a refusal of the site (Blocked)
                continue
            text = AD.search(answer) if status == 200 else None
            lead["jd"] = text[1].strip() if text else None


def search(items, titles, days, words=(), skip=(), place="", codes=(), library=None, environ=None, small=False, **door):
    """(status, error, leads) of one search: the library first, then the guest search for the
    titles that the library did not reach, then the ad text of each job that has none. A
    request that the site refuses at the door is left out: the leads that were found are given.
    small: the size of the test of setup, for the first title."""
    titles = titles[:1] if small else titles
    names = [name for name in ([place] if isinstance(place, str) else place) if isinstance(name, str) and name.strip()]
    sleep = door.get("sleep", time.sleep)
    more = {name: value for name, value in (("library", library), ("environ", environ)) if value is not None}
    if small:
        more.update(texts=False, most=conditions.TEST_JOBS)
    status, error, found, left = script_reader.reach(SOURCE, items, titles, days, words, skip, names,
                                                     sleep=sleep, codes=codes, **more)
    if status == "off":
        return status, error, found
    leads = {lead["url"]: lead for lead in found}
    door = {**door, "wait": max(door.get("wait", 0), conditions.SLOW)}  # this site refuses fast requests
    notes, read = [error] if error else [], status == "ok"
    try:
        if left or not small and any(lead["jd"] is None for lead in found):
            sleep(conditions.SLOW)  # the library made the last request, with no door: the first request of the door waits too
            ask = conditions.door(items, SOURCE, READER, **door)
            if left:
                done, problems = _guest(ask, left, days, words or titles, skip, names, leads, 1 if small else MAX_PAGES)
                read = read or bool(done)
                refused = [f"the guest search left out {len(problems)} titles ({problems[0]})"] if problems else []
                notes = [*([f"the guest search read {done} of {len(titles)} titles"] if done else []), *refused, *notes]
                if problems and not done and not leads and any("refused" in problem for problem in problems):
                    status = "blocked"
            if not small:
                _texts(ask, list(leads.values()))
    except (conditions.Blocked, conditions.Refused) as stop:
        notes.insert(0, str(stop))
        if not leads and not read:
            return ("off" if isinstance(stop, conditions.Refused) else "blocked"), "; ".join(notes), []
    except (OSError, ValueError) as stop:
        notes.insert(0, type(stop).__name__)
    if leads or read:
        return "ok", "; ".join(notes), list(leads.values())[:conditions.TEST_JOBS if small else None]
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
        if args[:1] in (["search"], ["test"]) and len(args) == 3 and args[2].isdigit() and int(args[2]) > 0:
            pack = args[1]
            status, error, leads = search(
                sources.load(pack), optional("profile.targets.titles", []), int(args[2]),
                optional("profile.targets.title_words", []), optional("profile.targets.skip_words", []),
                optional(f"region.{pack}.country_names", []), optional(f"region.{pack}.countries", []),
                small=args[0] == "test")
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
