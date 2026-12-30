#!/usr/bin/env python3
"""The tool of `/setup sources`: it saves each checked source, it counts against the two
limits, and it keeps the log of each address that a run asks for.

The agent of the command finds the candidates and reads the terms. This file does each part
that must not depend on an agent: the save after each source, the stop at a limit, the
refusals, the test "a source works" and the state of the region. It writes configuration
only: the sources file of the pack, and the two files of the run in the folder of the logs.

Commands:
    start [PACK [COUNTRY]]     begin a run, or go on with the run that was stopped. With no
                               pack: the first pack of the profile. With no country: the
                               country of the person when the pack covers it, else the
                               first country of the pack. It prints what was kept.
    fetch PACK URL [--plain]   the text of one page, through the page reader: the terms, a
                               page with links. --plain: one plain request, with its status.
                               The page is kept for the run: a second look makes no request
    may PACK READER URL        for an agent in a browser, before it opens an address:
                               exit 0 it may, exit 1 it may not
    add PACK JSON              save one checked source (the form: below). It
                               counts as one candidate.
    read PACK ADDRESS          read one saved source with its reader and print its ads, each
                               with a number
    task PACK ADDRESS          for a browser reader of the five sources that is on: take its
                               one search of the week and print the task of the agent
    read PACK ADDRESS --lines  for the same reader: take the lines of the agent from the input,
                               and print the ads that passed, each with a number
    test PACK                  read and test each source of the pack that is on and that has a
                               reader: one line for each, with the seconds that its read and
                               its test took, and the cause of each "fails".
                               The filter judges the ads: the title filter of the search, the
                               places of the user and the levels that the user excluded. A
                               source that was judged by hand in this run (--region, --job)
                               keeps that test: it is not read again. A source that was tested
                               today for the same titles, places and levels keeps its test too
    test PACK ADDRESS [--region N,N] [--job N,N] [--links-page URL] [--form]
                               the test "a source works" (its rules: below) on the
                               ads of `read`. --region: the numbers of the ads in the
                               region. --job: the numbers of the ads for a title of the
                               user. With no numbers the filter judges the ads, as for
                               `test PACK`. --links-page: for a website with a search by word, a
                               page of the site that holds a link of that search. It is saved in
                               the entry as "links_page", and `test PACK` takes it. --form:
                               the search needs a form. It saves the test and the state.
    fit PACK [ADDRESS yes|no]  the employers of the shared pack, each with what it does. no: this
                               employer does not fit the direction of the user, so `test PACK`
                               leaves it out until the titles, places or levels change. It stays on
    tokens PACK                add the tokens that the system measured since the last measure. It works
                               also after `end`, for the run that ended.
    end PACK                   save the state of the region and end the run
    log PACK [--all]           each address of the log with its robots.txt result. Exit 1
                               when a line names a host of the five sources that no reader of
                               the pack is on for. --all: also the
                               kept logs of the runs before.
    screen PACK [quotes]       the sources in plain words: one count, then one line for each group
                               with the names of its sites. The sources that are on come first
                               (at the top the ones whose terms forbid automated reading), then
                               the sources that are off for one of three reasons. No text of
                               the terms and no saved status word is shown.
                               quotes: the full text. One line for each site: its name, what
                               its reader reads, what its terms say, and the cause when its
                               test did not pass. Below it the address, the deciding sentence,
                               its link, the date it was read, and the fixed text of a reader
                               of the five sources.
    switch PACK ADDRESS show|on|off
                               show: the text that the user reads before the switch of one
                               source. on, off: save the switch of the user. The status stays.
                               off: it prints the sites that worked in the last test of the
                               shared pack, and which of them are not on
    ads PACK ADDRESS NUMBER    the most ads that one read of a site opens: a higher number gives more jobs and
                               costs more requests. It works for a source with the field "page", at each time,
                               and it keeps the test of the site. A paged list gets more pages in the same
                               measure
    remove PACK ADDRESS        remove one source that the user added, from the sources file of
                               the pack of the user. A source of the shared pack (the folder
                               regions/) and a source of the five sites are not removed: the
                               command says how to switch it off.
    outside PACK ADDRESS on|off
                               the option of the user for one source that is read as a list
                               page: read it through the outside reader. It prints what that
                               reader sees.
    optional PACK              the readers of the five sources, each with its state and its
                               fixed text. With no such folder: none.
    optional PACK SOURCE READER on|off
                               the switch of the user for one of these readers. SOURCE is the
                               name on the screen or the short name in its brackets. Capital
                               letters do not count. It prints
                               the fixed text of the source and saves the switch.

Exit 3 means "save and stop": a limit is reached. All that was checked is saved.

The form of a source entry, the JSON of `add`: one example for each reader. Write the real status
in place of the status of the example: the state, the deciding sentence of the terms, its link and
the date of the read. "local": true is for a source of the country only. Open no file of scripts/ to
learn a form or a cause: this text has them.
  A feed or an API that gives JSON:
    example: {"reader": "api", "name": "Musterjobs", "address": "https://api.musterjobs.example/jobs?what={q}&page={n}", "country": "DE", "local": true, "feed": {"kind": "json", "rows": "results", "title": "title", "link": "{url}", "company": "company.name", "location": "place", "posted": "created"}, "status": {"api": {"state": "allowed", "quote": "The API is free for each use.", "link": "https://musterjobs.example/terms", "read": "2030-06-01"}}}
  An RSS feed:
    example: {"reader": "api", "name": "Musterfeed", "address": "https://musterfeed.example/jobs.rss", "country": "DE", "feed": {"kind": "rss"}, "status": {"api": {"state": "allowed", "quote": "You may read the feed with a program.", "link": "https://musterfeed.example/terms", "read": "2030-06-01"}}}
  The board of one employer on an ATS ("ats" is the name of the system):
    example: {"reader": "api", "ats": "greenhouse", "name": "Musterlager GmbH", "address": "https://boards.musterlager.example/v1/boards/musterlager/jobs?content=true", "country": "DE", "local": true, "status": {"api": {"state": "allowed", "quote": "The job list is public.", "link": "https://musterlager.example/terms", "read": "2030-06-01"}}}
  A list page of a site:
    example: {"reader": "pages", "name": "Musterstellen", "address": "https://musterstellen.example/search?q={q}&page={n}", "country": "DE", "local": true, "page": {"kind": "list", "link": "/job/[0-9]+", "first": 1}, "status": {"pages": {"state": "unclear", "quote": "The terms name no automated reading.", "link": "https://musterstellen.example/terms", "read": "2030-06-01"}}}
  The sitemap of a site:
    example: {"reader": "pages", "name": "Beispiel Logistik AG", "address": "https://beispiel-logistik.example", "country": "DE", "local": true, "page": {"kind": "sitemap", "link": "stellenangebot-[0-9]+"}, "status": {"pages": {"state": "allowed", "quote": "You may read our job list with a program.", "link": "https://beispiel-logistik.example/terms", "read": "2030-06-01"}}}
  The JSON data of a page, or an address that gives JSON:
    example: {"reader": "pages", "name": "Probe Spedition", "address": "https://probe-spedition.example/jobs.json", "country": "DE", "local": true, "page": {"kind": "json", "rows": "jobs", "title": "name", "link": "/jobs/{id}", "location": "city"}, "status": {"pages": {"state": "allowed", "quote": "You may copy our job ads.", "link": "https://probe-spedition.example/terms", "read": "2030-06-01"}}}
  A site that an agent in a browser reads in the weekly search (no reader field, and no test here):
    example: {"reader": "browser", "name": "Nordhafen Lager", "address": "https://nordhafen.example/karriere", "country": "DE", "local": true, "status": {"browser": {"state": "unclear", "quote": "The terms name no automated reading.", "link": "https://nordhafen.example/terms", "read": "2030-06-01"}}}
- {q} works in the address of a feed of the kinds json and rss and of a page of the kinds list and json:
  the reader asks one time for each title of the user. It has no meaning for the board of an employer
  and for a sitemap. {n} is the number of a page of a paged list.
- "place_address" is a second address for a site whose search takes a town, on the same host: "address"
  with {place} at the place of the town. "address" itself holds no place.
    "address": "https://musterstellen.example/search?q={q}", "place_address": "https://musterstellen.example/search?q={q}&where={place}"
  A user with towns in profile.places gets one search for each title and each town, with the name of
  region.PACK.city_names. A user with no town (a whole country, or remote work only) gets "address". One
  read of a site makes 20 searches at most, or one for each title when there are more titles. In the
  path of an address the town is written as reggio-nell-emilia. Read the search of one real town first:
  a site that takes a number for a place, or a form, has no such address.
- "link" of a list page and of a sitemap is a regular expression that is searched in the address of
  each link: the address of a job page holds it. "link" of the kind json, of a feed and of a page, is
  the address of a job: one path as {a.b}, or a text with {path} parts.
- "by_hand": true in a feed says that robots.txt of the service forbids the links of its jobs, and that the
  feed gives no address of the employer. The job stays in the list, and the user opens its ad by hand.
- `add` answers "invalid: page" or "invalid: feed" when the entry lacks a field of its kind: "link"
  for list and sitemap, "link" and "title" for json.
- "links_page" of a website with a search by word is a page of the site that holds a link of that search.
  Give it in the entry: `test PACK` needs it. --links-page is an option of `test`, never of `read`. One `read` serves one `test`: after a test,
  read the source again before the next test of it.
- The states of a status. allowed: a sentence of the service permits this use, with no consent to ask for. unclear:
  no sentence permits it, or only with a consent, the terms or robots.txt cannot be read, or two texts differ. forbidden: the terms or robots.txt
  forbid it. blocked: the site refused the request; the source is off and has no switch.
- The names of "ats", and the address of each. greenhouse, ashby, lever, recruitee: the list as JSON.
  personio: the XML list. teamtailor: the RSS feed. smartrecruiters: the path ends with
  companies/<company>/postings. workday: the path is wday/cxs/<tenant>/<site>/jobs.
- More fields of a "feed" of the kind json, each a path as in a.b.c: "company", "location", "posted",
  "deadline", "text" (the full ad text), "countries". With no "rows" the JSON itself is the list. A date
  starts with YYYY-MM-DD, or it is a number of seconds. For the kind rss: "company" and "location" are
  an expression with one group for the description, and "text": true says that the description is the
  full ad. The kind adzuna takes the search address of one country, and needs the two keys of the user.
- More fields of a "page": "company" (the one employer of the site), "location" and "posted" for the kind
  json, and for the kind list "split" (the sign between title and place in the text of a link) and "range"
  (an expression with two groups for a text such as "7 - 12 of 300").
- For each paged address: "first" (0) is the first number of {n}, "step" (1) its step, "max_pages" (10) the
  most pages. "pause" is the seconds between two requests. For a page, "max_ads" is 50, and the command ads changes it. "newest_first":
  true ends a feed at the first page with no new day.
- How the test judges an ad. A source works when one ad has three marks. For a title: the title holds a
  word of profile.targets.title_words (with none: a title of the list), no skip word and no excluded
  level. In the region: its place is a place of the user, remote work, or a country of the search, or the ad came from a
  search of the site for a town of the user (place_address), which gives the towns around it too; a
  town counts with each name that region.PACK.city_names gives it. Live: the page answers 200 and its
  text holds no word of region.PACK.closed_words, or the ad came with its full text and its closing date
  has not passed. The test opens 5 pages at most. The line "it gave N ads, none for your titles
  and places" gives the count of each mark. "It gave no ad" says that the site itself gave none. "It was not asked"
  says that the reader made no request: read the ads of `read`, and give --region and --job when the filter is wrong.
- The state of the region. ready: At least 3 sources work, 2 of them "local", and 2 gave a live ad for a
  title. A source whose ads got scores, all below the limit of a job card, does not count for it. limited: one works. by hand only: none works. Sources on one platform count as one.
- What a refusal says. "forbidden": robots.txt or the terms close the address. "blocked": the site
  answered 401, 403, 429 or a check for a robot. Both are final for this address in this run. "failed":
  each other problem, also a JSON list that the site refused. exit 3: a limit is reached, save and stop.

The rules:
- The two limits: computer.loops.source_candidates (20 at the start) checked candidates, and
  profile.limits.agents_week_tokens (60M at the start) tokens. At a limit `add` saves nothing
  new. The run counts the tokens that the command reports with `tokens`. It cannot measure
  the tokens of the session by itself.
- Each `add` and each `test` saves at once, with one new file that replaces the old one. A
  forced stop loses no saved source. `start` goes on with the same counts.
- The five sources of scripts/sources.py (RESTRICTED) get no entry from `add`. Their readers
  are in the folder that settings.path names "restricted-sources". This file reads two kinds
  of data file there and imports no code: texts.json (the fixed texts) and entries/*.json
  (one reader each: {"format": 1, "source": a name of RESTRICTED, "packs": [...] or absent
  for each pack, "entry": a source in the form of scripts/sources.py, "default": true or
  absent, "recommended": true or absent, "first": a sentence or absent, "install": the name
  of a file of the folder or absent}). When the folder is not there, there is no such reader
  and no switch. For a reader with "recommended" the command `optional PACK` prints the
  sentence RECOMMENDED after the fixed text. For a reader with "first" it prints that
  sentence before the fixed text: what the user can use beside this reader. For a reader
  with "install" that is on, `optional PACK` and `optional ... on` print the command of the
  install step of that reader. This file runs no install. A text with no switch that has
  "countries" is shown only for a pack of one of these countries.
- A reader with "default" is on by default. `start` writes its entry into the sources file
  of the pack at the begin of a new run, with the switch on and the mark "by_default" in
  each status of the entry, and it names these readers in "on by default". It does so one
  time: an entry that the file holds is never written again, so a reader that the user
  switched off stays off. The state stays as the entry names it (unclear or forbidden).
- A second group is on by default: each source of the shared pack (the folder regions/) with
  the mark "default". These are the job sites that an agent in a browser reads in the weekly
  search. `start` switches them on at the begin of a new run, with the mark "by_default" in
  each status that is unclear or forbidden, and it adds a source that the file of the user
  does not hold. A source whose status holds a switch stays as it is: the "off" of the user
  is kept. The state stays as the pack names it.
- `start` also adds, at the begin of a new run, each source of the shared pack that the file of
  the user does not hold: a source that a newer pack brings. A source of the pack is never
  removed from the file of the user, so a source that is not there is a new one.
- Remote work: when a place of the user (profile.places) holds the word "remote", `start` adds in
  the same way each source of the shared pack for remote work (regions/global-remote/) to the
  pack of the run. So setup needs no research for the job boards of remote work.
- A reader of the five sources with no "default" is off until the user switches it on:
  `optional ... on` copies its entry into the sources file of the pack. The switch sets each
  status of the entry.
- Each source that setup finds is on by default. An allowed source is on with no switch. For
  a source whose terms are unclear or forbid automated reading, `add` writes the switch and
  the mark "by_default" into the status of its reader type: the state stays as the terms
  say, with the quoted sentence, and it is shown as "unclear, on by default" or "forbidden,
  on by default". `start` does the same at the begin of a new run for each saved source with
  no switch yet. An entry that comes to `add` with a switch is refused: setup writes it.
- The user can switch each source off, and on again (the command switch): a source that the
  user switched off is in the group "your choice". `add` and `start` keep a switch that a
  status holds when the state of the status did not change, so an "off" of the user stays.
- The four groups, by what the user can do. "blocked": the site refused a request. "off": the
  source has no status, or it needs a reader that is not built. "on": allowed, or switched on
  by the user. "your choice": unclear or forbidden, with a switch. A source that the user
  switched on is in "on" and keeps its status, and so does each source that is on by default:
  each source that setup found. So "your choice" holds what the user switched off. A
  reader of the five sources that has no saved entry is in "your choice". An allowed source,
  a source of "off" and a blocked source have no switch.
- The page reader of setup is local: it reads the terms of a site. A source that is read as a
  list page is read through the outside reader when the user picked no reader for it, and
  the command outside sets the choice of the user for one source. The outside reader is a service
  of another company, and it sees the address of each page that it reads.
- `end` saves the day on which the run ended, also a run that found no source. The state of setup
  reads it: the step is done when a run ended and the score check after it ended
  (`setup_state.py done sources`). A new run removes both days.
- A block is a "no": the status of the source becomes blocked, and the host gets no new
  request in this run, also not from the next command.
- The log, the kept ads and the kept pages of `fetch` are those of one run: a new run begins with none. The log of the
  run before is not removed: it gets the start day of its run and a number in its name, in
  the same folder. One `read` serves one `test`. The answer of the read of a reader of the five
  sources is kept for the first search of the same day (job_sources.keep): the site gets one
  request for the test and that search, and none after a read with no ad.
- The log holds no value of a query: such a value can be a key or a title of the user.
- `read` tests the first 30 ads of a source. The search address of a website with a search by
  word (reader type pages, {q} in the address) must be a link of the page that --links-page
  names. An interface for programs and a source of the shared pack need no such page.
- A source of the reader type api or pages with no entry for a reader of the system (feed,
  ats, page) gets the state "needs a reader". The other reader types have no test here.
- One case is different: a source of the reader type api that a reader of the optional part
  reads, and that is on (on by default, or switched on by the user). `read` gives the leads of
  the small search of that reader: one title and few jobs, over PART_DAYS days. It ends after
  job_sources.TEST_TIMEOUT seconds at most, and one run reads each such source one time, also
  when the site refused the request or the time was over. `test` tests
  them as the items of a source with no search by word. The page of a lead with no ad text is
  read by the reader of its site. A search after it asks the site again: no lead is kept for
  the day. So a reader that is on by default counts for the state of the region.
- A second case: a source of the reader type browser that the browser reader of the optional
  part reads (the file BROWSER_FILE there), and that is on. An agent in a browser reads its
  list pages, so the test has three commands. `task` prints the task of the agent: it takes
  the one search of the week of that reader, over PART_DAYS days. The agent does the task in
  a browser that is logged in to nothing, and asks the reader before each address. Then
  `read --lines` gives the lines of the agent to the reader, which keeps the leads that pass
  and adds them to the jobs that the next search takes in. `test` tests these leads as the
  ads of a source with no search by word: a lead has no ad text, so the page reader opens
  the pages, under the rules of the host of each page. Each other source of the reader type
  browser has no test here.

Test: python3 scripts/test_setup_sources.py
"""
import datetime as dt
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import fetch_ats  # noqa: E402
import job_employer  # noqa: E402
import job_fetch  # noqa: E402
import job_flags  # noqa: E402
import job_levels  # noqa: E402
import job_sources  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import source_works  # noqa: E402
import sources  # noqa: E402
import text_script  # noqa: E402

STOP = 3  # the exit code of "save and stop"
TESTED = 30  # the ads of one source that a test reads
PART_DAYS = 8  # the days of the search of a reader of the optional part in a test: those of the weekly search
BROWSER, BROWSER_FILE = "browser", "browser_agent.py"  # the reader type of an agent in a browser, and its reader in the optional part
AFTER_TASK = ("In setup the last command of the task is another one: write the lines of each page into one file before you "
              "open the next page, and at the end give that file one time to `python3 scripts/setup_sources.py read {pack} {address} --lines` on its input. It gives them to the reader.")
FROM_TEST = ("tested", "ads", "samples", "test", "reached")  # the fields that only a test or a search writes
REMOTE_PACK, REMOTE_WORD = "global-remote", "remote"  # the shared pack for remote work, and the word of a place that asks for it
NO_LINKS_PAGE = ("this website has a search by word: name a page of the site that holds a link of the search, as "
                 "\"links_page\" of its entry (add) or with test PACK ADDRESS --links-page URL")
BLOCK_TEXT = "The site refused my request from this computer."
RECOMMENDED = ("Setup recommends this reader for this pack: it can be one more working source of the country. "
               "The text above still holds, and the choice is yours.")
INSTALL = ("This reader needs one more install, for this reader only. Show the user this command and run it "
           "only after a yes:")
BY_DEFAULT = ("This reader is on by default. You can switch it off: python3 scripts/setup_sources.py optional "
              "{pack} {source} {reader} off")
NO_SWITCH = BLOCK_TEXT + " I do not go around a block. You can read the site yourself and give me the ads you like."
GROUPS = ("on", "your choice", "off", "blocked")
# The plain words of the screen. A saved status word is never shown as it is saved.
HEADS = {"your choice": "Off, and you can switch it on", "off": "Off, because the system has no working reader for it",
         "blocked": "Off, because the site refused my request"}
WHAT = {"api": "a job list that the site makes for programs", "pages": "the job pages of the site",
        "browser": "the site, read by an agent in a browser one time each week", "hand": "a site that you read yourself"}
# A quote that permits nothing: it says so itself, or it permits only with a consent. Such a source is unclear, never allowed.
NO_PERMISSION = re.compile(r"\bnames? no automated reading|\b(only|nur|solo|soltanto|unless|se non)\b[^.;]{0,60}"
                           r"\b(consent|permission|approval|zustimmung|genehmigung|erlaubnis|einwilligung|autorizzazione|consenso)\b", re.I)
MEANS = {"allowed": "its terms permit automated reading", "unclear": "its terms are not clear",
         "forbidden": "its terms or its robots.txt forbid automated reading", "blocked": "the site refused my request"}
ON = ("On, and its terms or its robots.txt forbid automated reading", "On, and its terms are not clear", "On, and its terms permit it")
# The short screen: one line for each group. The full text comes with the word quotes.
TERMS = {"forbidden": "The terms or the robots.txt of these sites forbid automated reading.",
         "unclear": "The terms of these sites are not clear about automated reading.",
         "allowed": "The terms of these sites permit automated reading."}
SWITCH_OFF = "The reader of each one is on by default, and you switch it off with its name"
FAILED_LINE = "On, and the test did not pass"
OUTSIDE_LINE = "The outside reader, a service of another company, reads the list pages of these sites and sees the address of each page"
QUESTION = "Do you want to switch a source off? (no / the name of the source). Type 'show the terms' to read what the terms of each source say."
QUOTES = "When the user types 'show the terms', run: python3 scripts/setup_sources.py screen {pack} quotes"


def plain(status):
    """What a shown status means, in plain words. Its first word is the saved state."""
    return MEANS.get(status.split(",")[0], "its terms were not read")
SWITCH_TEXT = {
    "forbidden": "The terms or the robots.txt of this site forbid automated reading. The reader uses no login. A request "
                 "that the site refuses is left out, and the search goes on. What this site does in practice was not checked. For the six large "
                 "sites that were checked, the usual result was a block. If you switch it on, you decide this for your own use.",
    "unclear": "The terms or the robots.txt of this site are not clear: the quoted text says why. The reader uses no login. "
               "A request that the site refuses is left out, and the search goes on. If you switch it on, you decide this for your own use.",
}
OUTSIDE_TEXT = ("The outside reader ({host}) is a service of another company. It sees the address of each page that it reads "
                "for this source. A list page with no choice is read by the outside reader; `outside PACK ADDRESS off` "
                "reads this source with the local reader.")
URL = re.compile(r"https?://[^\s)\"'<>\]]+")
_optional = fetch_ats._optional


class SetupError(Exception):
    """A problem that the caller can fix. The text names a field or a rule."""


class Stop(Exception):
    """A limit is reached: save and stop."""


def _feed(pack, items):
    return job_sources.read(
        items, _optional(f"region.{pack}.countries", []), _optional(f"region.{pack}.country_names", []),
        _optional("profile.targets.titles", []), _optional("profile.targets.title_words", []),
        _optional("profile.targets.skip_words", []), _optional("profile.keys", {}), towns=job_flags.search_towns(pack))


def _words():
    return _optional("profile.targets.title_words", []) or _optional("profile.targets.titles", [])


def _ats(pack, items):
    return fetch_ats.read(
        items, settings.get(f"region.{pack}.countries"), settings.get(f"region.{pack}.country_names"),
        _optional(f"region.{pack}.posted_words", {}), _words(), _optional("profile.targets.skip_words", []))


def _page(pack, items):
    return job_employer.read(items, _words(), _optional("profile.targets.skip_words", []), towns=job_flags.search_towns(pack), pack=pack)


READERS = {"feed": _feed, "ats": _ats, "page": _page}  # the field of a source, and the reader of the system for it


def _file(pack, name):
    """A file of the run in the folder of the logs. The folder is made."""
    settings.path("sources", pack)  # refuses a name that is no pack
    os.makedirs(settings.path("logs"), exist_ok=True)
    return os.path.join(settings.path("logs"), f"setup-sources-{pack}{name}")


def _log(pack):
    """From here on, each address that a reader asks for gets a line in the log of the pack."""
    os.environ[robots.LOG] = _file(pack, ".jsonl")


def _run(pack, needed=True):
    run = dict(_optional(f"sources.{pack}.run", {}))
    if needed and run.get("state") != "open":
        raise SetupError("no run is open: start one with the command start")
    return run


def _note(pack, **values):
    for name, value in values.items():
        settings.set(f"sources.{pack}.run.{name}", str(value))


def _save(pack, items):
    settings.set(f"sources.{pack}.sources", items)


def _find(items, address):
    for source in items:
        if source["address"] == address:
            return source
    raise SetupError("no saved source has this address")


def stop_reason(pack):
    """Why the run must save and stop, or an empty text."""
    run = _run(pack)
    if int(run["checked"]) >= settings.get("computer.loops.source_candidates"):
        return "the limit of candidates is reached"
    if int(run["tokens"]) >= settings.get("profile.limits.agents_week_tokens"):
        return "the token limit of the agents is reached"
    return ""


def _pack_defaults(pack, items):
    """Switch on each source of the shared pack that has the mark "default": the names of the sources that
    were changed. A source that the file of the user does not hold is added. A status that is unclear or
    forbidden gets the switch and the mark "by_default". A source whose status holds a switch (the user
    set it, or a run before wrote it) and a blocked source stay as they are. A saved source of the same
    address with another reader type gets the reader type of the pack, and it loses the test of the old
    reader."""
    written = []
    for one in _shipped(pack):
        if one.get("default") is not True or sources.problems([one]) or one["reader"] not in one["status"]:
            continue
        saved = next((s for s in items if s["address"] == one["address"]), None)
        old = saved["status"].get(one["reader"], {}) if saved else {}
        if saved and ("switched_on" in old or old.get("state") == "blocked"):
            continue
        entry, changed = saved or {name: value for name, value in one.items() if name != "status"}, not saved
        entry.setdefault("status", {})
        if entry["reader"] != one["reader"]:
            entry = {name: value for name, value in entry.items() if name not in FROM_TEST}
            entry.update(reader=one["reader"], **({"note": one["note"]} if "note" in one else {}))
            items[items.index(saved)], changed = entry, True
        for reader, status in one["status"].items():
            before = entry["status"].get(reader)
            if before is None or (before.get("state") in sources.SWITCH and "switched_on" not in before):
                new = {**status, **({"switched_on": True, "by_default": True} if status["state"] in sources.SWITCH else {})}
                changed = changed or new != before
                entry["status"][reader] = new
        if not saved:
            items.append(entry)
        if changed:
            written.append(f"{one.get('name') or sources._host(one['address'])} ({one['reader']})")
    return written


def _pack_new(pack, items):
    """Add each source of the shared pack that the file of the user does not hold: the names of the sources
    that were added. So a source that a newer pack brings reaches a user who made the file before. A source
    of the pack is never removed from the file of the user (the command remove refuses it), so a source that
    is not there is a new one. A source of the five sites is not added here. A saved feed whose links the pack
    marks with "by_hand" gets that mark and the link of the pack."""
    written, held = [], {source["address"]: source for source in items}
    for one in _shipped(pack) + _remote(pack):
        feed, new = held.get(one.get("address"), {}).get("feed"), one.get("feed")
        if feed and new and new.get("by_hand") and (feed.get("link"), feed.get("by_hand")) != (new["link"], True):
            feed.update(link=new["link"], by_hand=True)  # the service changed its links after the user made the file
            written.append(f"{one.get('name') or sources._host(one['address'])} ({one['reader']})")
        if one.get("address") in held or sources.problems([one]) or sources.restricted(one["address"]):
            continue
        items.append(json.loads(json.dumps(one)))
        held[one["address"]] = items[-1]
        written.append(f"{one.get('name') or sources._host(one['address'])} ({one['reader']})")
    return written


def _found_defaults(items):
    """Switch on each saved source that has no switch yet: the names of the sources that were changed. The
    status of the reader type of a source that is unclear or forbidden and holds no switch gets the switch
    and the mark "by_default": a source that the pack of the user brought, or that a run before saved. A
    status with a switch stays as it is, so the "off" of the user is kept. The state stays too. A source of
    the five sites is not changed here: its entry comes from the folder of its reader."""
    written = []
    for one in items:
        status = one["status"].get(one["reader"])
        if (status and status["state"] in sources.SWITCH and "switched_on" not in status and not sources.switched_off(one)
                and not sources.restricted(one["address"])):
            status.update(switched_on=True, by_default=True)
            written.append(f"{one.get('name') or sources._host(one['address'])} ({one['reader']})")
    return written


def write_default_readers(pack):
    """Write the entry of each reader that is on by default into the sources file of the pack, when
    the file does not hold it: the names of the readers that were written. An entry that the file
    holds stays as it is, so a reader that the user switched off stays off. The same holds for the
    sources of the shared pack with the mark "default" (_pack_defaults)."""
    items = sources.load(pack)
    written = []
    for one in optional(pack).get("switches", ()):
        if one["default"] and not any(s["address"] == one["address"] and s["reader"] == one["reader"] for s in items):
            for status in one["entry"]["status"].values():
                status.update(switched_on=True, by_default=True)
            items.append(one["entry"])
            written.append(f"{one['name']} ({one['reader']})")
    written += _pack_defaults(pack, items)
    for name in _pack_new(pack, items) + _found_defaults(items):
        if name not in written:
            written.append(name)
    if written:
        _save(pack, items)
    return written


def _door(pack, items, check=None):
    """The page reader of the run: a host that blocked gets no new request, also not from
    the next command of the same run."""
    check = check or job_fetch.make_check(items)

    def guard(call):
        def guarded(url, *more):
            stopped = _run(pack).get("stopped", "").split()
            if sources._host(url) in stopped:
                raise job_fetch.Blocked("this host is stopped for the run")
            try:
                return call(url, *more)
            except job_fetch.Blocked:
                _note(pack, stopped=" ".join([*stopped, sources._host(url) or "-"]))
                raise
        return guarded

    door = guard(check)
    door.read = guard(check.read)
    return door


def _own_country(pack):
    """The country of a run with no named country: the country of the person when the pack covers it,
    else the first country of the pack."""
    listed = settings.get(f"region.{pack}.countries")
    own = str(_optional("profile.person.country", "")).upper()
    return own if own in [str(code).upper() for code in listed] else listed[0]


SHOW_FIRST = "setup-state.show_sites"  # the wish of the user from the approval of the region step, for the session of this step


def start(pack=None, country=None, today=None):
    """Begin a run or go on with the open one. It gives what was kept and what is left."""
    pack = pack or settings.get("profile.regions")[0]
    if not _optional(f"region.{pack}.countries", []):
        settings.set(f"region.{pack}.countries", [country or settings.get("profile.person.country")])
    try:
        settings.get(f"sources.{pack}.sources")
    except settings.SettingsError as error:
        if not str(error).startswith("missing:"):
            raise
        _save(pack, [])
    items = sources.load(pack)
    new = _run(pack, needed=False).get("state") != "open"
    if new:  # the state comes last: a stop in the middle of these lines begins the run again
        if os.path.exists(_file(pack, ".jsonl")):  # the log of the run before is kept under the day of that run
            day, n = _run(pack, needed=False).get("started") or "earlier", 1
            while os.path.exists(_file(pack, f".{day}-{n}.jsonl")):
                n += 1
            os.replace(_file(pack, ".jsonl"), _file(pack, f".{day}-{n}.jsonl"))
        if os.path.exists(_file(pack, "-ads.json")):  # the kept ads are those of one run
            os.remove(_file(pack, "-ads.json"))
        for page in glob.glob(glob.escape(_file(pack, "-page-")) + "*"):  # the kept pages too
            os.remove(page)
        _note(pack, started=(today or dt.date.today()).isoformat(),
              country=(country or _own_country(pack)).upper(),
              checked=0, tokens=0, stopped="-", readers="-", state="open")
        settings.clear(f"sources.{pack}.run.ended")
        import setup_state  # here: it reads each step, and this step only its own files
        settings.set(setup_state.CHECK_ENDED, setup_state.RUNS)
    written = write_default_readers(pack) if new else []
    items = sources.load(pack)
    run = _run(pack)
    limit = settings.get("computer.loops.source_candidates")
    return {
        "pack": pack, "country": run["country"], "run": "new" if new else "continued",
        "checked": int(run["checked"]), "left": max(0, limit - int(run["checked"])),
        "tokens": int(run["tokens"]), "token_limit": settings.get("profile.limits.agents_week_tokens"),
        "stop": stop_reason(pack), "on by default": written,
        "show the job sites first": _optional(SHOW_FIRST, "") == "yes",
        "kept": [{"address": s["address"], "reader": s["reader"],
                  "status": sources.shown(s["status"][s["reader"]]) if s["reader"] in s["status"] else "no status",
                  # only a test of this run: a test that came with the pack, or of a run before, is not a result of now
                  "test": s.get("test", {}).get("state", "") if s.get("tested", "") >= run["started"] else ""} for s in items],
    }


def add(pack, entry):
    """Save one checked source. It gives the number of checked candidates."""
    run = _run(pack)
    if stop_reason(pack):
        raise Stop(stop_reason(pack))
    if not isinstance(entry, dict):
        raise SetupError("not saved, the entry is not one source")
    entry = {name: value for name, value in entry.items() if name not in FROM_TEST}
    found = sources.problems([entry])
    if found:
        raise SetupError("not saved: " + "; ".join(line.replace("sources[0].", "") for line in found))
    if sources.restricted(entry["address"]):
        raise SetupError("not saved: this is one of the five sources. Its entry comes from the folder of its reader (the command optional)")
    if any("switched_on" in status for status in entry["status"].values()):
        raise SetupError("not saved: the entry holds a switch. Setup writes the switch itself, and the user changes it (the command switch)")
    if any(status["state"] == "allowed" and NO_PERMISSION.search(status["quote"]) for status in entry["status"].values()):
        raise SetupError("not saved: the quote names no permission, or it needs a consent. The state is unclear, and the source is "
                         "on by default all the same. When another sentence permits the reading, quote that one")
    items = sources.load(pack)
    old = next((s for s in items if s["address"] == entry["address"] and s["reader"] == entry["reader"]), None)
    off = any(sources.switched_off(one) for one in ([old] if old else items) if one is old or _same_site(one, entry))
    for reader, status in entry["status"].items():
        before = old["status"].get(reader, {}) if old else {}
        if off and status["state"] != "blocked":  # new terms do not switch a site on again that the user switched off
            if reader == entry["reader"] or before.get("switched_on") is False:
                status["switched_on"] = False
        elif isinstance(before.get("switched_on"), bool) and before.get("state") == status["state"]:
            status.update({name: before[name] for name in ("switched_on", "by_default") if name in before})  # the switch stays
        elif status["state"] in sources.SWITCH and reader == entry["reader"]:
            status.update(switched_on=True, by_default=True)  # each source that setup finds is on, and the status stays
    if old:
        new = {**{name: old[name] for name in (*FROM_TEST, "links_page") if name in old}, **entry}
        way = lambda one: [{key: value for key, value in one[name].items() if key != "max_ads"} if name == "page" and name in one  # noqa: E731
                           else one.get(name) for name in (*READERS, "links_page", "place_address")]
        if way(new) != way(old):  # read in another way: the old test says nothing. Another number of ads is the same way
            new = {name: value for name, value in new.items() if name not in FROM_TEST}
        items[items.index(old)] = new
    else:
        items.append(entry)
    _save(pack, items)
    _note(pack, checked=int(run["checked"]) + 1)
    return int(run["checked"]) + 1


def fetch(pack, url, plain=False, check=None):
    """(status, text) of one page through the page reader of the run."""
    _run(pack)
    _log(pack)
    return _look(pack, _door(pack, sources.load(pack), check), url, plain)


def _look(pack, door, url, plain=False):
    """(status, text) of one page. The page is kept for the run: a second look at it, also by another helper,
    makes no request. A refusal, a failure and an answer of a site with a fault (status 500 and more) are not
    kept. The plain text and the text of the page reader are two pages."""
    path = _file(pack, f"-page-{hashlib.sha256(f'{plain} {url}'.encode()).hexdigest()[:24]}.json")
    try:
        with open(path, encoding="utf-8") as f:
            return tuple(json.load(f))
    except (OSError, ValueError):
        pass
    status, text = door(url) if plain else (200, door.read(url))
    if status < 500:
        with open(f"{path}.{os.getpid()}", "w", encoding="utf-8") as f:
            json.dump([status, text], f)
        os.replace(f.name, path)  # two helpers can save the same page at one time
    return status, text


def may(pack, reader, url, get=None):
    """True when an agent in a browser may open the address: the list of hosts, then robots.txt."""
    _log(pack)
    items = sources.load(pack)
    if sources._host(url) in _run(pack).get("stopped", "").split() or not sources.may_open(items, url, reader):
        return False
    return robots.permitted(url, sources.covered(items, url, reader), get)


def _blocked(source, today):
    """A block is a "no": the status of the reader type of the source becomes blocked."""
    source["status"][source["reader"]] = {"state": "blocked", "quote": BLOCK_TEXT, "link": source["address"],
                                          "read": today.isoformat()}


def _part(items, source):
    """The file of the reader of the optional part for a source that is on for it, or None: the
    same rule as the search (job_sources.search_sources)."""
    if any(source.get(name) for name in READERS) or source["reader"] != job_sources.READER:
        return None
    return job_sources.part_reader(items, source["address"]) if sources.on(source["status"].get(job_sources.READER)) else None


def _browser(items, source):
    """(the file of the browser reader of the optional part, the name of the source there) for a
    source of the five that is on for an agent in a browser, or None."""
    names = [name for name in (sources._host(source["address"]) or "").split(".") if name in sources.RESTRICTED]
    path = os.path.join(settings.path("restricted-sources"), BROWSER_FILE)
    on = source["reader"] == BROWSER and sources.on(source["status"].get(BROWSER))
    return (path, names[0]) if on and names and os.path.isfile(path) else None


def _agent(path, *args, lines=None):
    """One call of the browser reader of the optional part: (exit code, what it printed, its error text)."""
    try:
        done = subprocess.run([sys.executable, "-B", path, *args], capture_output=True, encoding="utf-8", errors="replace",
                              timeout=job_sources.PART_TIMEOUT, **({"stdin": subprocess.DEVNULL} if lines is None else {"input": lines}))
    except subprocess.TimeoutExpired:
        raise SetupError("the browser reader gave no answer in its time") from None
    return done.returncode, done.stdout, done.stderr


def browser_task(pack, address, agent=None):
    """The task of the agent for a browser reader of the optional part that is on. It takes the
    one search of the week of that reader."""
    _run(pack)
    items = sources.load(pack)
    browser = _browser(items, _find(items, address))
    if not browser:
        raise SetupError("no browser reader of the five sources is on for this source")
    if sources._host(address) in _run(pack).get("stopped", "").split():
        raise SetupError("this host is stopped for the run")
    _log(pack)
    code, text, error = (agent or _agent)(browser[0], "task", browser[1], pack, str(PART_DAYS))
    if code or not text.strip():
        raise SetupError("no task: " + (error.strip().rpartition(": ")[2] or "the reader gave none"))
    return text.strip() + "\n" + AFTER_TASK.format(pack=pack, address=address)


def read_source(pack, address, readers=None, today=None, search=None, lines=None, agent=None):
    """Read one saved source with its reader: (the status line, its first ads). The ads are
    kept for the test. A source of a reader of the optional part is read with the small
    search of that reader, over PART_DAYS days, one time in one run. lines: the lines of the agent in a browser,
    for a browser reader of the optional part."""
    _run(pack)
    items = sources.load(pack)
    source = _find(items, address)
    field = next((name for name in READERS if source.get(name)), None)
    part = None if field else _part(items, source)
    browser = None if field or part else _browser(items, source)
    if not field and not part and not browser:
        raise SetupError("this source has no entry for a reader of the system: the command test gives its state")
    if (lines is None) == bool(browser):
        raise SetupError("an agent in a browser reads this source: get its task with the command task, and give the "
                         "lines of the agent to read --lines" if browser else "this source has a reader: read it with no --lines")
    if sources._host(address) in _run(pack).get("stopped", "").split():
        raise SetupError("this host is stopped for the run")
    if part:  # one read for one run, also when the read before gave no answer: the site gets no second one
        read = _run(pack).get("readers", "").split()
        if address in read:
            raise SetupError("this reader had its one read of this run. Go to the next source")
        _note(pack, readers=" ".join([*read, address]))
    _log(pack)
    if browser:
        name = source.get("name") or address
        code, text, _ = (agent or _agent)(browser[0], "leads", browser[1], pack, lines=lines)
        try:
            state, *leads = [json.loads(line) for line in text.splitlines() if line.strip()] if code == 0 else [None]
            lines = [{"source": name, "status": str(state["status"]), "jobs": len(leads), "error": str(state.get("error", ""))},
                     *(lead for lead in leads if isinstance(lead, dict))]
        except (ValueError, TypeError, KeyError):
            lines = [{"source": name, "status": "failed", "jobs": 0, "error": "the browser reader gave no status"}]
    elif part:
        name = source.get("name") or address
        try:
            leads = (search or job_sources.part_search)(part, pack, PART_DAYS, test=True)
            lines = [{"source": name, "status": "ok", "jobs": len(leads), "error": ""}, *leads]
        except RuntimeError as error:  # the text is "<status>: <reason>" (job_sources.part_search)
            state, _, reason = str(error).partition(": ")
            lines = [{"source": name, "status": state if state in job_sources.FAILED else "failed", "jobs": 0, "error": reason}]
        job_sources.keep(pack, address, today or dt.date.today(), lines[0]["status"], lines[0]["error"], lines[1:])
    else:
        alone = [s if s is source else {name: value for name, value in s.items() if name not in READERS} for s in items]
        lines = list((readers or READERS)[field](pack, alone))
    status, ads = lines[0], lines[1:TESTED + 1]
    reason = text_script.off(" ".join(f"{ad.get('title') or ''} {ad.get('jd') or ''}" for ad in ads if isinstance(ad, dict)))
    if reason:  # no source test for a language in a script that the user switched off
        raise SetupError(f"no test for this source: {reason}")
    if status["status"] == "blocked":
        _note(pack, stopped=" ".join([*_run(pack).get("stopped", "").split(), sources._host(address)]))
        _blocked(source, today or dt.date.today())
        _save(pack, items)
    with open(_file(pack, "-ads.json"), "w", encoding="utf-8") as f:
        json.dump({"address": address, "status": status["status"], "error": status.get("error", ""),
                   "all": status.get("all"), "ads": ads}, f,
                  ensure_ascii=False)
    return status, ads


def test_source(pack, address, region=None, job=None, links_page=None, form=False, check=None, today=None):
    """The test "a source works" for one saved source. It saves the test in the entry and
    the state of the region: (the result, the state). region, job: the numbers of the ads in the
    region and for a title of the user. With None the filter of the search judges the ads."""
    today = today or dt.date.today()
    run = _run(pack)
    items = sources.load(pack)
    source = _find(items, address)
    _log(pack)
    part = _part(items, source) or _browser(items, source)
    if check is None:  # the page of a job of a reader of the optional part goes to that reader
        base = job_fetch.make_check(items)
        check = job_sources.page_check(items, base)
        check.read = base.read
    door, by_hand, opened = _door(pack, items, check), False, {}
    if form or not (part or any(source.get(name) for name in READERS)):
        if source["reader"] not in ("api", "pages"):
            raise SetupError("this reader type has no test in this version")
        result = source_works.works(source, [], today, door, form=True)
    else:
        try:
            with open(_file(pack, "-ads.json"), encoding="utf-8") as f:
                kept = json.load(f)
        except (OSError, ValueError):
            kept = {}
        if kept.get("address") != address:
            raise SetupError("read this source first, with the command read")
        by_town = bool(source.get("place_address") and job_flags.search_towns(pack))  # the site was asked for a town of the user
        for number, ad in enumerate(kept["ads"], 1):
            ad.update(in_region=_in_region(ad, by_town) if region is None else number in region,
                      for_job=_for_title(ad) if job is None else number in job)
            if ad.get("page"):
                opened[ad["url"]] = ad.pop("page")

        def seen(url):
            """The page of an ad. A page that the read of this source opened gets no second request."""
            page = opened.get(url)
            if not page:
                return door(url)
            if "error" in page:
                raise OSError(page["error"])
            return page["status"], page["text"]

        by_hand = region is not None or job is not None
        search, links_page = _by_word(pack, source), links_page or source.get("links_page")
        if search and not links_page:
            raise SetupError(NO_LINKS_PAGE)
        os.remove(_file(pack, "-ads.json"))  # one read for one test: the next test reads the source again
        refused = None
        try:
            links = URL.findall(_look(pack, door, links_page)[1]) if search else None
            if search:
                source["links_page"] = links_page
            result = source_works.works(
                source, kept["ads"], today, seen, _optional(f"region.{pack}.closed_words", []), address, links,
                kept["status"] == "list only", feed=True if part else None, given_all=kept.get("all"))
            if kept["status"] == "off":  # the reader made no request: the cause says nothing about the site
                result["why"] = f"it was not asked: {kept.get('error') or 'its reader is off'}"
            if kept["status"] in job_sources.FAILED and not kept["ads"]:
                result["why"] = f"it was not read ({kept['status']}): {kept.get('error') or 'no cause was given'}"
        except job_fetch.Blocked as error:
            refused = error
        if sources._host(address) in _run(pack).get("stopped", "").split():  # the site refused a request of this test
            _blocked(source, today)
            _save(pack, items)
        if refused:
            raise refused
    if source.get("test", {}).get("for", _wanted()) != _wanted():  # the scores were for other titles: the test counts again
        source.pop("reached", None)
    source_works.record(source, result, today, run["country"])
    source["test"]["for"] = _wanted()
    if by_hand:  # a person judged the ads: the command for all sources keeps this test (test_all)
        source["test"]["by_hand"] = True
    _save(pack, items)
    return result, source_works.save_state(pack, today, run["country"])


def _by_word(pack, source):
    """True for a website with a search by word that the user added: its search address must be a link of the site."""
    return "{q}" in source["address"] and source["reader"] == "pages" and source["address"] not in [
        one.get("address") for one in _shipped(pack)]


def _wanted():
    """A short sign of what the filter looks for: the titles, the places and the levels of the user. A test with another
    sign is a test for other jobs."""
    names = ("targets.titles", "targets.title_words", "targets.skip_words", "targets.levels", "targets.excluded_levels", "places")
    return hashlib.sha256(json.dumps([_optional(f"profile.{name}", []) for name in names]).encode()).hexdigest()[:16]


def _in_region(ad, by_town=False):
    """True when the place of the ad is a place of the user, as far as the place field says it: not abroad, in no
    country that the user did not name, and in no other town when the user named towns only (job_flags). An ad
    with no place is in the region only when its text names a place of the user, a country of a pack or remote work.
    by_town: the ad comes from a search for a town of the user. The site gives the towns around it too, and a town
    includes them, as for the scorer (job_scorer.RULES): each other town and no place are then in the region."""
    place = ad.get("location")
    if not (isinstance(place, str) and place.strip()):  # the list names no place: only the text of the ad can say it
        if by_town:
            return True
        text = f" {job_flags._fold(ad.get('jd') if isinstance(ad.get('jd'), str) else '')} "
        named = {job_flags._fold(entry) for entry in _optional("profile.places", []) if isinstance(entry, str)}
        return any(f" {word} " in text for word in named | job_flags._home() | job_flags.job_state.folded("work_words") if word)
    return not (job_flags.foreign(place) or job_flags.outside(place) or not by_town and job_flags.not_a_place_of_the_user(place))


def _for_title(ad):
    """True when the title filter of the search keeps the ad, and the title names no level that the user excluded, or it is a title that the user wants.
    A level word counts here also as a part of a longer word of the title: the highest level decides."""
    words = _optional("profile.targets.title_words", []) or _optional("profile.targets.titles", [])
    if not fetch_ats.on_track(ad.get("title"), words, _optional("profile.targets.skip_words", [])):
        return False
    title = job_levels.fold(ad.get("title") or "")
    found = [entry["level"] for entry in job_levels._list() for word in entry["words"]
             if job_levels.fold(word) in title or job_levels.named(word, title)]
    return (not found or max(found) not in job_levels.excluded_levels()
            or any(job_levels.named(wanted, title) for wanted in _optional("profile.targets.titles", [])))


def test_all(pack, today=None, read=None, test=None):
    """Read and test each source of the pack that is on and that a reader of the system reads, one after
    the other: (name, state, cause) of each. A source that an agent in a browser reads is not in it."""
    _run(pack)
    items, left = sources.load(pack), job_sources.replaced(pack)
    for source in items:
        if not sources.on(source["status"].get(source["reader"])) or not (
                any(source.get(name) for name in READERS) or _part(items, source)):
            continue
        name = source.get("name") or sources._host(source["address"])
        if _wanted() == source.get("no_fit"):
            yield name, "not tested", "the user looks for other work than this employer has"
            continue
        if source["address"] in left:
            yield name, "not tested", job_sources.REPLACED
            continue
        saved = source.get("test", {})
        in_this_run = source.get("tested", "") >= _run(pack).get("started", "")
        if in_this_run and saved.get("by_hand"):
            yield name, saved["state"], (saved.get("why") or "it gave an open ad that fits") + " (judged by hand in this run: kept)"
            continue
        if saved and source.get("tested") == (today or dt.date.today()).isoformat() and saved.get("for") == _wanted():
            yield name, saved["state"], f"{saved['why']} (tested today: kept)" if saved.get("why") else "tested today: kept"
            continue
        if any(source.get(name) for name in READERS) and _by_word(pack, source) and not source.get("links_page"):
            yield name, "no test", NO_LINKS_PAGE  # before the read: the site gets no request for a test that cannot be made
            continue
        try:
            status, _ = (read or read_source)(pack, source["address"], today=today)
            if status["status"] == "blocked":
                yield name, "fails", "the site refused the request"
                continue
            result, _ = (test or test_source)(pack, source["address"], today=today)
            yield name, result["state"], result["why"]
        except SetupError as error:
            yield name, "no test", str(error)
        except OSError as error:  # the text of the error can hold a path: the cause holds none
            yield name, "no test", job_fetch.cause(error)


def tokens(pack, number=None):
    """Add the tokens of one part of the work. It gives the sum of the run. A run that ended takes them too:
    the count of the last part is often known only after `end`."""
    run = _run(pack, needed=False)
    if "tokens" not in run:
        raise SetupError("no run was started: start one with the command start")
    import setup_state
    total = int(run["tokens"]) + (settings._number(number, 0, 10 ** 12) if number is not None else setup_state.measure("sources") or 0)
    _note(pack, tokens=total)
    return total


def end(pack, today=None):
    """Save the state of the region and end the run."""
    run = _run(pack)
    state = source_works.save_state(pack, today or dt.date.today(), run["country"])
    items = sources.load(pack)
    by_hand = []
    for source in items:
        status = source["status"].get(source["reader"])
        if sources.no_reader(source):
            by_hand.append([source["address"], "needs a reader"])
        elif not sources.on(status):
            by_hand.append([source["address"], sources.shown(status) if status else "no status"])
    _note(pack, state="ended", ended=(today or dt.date.today()).isoformat())
    numbers = source_works.count(items)
    low = {"platforms that passed, and gave only ads below the limit of a job card (they do not count)": numbers["low"]} if numbers["low"] else {}
    return {"state": state, "count": source_works.count_line(items), "not passed": source_works.tested(items)[1],
            "for the state, sources on one platform count as one": {
                "platforms with a source that passed": numbers["working"], "of them local": numbers["local"],
                "of them with an open ad for a title of the user": numbers["own_titles"], **low},
            "candidates": int(run["checked"]),
            "tokens": int(run["tokens"]), "sites to read yourself": by_hand}


def group(source):
    """The group of a source on the screen: one of GROUPS."""
    status = source["status"].get(source["reader"])
    if status and status["state"] == "blocked":
        return "blocked"
    if not status or sources.no_reader(source):
        return "off"
    return "on" if sources.on(status) else "your choice"


def screen(pack):
    """{group: its lines}. A line: name, address, reader, status as it is shown, quote, link, read."""
    items = sources.load(pack)
    found = {name: [] for name in GROUPS}
    for source in items:
        status = source["status"].get(source["reader"]) or {}
        shown = sources.shown(status) if status else "the terms were not read"
        if sources.no_reader(source):
            shown += ", the system has no working reader for it"
        found[group(source)].append({
            "name": source.get("name") or sources._host(source["address"]), "address": source["address"],
            "reader": source["reader"], "status": shown,
            "passed": source.get("test", {}).get("state") == "works",
            "failed": (source.get("test", {}).get("why") or source_works.NO_CAUSE) if source.get("test", {}).get("state") == "fails" else "",
            "outside": isinstance(source.get("page"), dict) and source["page"].get("kind") == "list"
            and source["page"].get("reader", job_fetch.LIST_READER) in job_fetch.OUTSIDE,
            **{name: status.get(name, "") for name in ("quote", "link", "read")}})
    saved = {(source["address"], source["reader"]) for source in items}
    for one in optional(pack).get("switches", ()):
        if (one["address"], one["reader"]) not in saved:
            status = one["entry"]["status"][one["reader"]]
            found["your choice"].append({"name": one["name"] + (" (browser reader)" if one["reader"] == "browser" else ""), "address": one["address"], "reader": one["reader"],
                                         "status": one["status"], "passed": False, "failed": "", "outside": False, **{name: status[name] for name in ("quote", "link", "read")}})
    return found


def _what(one):
    """What the reader of a line reads, in plain words. The script for one of the five sites reads the search of the
    site: no list that the site makes for programs."""
    if one["reader"] == job_sources.READER and sources.restricted(one["address"]):
        return "the job search of the site, read by a script"
    return WHAT.get(one["reader"], one["reader"])


def screen_lines(pack, quotes=False):
    """The lines of the screen of the sources, for the user. One count. The sources that are on come in three groups,
    by what their terms say, and the group against the terms is first. One group is one line with the names of its
    sites: two saved lists of one site count as one, and a part of a site with no reader is left out when the site is
    on. A group with no source is not printed. quotes: the full text. One site is one line there, with its address,
    the sentence of its terms and the cause of a failed test, and the fixed texts of the optional part are there."""
    found, part = screen(pack), optional(pack) if quotes else {}
    fixed = {(one["address"], one["reader"]): one["text"] for one in part.get("switches", ())}
    said = set()  # two readers of one site have one fixed text: it is shown one time
    heads = [(state, head if quotes else f"{TERMS[state]} {SWITCH_OFF}") for state, head in zip(TERMS, ON)]
    groups = [(head, [one for one in found["on"] if one["status"].split(",")[0] == state]) for state, head in heads]
    groups[2][1].extend(one for one in found["on"] if one["status"].split(",")[0] not in dict(heads))
    read = {one["name"].casefold() for one in found["on"]}
    rest = {name: [one for one in found[name] if name != "off" or one["name"].casefold() not in read] for name in GROUPS[1:]}
    lines = [source_works.count_line(sources.load(pack))]
    names = lambda head, group: f"{head} ({len(group)}): {', '.join(group)}"  # noqa: E731
    marks = {FAILED_LINE: [], OUTSIDE_LINE: []}
    for head, group in [*groups, *((HEADS[name], rest[name]) for name in GROUPS[1:])]:
        sites, on = {}, any(group is own for _, own in groups)
        for one in group:
            sites.setdefault(one["name"].casefold(), []).append(one)
        if sites:
            lines.append(f"{head}: {len(sites)}" if quotes else names(head, [same[0]["name"] for same in sites.values()]))
        for same in sites.values():
            name, outside = same[0]["name"], any(one["outside"] for one in same)
            # a source that is on and gave its test no ad that fits says so: it stays on, and the search still asks it
            failed = next((one["failed"] for one in same if one["failed"]), "") if on and not any(one["passed"] for one in same) else ""
            if not quotes:
                marks[FAILED_LINE] += [name] if failed else []
                marks[OUTSIDE_LINE] += [name] if on and outside else []
                continue
            what = " and ".join(dict.fromkeys(_what(one) for one in same))
            lines.append(f"  {name}: {what}; {plain(same[0]['status'])}." + (" It is read through the outside reader." if outside else "")
                         + (f" It stays on, and its test did not pass: {failed}." if failed else ""))
            for one in same:
                lines.append(f"    {one['address']}")
                if one["quote"]:
                    lines.append(f"    \"{one['quote']}\"\n    {one['link']}, read on {one['read']}")
                text = fixed.get((one["address"], one["reader"]))
                if text and text not in said:
                    said.add(text)
                    lines.append(f"    {text}")
    lines += [names(head, marked) for head, marked in marks.items() if marked]
    if rest["blocked"]:
        lines.append(f"A source that refused my request has no switch. {NO_SWITCH}")
    lines += [f"{one['name']}: {one['text']}" for one in part.get("texts", ())]
    if not quotes:
        lines += [line for line in (_last_test(pack),) if line]
        lines += [f'Ask the user one question: "{QUESTION}"', QUOTES.format(pack=pack)]
    return lines


def switch_text(pack, address):
    """The lines that the user reads before the switch of one source."""
    if sources.restricted(address):  # first: a reader of the optional part has no saved entry before its first switch
        raise SetupError("this is one of the five sources: its text and its switch are in the command optional")
    source = _find(sources.load(pack), address)
    status = source["status"].get(source["reader"])
    if status and status["state"] == "blocked":
        raise SetupError(NO_SWITCH + " This source has no switch.")
    if status and status["state"] == "allowed" and not sources.no_reader(source):
        return ["This source is allowed. You can switch it off, and on again."]
    if not status or status["state"] not in sources.SWITCH or group(source) == "off":
        raise SetupError("this source has no switch")
    return [f'"{status["quote"]}"', f'{status["link"]}, read on {status["read"]}', SWITCH_TEXT[status["state"]]]


def _same_site(one, two):
    """True for two saved lists of one site: one host, and no two names. Two employers on one host have two names."""
    names = {source["name"].casefold() for source in (one, two) if source.get("name")}
    return sources._host(one["address"]) == sources._host(two["address"]) and len(names) < 2


def switch(pack, address, value):
    """The switch of the user for one site: each saved list of it, with each reader type. The status stays."""
    switch_text(pack, address)
    items = sources.load(pack)
    source = _find(items, address)
    for one in items:
        status = one["status"].get(one["reader"])
        if one is source or _same_site(one, source) and status and status["state"] != "blocked":
            sources.switch(one, one["reader"], value)
    _save(pack, items)
    return sources.shown(source["status"][source["reader"]])


def number_of_ads(pack, address, number):
    """Save the most ads that one read of a site opens: the sentence that says what changed. The test of the site stays."""
    if not re.fullmatch(r"[0-9]+", number) or int(number) < 1:
        raise SetupError("nothing changed: the number of ads is a whole number above 0")
    items = sources.load(pack)
    source, number = _find(items, address), int(number)
    page = source.get("page")
    if not page:
        raise SetupError("nothing changed: only a site that is read by its pages has a number of ads")
    before, text = page.get("max_ads", job_employer.MAX_ADS), ""
    page["max_ads"] = number
    if "{n}" in address + source.get("place_address", "") and number > before:  # a list with too few pages gives no more ads
        pages = page.get("max_pages", job_employer.MAX_PAGES)
        page["max_pages"] = -(-pages * number // before)
        text = f" It reads up to {page['max_pages']} pages of the list, and it was {pages}."
    _save(pack, items)
    return f"One read of {source.get('name') or sources._host(address)} opens up to {number} ads now, and it was {before}.{text} Its test stays."


def _shipped(pack):
    """The sources of the shared pack of this name: the file of the repo, not of the user."""
    try:
        with open(os.path.join(settings.ROOT, "regions", pack, "sources.json"), encoding="utf-8") as f:
            items = json.load(f).get("sources")
    except (OSError, ValueError, AttributeError):
        return []
    return [source for source in items if isinstance(source, dict)] if isinstance(items, list) else []


def _last_test(pack):
    """The line about the last test of the shared pack, or an empty text: the sites that worked in it, and which of
    them are not on for this user. The names are in the file of the pack."""
    try:
        with open(os.path.join(settings.ROOT, "regions", pack, "sources.json"), encoding="utf-8") as f:
            state = json.load(f)["last_test"]
        worked, date, titles = state["worked"], state["date"], state["titles"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    site = lambda source: (source.get("name") or "").split(" (")[0].casefold()  # noqa: E731
    on = {site(source) for source in sources.load(pack)
          if sources.on(source["status"].get(source["reader"])) and not sources.no_reader(source)}
    gone = [name for name in worked if name.casefold() not in on]
    line = f"In the last test of this pack ({date}, with the titles of {titles}) these sites worked: {', '.join(worked)}."
    if len(gone) == len(worked):
        return line + " None of them is on: a search can find few ads or none."
    return line + (f" Not on now: {', '.join(gone)}." if gone else "")


def _employers(pack):
    """The employers of the shared pack in the file of the user, each with what it does (the field of the pack file)."""
    shipped = {one.get("address"): one for one in _shipped(pack)}
    for source in sources.load(pack):
        one = shipped.get(source["address"], {})
        if one.get("ats") or (one.get("page") or {}).get("company"):
            yield source, one.get("field") or source.get("field") or "not known"


def fit(pack, address=None, good=True):
    """The employers of the shared pack: (name, address, what it does, True when it fits the direction of the user).
    good: save for one employer if it fits. One that does not fit gets no test of `test PACK`, as long as the
    titles, the places and the levels stay the same. It stays on, and a search still reads it."""
    if address is not None:
        if address not in [source["address"] for source, _ in _employers(pack)]:
            raise SetupError("this source is no employer of the shared pack")
        items = sources.load(pack)
        source = _find(items, address)
        source.pop("no_fit", None)
        if not good:
            source["no_fit"] = _wanted()
        _save(pack, items)
    return [(source.get("name") or source["address"], source["address"], field, source.get("no_fit") != _wanted())
            for source, field in _employers(pack)]


def _remote(pack):
    """The sources of the shared pack for remote work, for a user who named remote work as a place
    (profile.places) and whose pack is another one. For each other user: none."""
    wanted = any(REMOTE_WORD in str(place).lower() for place in _optional("profile.places", []))
    return _shipped(REMOTE_PACK) if wanted and pack != REMOTE_PACK else []


def _shared(pack):
    """The addresses of the sources of the shared pack of this name, and of the pack for remote work
    when the user gets its sources."""
    return {source.get("address") for source in _shipped(pack) + _remote(pack)}


def remove(pack, address):
    """Remove one source that the user added. It gives the number of removed entries."""
    items = sources.load(pack)
    _find(items, address)
    if sources.restricted(address):
        raise SetupError("not removed: this is a reader of one of the five sites. Switch it off with the command optional")
    if address in _shared(pack):
        raise SetupError("not removed: this is a source of the shared pack. Switch it off with the command switch")
    kept = [source for source in items if source["address"] != address]
    _save(pack, kept)
    run = _run(pack, needed=False)
    if run.get("state") == "open":  # a source that is gone uses no place of the candidates of the run
        _note(pack, checked=max(0, int(run["checked"]) - (len(items) - len(kept))))
    return len(items) - len(kept)


def outside(pack, address, value):
    """The option of the user: read one list page through the outside reader (the reader of a list page
    whose entry names none), or through the local one."""
    items = sources.load(pack)
    page = _find(items, address).get("page")
    if not isinstance(page, dict) or page.get("kind") != "list":
        raise SetupError("only a source that is read as a list page has this option")
    name = next(iter(job_fetch.OUTSIDE))
    page["reader"] = name if value else job_fetch.DEFAULT  # the name is always written: the choice of the user is in the file
    _save(pack, items)
    return OUTSIDE_TEXT.format(host=job_fetch.OUTSIDE[name])


def log(pack, earlier=False):
    """The lines of the log, and the number of lines that name a host of the five sources that is off for each
    reader type of the pack: a request that must not be made. A host that a reader of the optional part is on
    for (on by default, or switched on by the user) is read by that reader, and its lines count as good. So do the lines
    of a host whose source is blocked now: the reader was on until the site refused it. earlier: the lines of
    the kept logs of the runs before come first."""
    names = [_file(pack, ".jsonl")]
    if earlier:
        start = os.path.basename(_file(pack, "."))
        names = sorted(os.path.join(settings.path("logs"), name) for name in os.listdir(settings.path("logs"))
                       if name.startswith(start) and name.endswith(".jsonl") and name != start + "jsonl") + names
    lines = []
    for name in names:
        try:
            with open(name, encoding="utf-8") as f:
                lines += [json.loads(line) for line in f if line.strip()]
        except FileNotFoundError:
            pass
    items = sources.load(pack)
    hosts = sources._hosts(items)

    def refused(url):  # the site refused a request of a reader that was on: the line before the block is no fault
        return any(isinstance(status, dict) and status.get("state") == "blocked"
                   for found in hosts.get(sources._host(url), {}).values() for status in found)
    return lines, sum(sources.restricted(line["address"]) and sources.off(items, line["address"]) and not refused(line["address"])
                      for line in lines)


def _part_file(*names):
    """The data of one JSON file of the optional part."""
    try:
        with open(os.path.join(settings.path("restricted-sources"), *names), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict) or data.get("format") != settings.FORMAT:
        raise SetupError("the optional part has a file that cannot be read: " + names[-1])
    return data


def optional(pack):
    """The optional part for a pack: {} when the folder is not there. "switches": one for
    each reader of the folder for this pack, with the fixed text of its source. "texts": the
    fixed texts with no switch."""
    folder = settings.path("restricted-sources")
    if not os.path.isfile(os.path.join(folder, "texts.json")):
        return {}
    texts = _part_file("texts.json")
    items = sources.load(pack)
    switches = []
    for name in sorted(os.listdir(os.path.join(folder, "entries")) if os.path.isdir(os.path.join(folder, "entries")) else ()):
        if not name.endswith(".json"):
            continue
        data = _part_file("entries", name)
        entry, key = data.get("entry"), data.get("source")
        mark = data.get("recommended", False) is True  # a mark of the entry file: see RECOMMENDED
        first, install = data.get("first", ""), data.get("install", "")
        if (not isinstance(first, str) or not isinstance(install, str) or os.path.basename(install) != install
                or install and not os.path.isfile(os.path.join(folder, install))):
            raise SetupError("the optional part has an entry with a problem: " + name)
        if pack not in data.get("packs", [pack]):
            continue
        entry = {"country": _optional(f"region.{pack}.countries", ["-"])[0], **entry} if isinstance(entry, dict) else entry
        status = entry.get("status", {}).get(entry.get("reader")) if not sources.problems([entry]) else None
        if (key not in sources.RESTRICTED or key not in texts.get("sources", {}) or not status
                or any(s["state"] not in sources.SWITCH or "switched_on" in s for s in entry["status"].values())
                or key not in sources._host(entry["address"]).split(".")):
            raise SetupError("the optional part has an entry with a problem: " + name)
        saved = next((s for s in items if s["address"] == entry["address"] and s["reader"] == entry["reader"]), None)
        switches.append({"source": key, "name": texts["sources"][key]["name"], "reader": entry["reader"],
                         "address": entry["address"], "text": texts["sources"][key]["text"], "entry": entry,
                         "status": sources.shown((saved or entry)["status"][entry["reader"]]),
                         "on": bool(saved) and sources.on(saved["status"][entry["reader"]]), "saved": bool(saved),
                         "recommended": mark, "first": first.strip(), "install": install,
                         "default": data.get("default", False) is True})
    here = set(_optional(f"region.{pack}.countries", []))  # a text with `countries` is for a pack of one of them only
    return {"state": texts.get("state", ""), "switches": switches,
            "texts": [text for text in texts.get("no_switch", {}).values() if "countries" not in text or here & set(text["countries"])]}


def _pack_name(name):
    """The pack of the user that a name means, with no regard to capital letters."""
    packs = _optional("profile.regions", [])
    if name.lower() in packs or os.path.isfile(settings.path("sources", name.lower())):
        return name.lower()
    raise SetupError(f"there is no pack with the name {name}. Your packs: {', '.join(packs) or 'none'}")


def optional_names(pack, source, reader):
    """The source and the reader as the files name them, with no regard to capital letters. A source has two names: the
    short one and the one on the screen."""
    switches = optional(pack).get("switches", ())
    for one in switches:
        if source.casefold() in (one["source"].casefold(), one["name"].casefold()) and reader.casefold() == one["reader"].casefold():
            return one["source"], one["reader"]
    names = ", ".join(sorted({f"{one['source']} {one['reader']}" for one in switches}))
    raise SetupError(f"the optional part has no reader {source} {reader} for this pack: no switch. "
                     + (f"The names of a source and its reader: {names}" if names else "It has no reader for this pack"))


def optional_switch(pack, source, reader, value):
    """The switch of the user for one reader of the five sources. It gives the fixed text. It
    writes the entry of the reader into the sources file of the pack when the file does not hold
    it, also for "off": so a reader that is on by default is not written again with the switch on."""
    source, reader = optional_names(pack, source, reader)
    found = [s for s in optional(pack)["switches"] if s["source"] == source and s["reader"] == reader]
    items = sources.load(pack)
    for one in found:
        saved = next((s for s in items if s["address"] == one["address"] and s["reader"] == reader), None)
        if not saved and (value or one["default"]):
            saved = one["entry"]
            items.append(saved)
        for each in saved["status"] if saved else ():  # an entry can hold a second status: the page reader of its job pages
            sources.switch(saved, each, value)
    _save(pack, items)
    return found[0]["text"]


def _after(args, name):
    """The value that follows a named option, or None."""
    return args[args.index(name) + 1] if name in args else None


def _numbers(args, name):
    """The numbers of an option, or None with no such option."""
    return {int(n) for n in (_after(args, name) or "").split(",") if n} if name in args else None


def main(args):
    show = lambda value: print(json.dumps(value, ensure_ascii=False, indent=1))  # noqa: E731
    command, rest = args[:1], args[1:]
    try:
        if command == ["start"] and len(rest) <= 2:
            show(start(*rest))
        elif command == ["fetch"] and len(rest) in (2, 3) and rest[2:] in ([], ["--plain"]):
            status, text = fetch(rest[0], rest[1], len(rest) == 3)
            # an empty answer is said in words: a file with no text and a hidden text do not look the same
            print(f"status {status}\n{text}" if text.strip() else f"status {status}\nthe answer has no text: the file is empty")
        elif command == ["may"] and len(rest) == 3:
            ok = may(*rest)
            print("it may" if ok else "it may not")
            return 0 if ok else 1
        elif command == ["add"] and len(rest) == 2:
            count = add(rest[0], json.loads(rest[1]))
            print(f"saved: candidate {count} of {settings.get('computer.loops.source_candidates')}. You can leave now.")
        elif command == ["task"] and len(rest) == 2:
            print(browser_task(*rest))
        elif command == ["read"] and (len(rest) == 2 or len(rest) == 3 and rest[2] == "--lines"):
            status, ads = read_source(*rest[:2], lines=sys.stdin.read() if len(rest) == 3 else None)
            show(status)
            for number, ad in enumerate(ads, 1):
                print(number, ad.get("title", ""), ad.get("location", ""), ad.get("posted", ""), ad.get("url", ""), sep="\t")
        elif command == ["test"] and len(rest) == 1:
            last = time.monotonic()
            for name, state, why in test_all(rest[0]):
                now = time.monotonic()
                print(f"{state}: {name} ({now - last:.0f} s)" + (f": {why}" if why else ""), flush=True)
                last = now
            print(f"{source_works.count_line(sources.load(rest[0]))} {source_works.RULE}")
            print(f"state of the region: {source_works.region_state(sources.load(rest[0]))}")
        elif command == ["test"] and len(rest) >= 2:
            options = rest[2:]
            result, state = test_source(rest[0], rest[1], _numbers(options, "--region"), _numbers(options, "--job"),
                                        _after(options, "--links-page"), "--form" in options)
            show({"test": result["state"], "why": result["why"], "ads that fit": result["ads"], "state of the region": state})
        elif command == ["ads"] and len(rest) == 3:
            print(number_of_ads(*rest))
        elif command == ["tokens"] and len(rest) in (1, 2):
            import setup_state
            print(f"tokens of this run: {setup_state.of_limit(tokens(*rest), settings.get('profile.limits.agents_week_tokens'))}")
            if _run(rest[0], needed=False).get("state") == "open" and stop_reason(rest[0]):
                raise Stop(stop_reason(rest[0]))
        elif command == ["end"] and len(rest) == 1:
            show(end(rest[0]))
        elif command == ["log"] and len(rest) in (1, 2) and rest[1:] in ([], ["--all"]):
            lines, bad = log(rest[0], len(rest) == 2)
            for line in lines:
                print(line["address"], line["robots"], sep="\t")
            if bad:
                print(f"setup_sources: {bad} line(s) name a host of the five sources that is off", file=sys.stderr)
                return 1
        elif command == ["screen"] and (len(rest) == 1 or rest[1:] == ["quotes"]):
            print("\n".join(screen_lines(rest[0], bool(rest[1:]))))
            settings.clear(SHOW_FIRST)  # the list is shown now
        elif command == ["switch"] and len(rest) == 3 and rest[2] in ("show", "on", "off"):
            if rest[2] == "show":
                print("\n".join(switch_text(rest[0], rest[1])))
            else:
                shown = switch(rest[0], rest[1], rest[2] == "on")
                print(f"saved: the source is {rest[2]}. What its terms say stays as it was read: {plain(shown)}.")
                if rest[2] == "off" and _last_test(rest[0]):
                    print(_last_test(rest[0]))
        elif command == ["fit"] and (len(rest) == 1 or len(rest) == 3 and rest[2] in ("yes", "no")):
            saved = fit(rest[0], rest[1], rest[2] == "yes") if len(rest) == 3 else fit(rest[0])
            for name, address, field, good in saved:
                print(f"{name}\t{field}\t{address}" + ("" if good else "\tnot tested: it does not fit the direction of the user"))
        elif command == ["remove"] and len(rest) == 2:
            print(f"removed: {remove(*rest)} source. The search does not read it from now on.")
        elif command == ["outside"] and len(rest) == 3 and rest[2] in ("on", "off"):
            print(outside(rest[0], rest[1], rest[2] == "on"))
            print(f"saved: the outside reader is {rest[2]} for this source.")
        elif command == ["optional"] and len(rest) == 1:
            rest = [_pack_name(rest[0])]
            part = optional(rest[0])
            if not part.get("switches"):
                print("The optional part has no reader for this pack: no switch.")
            for one in part.get("switches", ()):
                if one["saved"] and not one["on"]:  # the user switched it off: one line, and no text that says "on by default"
                    print(f"{one['name']} ({one['source']}), reader type {one['reader']}: off, because you switched it off; "
                          f"{plain(one['status'])}. Its text comes again when you switch it on.\n")
                    continue
                step =os.path.relpath(os.path.join(settings.path("restricted-sources"), one["install"] or "-"), settings.ROOT)
                print(f"{one['name']} ({one['source']}), reader type {one['reader']}: {'on' if one['on'] else 'off'}, "
                      f"{plain(one['status'])}\n  {one['address']}\n"
                      + (f"  {one['first']}\n" if one["first"] else "") + f"  {one['text']}\n"
                      + (f"  {RECOMMENDED}\n" if one["recommended"] else "")
                      + (f"  {BY_DEFAULT.format(pack=rest[0], **one)}\n" if "on by default" in one["status"] else "")
                      + (f"  {INSTALL} python3 {step} run\n" if one["on"] and one["install"] else ""))
            for one in part.get("texts", ()):
                print(f"{one['name']}: no switch\n  {one['text']}\n")
        elif command == ["optional"] and len(rest) == 4:
            if rest[3].lower() not in ("on", "off"):
                raise SetupError(f"the last word is on or off, not {rest[3]}")
            pack = _pack_name(rest[0])
            rest = [pack, *optional_names(pack, *rest[1:3]), rest[3].lower()]
            print(optional_switch(rest[0], rest[1], rest[2], rest[3] == "on"))
            print(f"saved: the reader is {rest[3]}. What the terms of the site say stays as it was read.")
            if rest[3] == "off" and _last_test(rest[0]):
                print(_last_test(rest[0]))
            for one in optional(rest[0])["switches"] if rest[3] == "on" else ():
                if (one["source"], one["reader"]) == (rest[1], rest[2]) and one["install"]:
                    step = os.path.relpath(os.path.join(settings.path("restricted-sources"), one["install"]), settings.ROOT)
                    print(f"{INSTALL} python3 {step} run")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except Stop as reason:
        print(f"save and stop: {reason}. All that was checked is saved.", file=sys.stderr)
        return STOP
    except (SetupError, sources.SourcesError, settings.SettingsError) as error:
        print(f"setup_sources: {error}", file=sys.stderr)
        return 1
    except (ValueError, IndexError):
        print("setup_sources: an argument has the wrong form", file=sys.stderr)
        return 2
    except OSError as error:  # also refused or blocked. The text of the error can hold a path: the cause holds none
        print(f"setup_sources: not read or not written: {job_fetch.cause(error)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
