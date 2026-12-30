#!/usr/bin/env python3
"""The feed and API readers: the jobs of each feed and each job API of a pack, by configuration.

Command: job_sources.py PACK [--since YYYY-MM-DD] [--all-titles] [--live-test]
Python:  run(pack, since=None, all_titles=False)   the same lines as dicts; a job can hold "jd"
         read(items, ...)                          the same for given sources and filter values
         search_sources(today, days)               each source of the user for one search (see the end)
         inbox(path, items)                        the leads by hand

For each source the command prints one status line as JSON
    {"source", "status", "jobs", "error"}
and then one line for each job: {"source", "title", "url", "location", "posted"}, with
"company" and "deadline" when the source gives them. "posted" is YYYY-MM-DD, or "" when the
source gives no date. --since keeps the jobs of that day and later, each job with no date, and an
older job with a closing date that has not passed. "old" in the status line is the number of the
older jobs that fit and that were left out. One source that fails never stops the others.

The status of a source:
    ok          it was read
    truncated   it was read up to the page limit of its entry, or up to the limit of the searches by town
    off         no request was made: the error says why
    forbidden   the service sends the reader on to a host that is not read
    blocked     the service refused the request of this source; the next source is read
    failed      each other problem

The sources are the sources of the pack (sources.json) with the field "feed". A new feed or
API is a new entry there: this file holds no host, no address and no country value. One source:

    {"reader": "api", "name": "the name of the service", "country": "DE",
     "address": "see the kinds", "feed": {"kind": "json", ...}, "status": {"api": {...}}}

The three kinds of "feed", and the address of each:
    json     An address that gives JSON. "rows" is the path to the list of jobs (a.b.c);
             without it the JSON itself is the list. "title" is the path of the title in one
             job. "link" is the address of the job: one path as {a.b}, or a text with {path}
             parts. Optional paths: "company", "location", "posted", "deadline", "text" (the
             full ad text) and "countries" (the countries of the job, a text or a list).
             A date is a text that starts with YYYY-MM-DD, or a number of seconds or of
             milliseconds. An address with {n} is a paged list: n starts at "first" (0) and
             grows by "step" (1), for "max_pages" (10) pages, and the list ends at a page with
             no new job. With "newest_first": true it ends also at a page with no job of the
             wanted days. {days} in an address is the
             number of days of the search (30 in a read with no first day). "ignored": one
             path or a list of paths of the answer where the service names a part of the
             address that it did not use; a value there fails the source, because the
             answer is then not the search. A utm part is removed from the link of a job.
             "country_part": the name of the part of the address that names a country, for a search
             of the whole world whose service has the same search for one country, with the
             worldwide jobs in it. The rule below reads it from the shared pack for remote work.
             "by_hand": true: robots.txt of the service forbids the links of its jobs, and the
             answer gives no address of the employer. The job stays, its card and its line in a
             list say that the user opens the ad by hand, and the trial takes another job first.
    rss      The address of an RSS feed. The title, the link and the date are the ones of
             each item. Optional: "company" and "location", each an expression with one
             group, for the description of the item; "deadline", an expression with the
             groups y, m and d; "text": true when the description is the full ad text.
             A feed has no pages: {n} has no meaning here.
             With no "company", or when it finds nothing, the company is the field author
             or creator of the item. With no "deadline", the closing date is the field
             closingDate of the item.
    adzuna   The search address of one country, as the service documents it, with no page
             number. The reader adds the page, the two keys of the user and one title of the
             user for each search. Optional: "max_pages" (5).
For json and rss: an address with {q} has a search by word: it is read one time for each title of
the user (profile.targets.titles). With the field "place_address" of the source, the same search with
{place}, it is read one time for each title and each town of the user, with the limit and the rules
that the head of scripts/job_employer.py names. A user with no town gets "address".
For each kind: "pause", the seconds between two requests to one host (0.5). The entry holds the limit that the service names: 30 for a feed that
asks for 30 seconds between two calls.

The rules:
- A source is read only when its own status for the reader type api is on (scripts/sources.py)
  and its host is not on the list of hosts that are not read. Setup writes each source with
  the switch on, and the user can switch each source off.
- One request for one title: a service can stand two times in the files of the user, with a search of the
  whole world and with a search of the country. The country search holds the worldwide jobs too, so the
  search and the test of the sources leave the world search out (replaced). It stays when the country search
  is off, and when the user looks in a country that no country search names.
- Each address is opened through scripts/robots.py with the one client name, and it gets a
  line in the log of the run. robots.txt is not asked: a feed and a job API are interfaces
  that a service makes for programs. robots.txt is for the pages of a site, and the page
  reader asks it for each ad page.
- An address that gets an error (a status of 400 or more, or no answer) gets one more try
  after job_fetch.RETRY_PAUSE seconds, with the same client name: the request of
  scripts/fetch_ats.py. A 404 and a 410 get none. A block that the second request got too
  fails that one source: the next source is read, also when it is on the same host.
- The output names the source and gives the link back: "source" is the name of the entry, and
  "url" is the link that the service gives for the job. For the kind adzuna the source name
  is always "Adzuna".
- An item with the full ad text holds it as "jd" (Python only): such a job needs no ad page.
- The kind adzuna gives leads only: no text of its answer is kept, and the ad is read on the
  page of the employer. Its keys are profile.keys.adzuna_id and profile.keys.adzuna_key: no
  key is in a shared file. The reader is built and it is off: no live call was made yet.
  --live-test reads it for the one live test with a real key. After that test passes, the
  kind leaves the list UNTESTED of scripts/sources.py.
- The title filter is the one of scripts/fetch_ats.py: profile.targets.title_words and
  profile.targets.skip_words. With no title words, the titles of the user are the words: so
  a feed with no search by word gives only the items for the titles of the user.
  --all-titles turns it off.
- The place filter, only with "countries": a job is kept when the source names no country
  for it, or names a country of the pack (region.<pack>.countries and country_names).
- A job with a closing date that has passed is not kept.

The sources of one search (search_sources), for scripts/job_pass.py:
- One entry {"name", "enabled", "fetch", "pack"} for each source of each pack of the user that a
  reader of the system reads: "ats:<name>" for an employer board (scripts/fetch_ats.py),
  "site:<name>" for a site that is read by its pages (scripts/job_employer.py), "feed:<name>" for
  a feed or an API. A source that its reader refuses (its status is off) is in the list with
  "enabled": False, and no request goes to it. A name that two packs hold gets the pack in
  brackets in the second pack.
- Each source is read by its own call of its reader, for that source only. The search runs these
  calls at the same time, each in its own thread, so one slow source holds back no other source.
  A source that was forbidden, blocked or failed raises its status as the error.
- "old" of an entry of the three kinds is a function: after the read it gives the number of ads that
  fit and that were left out for their age. The report of the search names it (scripts/job_run.py).
- "place_filter": True is on the entry of a feed of the kind json that has no field "countries"
  and no search by word: a list of each job of a board, where only the place text of a job says
  where it is. The search drops a lead of such a source with a place abroad (job_flags.foreign).
  No other kind of source has this filter: an employer board is filtered by the country of the
  board, and a search by word and place asks the service for the place.
- A lead holds the pack of its source. The company of a job with no company is the
  name of an employer board, or the field "company" of the entry "page" of a site. For each
  other job with no company it is the name of the source, as a stand-in: the search drops a lead
  with no company, and a source that passes the test "a source works" must give the search its
  ads. The job card of such a job says so (scripts/job_cards.py). Such a lead has "stand_in": true:
  two of them with one title and one place stay two jobs when their links differ (scripts/job_pass.py).
- "part:<name>" is a source that a reader of the optional part reads (the folder that settings.path
  names "restricted-sources"): a source on a host of one of the five sources, with none of the three
  fields above, that is on for the reader type api (on by default, or switched on by the user). This file imports no code of
  that folder. It runs the file <a name of the five>.py there as a command (part_reader):
      search PACK DAYS   one status line {"status", "error"}, then one JSON line for each lead
      test PACK DAYS     the same, for the test of setup: one title and a small number of jobs
      page URL           {"status", "text"} of the page of one job; exit 3 after a block or a refusal
  A search ends after PART_TIMEOUT seconds, a test and the read of one page after TEST_TIMEOUT seconds.
  With no such folder, no such file or no switch there is no such source, and the page reader
  refuses the host as before. page_check sends the page of a job of such a source to its reader,
  one call at a time, and each other address to the page reader.

The leads by hand (inbox): one JSON lead in each line of the file settings.path("leads"), with
company, title, location, url, and optional posted, deadline, jd, jd_format. No title filter and
no date filter: a person chose them. A missing file gives no lead. Each lead is kept, whatever
the host of its link is: the page reader says for the link if it gets a request (job_fetch.py).

Test: python3 scripts/test_job_sources.py
"""
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import fetch_ats  # noqa: E402
import job_employer  # noqa: E402
import job_fetch  # noqa: E402
import job_flags  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

READER = fetch_ats.READER
PAUSE = 0.5  # seconds between two requests to one host, for an entry that names no pause
UNTESTED = sources.UNTESTED  # the kinds that never ran against the real service: off
CREDIT = {"adzuna": "Adzuna"}  # the source name that the service asks for
KEYS = {"adzuna": ("adzuna_id", "adzuna_key")}
ADZUNA_PAGE, ADZUNA_MAX_PAGES = 20, 5
TAG = re.compile(r"<[^>]+>")
PART_TIMEOUT = 3600  # seconds for one search of a reader of the optional part
TEST_TIMEOUT = 120  # seconds for its test in setup, and for the read of one page
DAYS = 30  # the value of {days} in an address when a read has no first day: the test of a source in setup


class NotAsked(PermissionError):
    """The service did not do the search of the address. A PermissionError: the list does not go on to its next page."""


def _day(value):
    """A date value as YYYY-MM-DD, or "". A number is a time in seconds or in milliseconds."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return fetch_ats.day(value * 1000 if abs(value) < 10 ** 11 else value)
        except (OverflowError, OSError, ValueError):
            return ""
    if not isinstance(value, str):
        return ""
    return value[:10] if sources.DATE.fullmatch(value[:10]) else fetch_ats.rfc_day(value)


def _text(value):
    """A JSON value as text: a text, a number, or the texts of a list. '' for each other value."""
    if isinstance(value, list):
        return ", ".join(filter(None, map(_text, value)))
    return str(value) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def _plain_link(url):
    """The link with no utm part in its query, so that one ad keeps one link. A link with no such part stays as it is."""
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    kept = [(key, value) for key, value in query if not key.startswith("utm_")]
    return url if len(kept) == len(query) else urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(kept)))


def parse_json(body, feed, base):
    """{address: job} for the jobs of one JSON answer."""
    found = {}
    for row in job_employer._rows(body, feed):
        if not isinstance(row, dict):
            continue
        link = job_employer._address(base, feed["link"], row)
        if urllib.parse.urlsplit(link).scheme not in ("http", "https"):
            continue
        link = _plain_link(link)
        at = lambda key: job_employer._dig(row, feed[key]) if feed.get(key) else None  # noqa: E731
        countries = at("countries")
        found.setdefault(link, {
            "title": _text(at("title")), "url": link, "location": _text(at("location")), "posted": _day(at("posted")),
            "company": _text(at("company")), "deadline": _day(at("deadline")), "jd": _text(at("text")),
            "countries": countries if isinstance(countries, list) else [countries]})
    return found


def parse_rss(body, feed):
    """{address: job} for the items of an RSS feed."""
    found = {}
    for item in ET.fromstring(body).iter("item"):
        link, about = (item.findtext("link") or "").strip().split("#")[0], item.findtext("description") or ""
        own = {child.tag.rsplit("}", 1)[-1]: (child.text or "").strip() for child in reversed(list(item))}  # the first of a name

        def part(key):
            m = re.search(feed[key], about, re.S) if feed.get(key) else None
            return html.unescape(TAG.sub("", m[1])).strip() if m and m.lastindex else ""

        due = re.search(feed["deadline"], about, re.S) if feed.get("deadline") else None
        try:
            deadline = dt.date(*(int(due[name]) for name in "ymd")).isoformat() if due else ""
        except (IndexError, ValueError, TypeError):
            deadline = ""
        if urllib.parse.urlsplit(link).scheme in ("http", "https"):
            found.setdefault(link, {
                "title": (item.findtext("title") or "").strip(), "url": link, "location": part("location"),
                "posted": fetch_ats.rfc_day(item.findtext("pubDate")),
                "company": part("company") or _author(own.get("author") or "") or _author(own.get("creator") or ""),
                "deadline": deadline or (fetch_ats.rfc_day(own.get("closingDate")) if not feed.get("deadline") else ""),
                "jd": about if feed.get("text") is True else ""})
    return found


def _author(text):
    """The employer in the author field of a feed item. A field in the form of the RSS rule, "address (name)",
    gives the name; an address alone names no employer."""
    named = re.fullmatch(r"\S+@\S+\s*\((.+)\)", text)
    return named[1].strip() if named else "" if "@" in text else text


def parse_adzuna(body):
    """{address: lead} for one answer of the search. No text of the answer is kept: leads only.
    The service marks the search words in a title with two stars: they are removed."""
    found = {}
    for row in json.loads(body)["results"]:
        link = row.get("redirect_url") or ""
        if urllib.parse.urlsplit(link).scheme in ("http", "https"):
            found.setdefault(link, {
                "title": _text(row.get("title")).replace("**", ""), "url": link,
                "location": _text((row.get("location") or {}).get("display_name")), "posted": _day(row.get("created")),
                "company": _text((row.get("company") or {}).get("display_name"))})
    return found


def fetch(source, http, titles=(), keys=None, since=None, today=None, towns=()):
    """(jobs, truncated) of one source. http(url) gives the text of an address. since and today are
    days as YYYY-MM-DD: the first day of the search, and the day of the search."""
    address, feed = source["address"], source["feed"]
    kind = feed["kind"]
    words = [urllib.parse.quote(title) for title in titles]
    if (kind == "adzuna" or "{q}" in address) and not words:
        raise ValueError("the source has a search by word, and the profile has no title")
    if kind == "adzuna":
        jobs, cut = {}, False
        limit = feed.get("max_pages", ADZUNA_MAX_PAGES)
        for word in words:
            for n in range(1, limit + 1):
                query = urllib.parse.urlencode({"app_id": keys[KEYS[kind][0]], "app_key": keys[KEYS[kind][1]],
                                                "results_per_page": ADZUNA_PAGE})
                page = parse_adzuna(http("%s/%d?%s&what=%s" % (address.rstrip("/"), n, query, word)))
                jobs = {**page, **jobs}
                if len(page) < ADZUNA_PAGE:
                    break
            else:
                cut = True
        return list(jobs.values()), cut
    urls, left_out = job_employer.searches(source, titles, towns, page=False)
    by_town = bool(towns and source.get("place_address"))
    if kind == "rss":
        found, _ = job_employer.read_searches(urls, lambda url: (parse_rss(http(url), feed), False), by_town)
        return list(found.values()), left_out
    if kind != "json":
        raise ValueError("unknown kind of feed")

    def pages():
        """The reader of the pages of one search."""
        ended = False

        def one(url):
            nonlocal ended
            if ended:
                return {}
            body = http(url)
            ignored = feed.get("ignored") or []
            for path in [ignored] if isinstance(ignored, str) else ignored:
                if job_employer._dig(json.loads(body), path):  # the answer is then the whole list of the service, not the search
                    raise NotAsked("the service ignored a part of the address of this source: the entry needs a repair")
            found = parse_json(body, feed, url)
            # a page with no job of the wanted days is the last one. Its older jobs are given: read() keeps or counts them
            ended = bool(feed.get("newest_first") and since) and not any(
                not job["posted"] or job["posted"] >= since for job in found.values())
            return found
        return one

    days = (dt.date.fromisoformat(today or dt.date.today().isoformat()) - dt.date.fromisoformat(since)).days if since else DAYS
    found, cut = job_employer.read_searches(
        [url.replace("{days}", str(max(1, days))) for url in urls],
        lambda url: job_employer._paged(url, feed, pages(), lambda seconds: None), by_town)
    return list(found.values()), cut or left_out


def refusal(items, source, keys=None, live_test=False):  # noqa: A002 - the same name as in scripts/sources.py
    """The reason why a source is not read, or None. No request is made for a refused source."""
    kind = source["feed"].get("kind")
    if kind in UNTESTED and not live_test:
        return "this reader is built and not tested with the real service yet: it is off"
    if not sources.on(source.get("status", {}).get(READER)):
        return "this source is off: its status has no switch that is on"
    if not sources.may_open(items, source["address"], READER):
        return "the host is on the list of hosts that are not read"
    if not all((keys or {}).get(name) for name in KEYS.get(kind, ())):
        return "the user has no key for this service"
    return None


class Shared:
    """The answers of one search by their address. Two packs of a user can hold the same source, and they are read at
    the same time: the second one waits for the answer of the first, and each keeps the jobs of its own countries."""

    def __init__(self):
        self.answers, self.locks, self.lock = {}, {}, threading.Lock()

    def __call__(self, url, ask):
        with self.lock:
            one = self.locks.setdefault(url, threading.Lock())
        with one:
            if url not in self.answers:
                self.answers[url] = ask()  # a refusal is an answer too; an error is none
            return self.answers[url]


def read(items, countries=(), names=(), titles=(), words=(), skip=(), keys=None, since=None, all_titles=False,  # noqa: A002
         live_test=False, today=None, get=fetch_ats._get, sleep=time.sleep, only=None, towns=(), shared=None):
    """One status dict for each feed and API of the sources, each followed by its jobs. only: the
    name of the one source to read; each other source gets no line and no request. shared: the answers
    that the other packs of the user got in this search (Shared)."""
    wanted = frozenset(str(value).casefold() for value in (*countries, *names))
    words = words or titles
    today = (today or dt.date.today()).isoformat()
    called = set()

    for source in items:
        feed = source.get("feed")
        if not feed:
            continue
        name = CREDIT.get(feed.get("kind")) or source.get("name") or source["address"]
        if only is not None and name != only:
            continue

        def line(status, jobs=0, error=""):
            return {"source": name, "status": status, "jobs": jobs, "error": error}

        reason = refusal(items, source, keys, live_test)
        if reason:
            yield line("off", error=reason)
            continue

        def door(url):
            """One real request: the address of the source, or a redirect."""
            target = urllib.parse.urlsplit(url).netloc.lower()
            if not sources.may_open(items, url, READER):
                raise robots.Forbidden("the host is on the list of hosts that are not read")

            def ask():
                if target in called:
                    sleep(feed.get("pause", PAUSE))
                called.add(target)
                return get(url)
            return shared(url, ask) if shared else ask()

        def http(url):
            return robots.fetch(url, robots.INTERFACE, door).decode("utf-8", "replace")

        try:
            jobs, truncated = fetch(source, http, titles, keys, since, today, towns)
        except robots.Blocked as error:
            yield line("blocked", error=str(error))
            continue
        except robots.Forbidden as error:
            yield line("forbidden", error=str(error))
            continue
        except Exception as error:  # one dead source must not stop the others
            kind = type(error).__name__  # with a key no text is printed: the text of an error can hold an address
            yield line("failed", error=kind if feed["kind"] in KEYS else f"{kind}: {error}")
            continue
        given = len(jobs)
        fits = [job for job in jobs
                if (not job.get("deadline") or job["deadline"] >= today)
                and (all_titles or fetch_ats.on_track(job["title"], words, skip))
                and fetch_ats.in_place(job.get("countries") or (), wanted)]
        jobs = [job for job in fits if fetch_ats.in_time(job, since, today)]
        yield {**line("truncated" if truncated else "ok", len(jobs)), "all": given,  # all: before the filters
               **fetch_ats.too_old(len(fits) - len(jobs))}
        for job in jobs:
            yield {"source": name, **{key: value for key, value in job.items()
                                      if key != "countries" and (value or key in ("title", "url", "location", "posted"))}}


def _world_searches():
    """The searches of the shared pack for remote work whose service has the same search for one country."""
    try:
        with open(os.path.join(settings.ROOT, "regions", "global-remote", "sources.json"), encoding="utf-8") as f:
            return [source for source in json.load(f)["sources"] if (source.get("feed") or {}).get("country_part")]
    except (OSError, ValueError, KeyError):
        return []


def replaced(pack):
    """The addresses of the world searches of a pack that a country search of the user replaces (REPLACED)."""
    optional, keys = fetch_ats._optional, fetch_ats._optional("profile.keys", {})
    world, found = {source["address"]: source["feed"]["country_part"] for source in _world_searches()}, set()
    place = lambda url: (sources._host(url), urllib.parse.urlsplit(url).path)  # noqa: E731
    every = [(items, source) for name in dict.fromkeys([*optional("profile.regions", []), pack]) for items in [sources.load(name)]
             for source in items if source.get("feed") and refusal(items, source, keys) is None]
    for source in sources.load(pack):
        part = world.get(source["address"])
        if not part or not source.get("feed"):
            continue
        searched = {one["country"] for _, one in every if place(one["address"]) == place(source["address"])
                    and urllib.parse.parse_qs(urllib.parse.urlsplit(one["address"]).query).get(part)}
        wanted = {str(code).upper() for code in optional(f"region.{pack}.countries", [])}
        if not source["feed"].get("countries"):  # its place field decides, for each country of the user
            wanted |= job_flags.wanted_countries()
        if searched and wanted - {"ZZ"} <= searched:  # ZZ: no country (the pack for remote work)
            found.add(source["address"])
    return found


def run(pack, since=None, all_titles=False, **more):
    optional, left = fetch_ats._optional, replaced(pack)
    return read([source for source in sources.load(pack) if source["address"] not in left],
                optional(f"region.{pack}.countries", []), optional(f"region.{pack}.country_names", []),
                optional("profile.targets.titles", []), optional("profile.targets.title_words", []),
                optional("profile.targets.skip_words", []), optional("profile.keys", {}), since, all_titles,
                **{"towns": job_flags.search_towns(pack), **more})


REPLACED = "the search of this service for your country holds these jobs too, so this one is not asked"
FAILED = ("forbidden", "blocked", "failed")  # the status of a source that gave no list


def inbox(path, items=None):
    """The leads by hand of the file at path. Each lead is kept, whatever the host of its link is. items is not used."""
    try:
        with open(path, encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []
    leads = []
    for row in rows:
        if not isinstance(row, dict):
            leads.append(None)  # the search counts it as a lead with no company and title
            continue
        text = lambda key: row[key] if isinstance(row.get(key), str) else ""  # noqa: E731
        lead = {"company": text("company"), "title": text("title"), "location": text("location"), "url": text("url") or None,
                "posted": text("posted") or None, "deadline": text("deadline") or None, "jd": text("jd") or None,
                "jd_format": text("jd_format") or "html"}
        leads.append(lead)
    return leads


def _jobs(lines):
    """The jobs in the lines of one source. A source that was forbidden, blocked or failed, with no job, raises its status."""
    lines = list(lines)
    jobs = [line for line in lines if "status" not in line]
    bad = [line for line in lines if line.get("status") in FAILED]
    if bad and not jobs:
        raise RuntimeError("; ".join(f"{line['status']}: {line['error']}" for line in bad))
    return jobs


def part_reader(items, url):
    """The file of the reader of the optional part for an address, or None. There is one when the host
    holds the name of one of the five sources, the user switched on the reader type api for a source
    with that name, and the folder of the part holds the reader of that name."""
    names = lambda address: [part for part in (sources._host(address) or "").split(".") if part in sources.RESTRICTED]  # noqa: E731
    for name in names(url):
        status = [source.get("status", {}).get(READER) for source in items if name in names(source.get("address"))]
        path = os.path.join(settings.path("restricted-sources"), name + ".py")
        if any(isinstance(s, dict) and s.get("state") in sources.SWITCH and sources.on(s) for s in status) and os.path.isfile(path):
            return path
    return None


def _part(path, *args, run=subprocess.run, timeout=TEST_TIMEOUT):
    """One call of a reader of the optional part: (exit code, the text that it printed). It runs with the
    Python of the project environment, which holds the library of a reader, whatever Python runs this file.
    A reader that gives no answer in its time is stopped: TimeoutError."""
    try:
        done = run([settings.path("python"), "-B", path, *args], capture_output=True, encoding="utf-8", errors="replace",
                   stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise TimeoutError(f"the reader gave no answer in {timeout} seconds and was stopped") from None
    return done.returncode, done.stdout


def part_search(path, pack, days, run=subprocess.run, test=False):
    """The leads of one search of a reader of the optional part. A reader that is off gives none.
    A block or a failure with no lead raises. Each call asks the reader, and the reader asks its
    site: this function keeps no lead and no answer. Setup keeps the answer of its test for the first
    search of the same day (keep, kept). test: the small search of setup."""
    try:
        code, text = _part(path, "test" if test else "search", pack, str(days), run=run,
                           timeout=TEST_TIMEOUT if test else PART_TIMEOUT)
    except TimeoutError as error:
        raise RuntimeError(f"failed: {error}") from None
    try:
        status, *leads = [json.loads(line) for line in text.splitlines() if line.strip()] if code == 0 else [None]
        state, error = status["status"], status.get("error", "")
    except (ValueError, TypeError, KeyError):
        raise RuntimeError("failed: the reader of the optional part gave no status") from None
    if state in FAILED and not leads:
        raise RuntimeError(f"{state}: {error}")
    return [lead for lead in leads if isinstance(lead, dict)]


def _kept_file(pack):
    return os.path.join(settings.path("logs"), f"setup-sources-{pack}-first.json")


def _kept(pack):
    try:
        with open(_kept_file(pack), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def keep(pack, address, today, state, error, leads):
    """Setup keeps the answer of its test of a reader of the optional part: the first search of the same day
    takes it, so the site gets one request for the test and the first search."""
    data = {**_kept(pack), address: {"day": today.isoformat(), "state": state, "error": error, "leads": leads}}
    os.makedirs(settings.path("logs"), exist_ok=True)
    with open(_kept_file(pack), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def kept(pack, address, today, days):
    """The leads that the test of setup read today, one time: the next search asks the reader. None: setup read
    nothing today. A test that got no lead (no answer in its time, a refusal) raises on each search of that day:
    no new request goes to the site after it."""
    data = _kept(pack)
    entry = data.get(address)
    if not isinstance(entry, dict) or entry.get("day") != today.isoformat():
        return None
    if not entry.get("leads"):
        state = entry.get("state") if entry.get("state") in FAILED else "failed"
        raise RuntimeError(f"{state}: {entry.get('error') or 'the test of setup got no ad'} (the test of setup asked this "
                           "site today: no second request is made on the same day)")
    del data[address]
    with open(_kept_file(pack), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    since = (today - dt.timedelta(days=days)).isoformat()
    return [lead for lead in entry["leads"] if isinstance(lead, dict) and (lead.get("posted") or since) >= since]


def page_check(items, check=None, run=subprocess.run):
    """The page reader of a search: check(url) -> (status, text). The page of a job of a source of the
    optional part goes to the reader of that source, one call at a time. Each other address goes to
    the page reader of scripts/job_fetch.py, which refuses a host that is not read. check.asked is the
    same reader for a link that the user gave (job_fetch.make_check)."""
    check = check or job_fetch.make_check(items)
    one_at_a_time = threading.Lock()

    def read(url, other=check):
        path = part_reader(items, url)
        if not path:
            return other(url)
        with one_at_a_time:
            code, text = _part(path, "page", url, run=run)
        if code == 3:
            raise job_fetch.Blocked("the reader of this source refused the address, or the site refused the request")
        try:
            page = json.loads(text) if code == 0 else None
            return int(page["status"]), str(page["text"])
        except (ValueError, TypeError, KeyError):
            raise OSError("the reader of the optional part gave no page") from None

    read.asked = lambda url: read(url, getattr(check, "asked", check))
    return read


def search_sources(today, days, first=False):
    """The sources of each pack of the user for one search of the last `days` days. first: the first search of the
    user, which opens some older ads of a site for their closing date (job_employer.OLD_ADS)."""
    since = (today - dt.timedelta(days=days)).isoformat()
    keys = fetch_ats._optional("profile.keys", {})
    packs = settings.get("profile.regions")
    shared = Shared() if len(packs) > 1 else None
    readers = (("ats", "ats:", lambda pack, name: fetch_ats.run(pack, since, only=name),
                lambda items, source: fetch_ats.refusal(items, source)),
               ("page", "site:", lambda pack, name: job_employer.run(pack, since, only=name, first=first),
                lambda items, source: job_employer.refusal(items, source)),
               ("feed", "feed:", lambda pack, name: run(pack, since, only=name, shared=shared),
                lambda items, source: refusal(items, source, keys)))
    found = {}
    for pack in packs:
        items, left = sources.load(pack), replaced(pack)
        for field, prefix, lines, refused in readers:
            for source in items:
                if not source.get(field) or field == "feed" and source["address"] in left:
                    continue
                name = source.get("name") or source["address"]
                if field == "feed":
                    name = CREDIT.get(source[field].get("kind")) or name
                employer = name if field == "ats" else ""
                if field == "page" and isinstance(source[field].get("company"), str):
                    employer = source[field]["company"]  # a recruiter, or the job page of one employer

                old = {"count": 0, "more": None}

                def fetch(lines=lines, name=name, employer=employer, pack=pack, old=old):
                    given = list(lines(pack, name))
                    old["count"] = sum(line.get("old", 0) for line in given if "status" in line)
                    old["more"] = next((line["more"] for line in given if "status" in line and line.get("more")), None)
                    return [{"company": job.get("company") or employer or name, "title": job.get("title") or "",
                             "location": job.get("location") or "", "url": job.get("url"), "posted": job.get("posted") or None,
                             "deadline": job.get("deadline") or None, "jd": job.get("jd") or None, "pack": pack,
                             **({} if job.get("company") or employer else {"stand_in": True}),
                             **({"page": job["page"]} if job.get("page") and not job.get("jd") else {})}  # read already
                            for job in _jobs(given)]

                label = prefix + name
                if found.get(label, {"pack": pack})["pack"] != pack:  # the same name in two packs: two sources
                    label = f"{label} ({pack})"
                entry = found.setdefault(label, {"name": label, "enabled": False, "fetch": fetch, "pack": pack, "addresses": [],
                                                 "old": lambda old=old: old["count"],  # the ads that its last read left out for their age
                                                 "more": lambda old=old: old["more"]})  # the command for more ads of a site that was cut
                entry["addresses"].append(source["address"])  # for the state of the pack after a search (job_run.follow_sources)
                if field == "feed" and source[field].get("kind") == "json" and not source[field].get("countries") \
                        and "{q}" not in source["address"]:
                    entry["place_filter"] = True  # a list of each job of a board, with no country field: the place text decides
                entry["enabled"] = entry["enabled"] or refused(items, source) is None  # two entries with one name: one line
        for source in items:  # the readers of the optional part: only a source that the user switched on
            path = None if any(source.get(field) for field, *_ in readers) else part_reader(items, source["address"])
            if not path or source["reader"] != READER or not sources.on(source["status"].get(READER)):
                continue  # the switch of this source itself decides

            def fetch(path=path, pack=pack, name=source.get("name") or source["address"], address=source["address"]):
                leads = kept(pack, address, today, days)  # the answer of the test of setup serves the first search
                return [{"company": lead.get("company") or name, "title": lead.get("title") or "", "location": lead.get("location") or "",
                         "url": lead.get("url"), "posted": lead.get("posted") or None, "deadline": None,
                         "jd": lead.get("jd") or None, "pack": pack, **({} if lead.get("company") else {"stand_in": True})}
                        for lead in (part_search(path, pack, days) if leads is None else leads)]

            label = "part:" + (source.get("name") or source["address"])
            if found.get(label, {"pack": pack})["pack"] != pack:
                label = f"{label} ({pack})"
            found.setdefault(label, {"name": label, "enabled": True, "fetch": fetch, "pack": pack, "addresses": [source["address"]]})
    return list(found.values())


def main(args):
    since = None
    flags = {flag: flag in args for flag in ("--all-titles", "--live-test")}
    args = [a for a in args if a not in flags]
    try:
        if "--since" in args:
            i = args.index("--since")
            since = dt.date.fromisoformat(args[i + 1]).isoformat()
            del args[i:i + 2]
        if len(args) != 1 or args[0].startswith("-"):
            raise ValueError
    except (ValueError, IndexError):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        for line in run(args[0], since, flags["--all-titles"], live_test=flags["--live-test"]):
            print(json.dumps({k: v for k, v in line.items() if k != "jd"}, ensure_ascii=False))  # the ad text is for Python
    except (sources.SourcesError, settings.SettingsError) as error:
        print(f"job_sources: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
