#!/usr/bin/env python3
"""The conditions of the readers of this part. They are code, not a setting.

A script reader of this folder opens each address through one door of this file, and through
nothing else. An agent in a browser takes its one search of the week with claim() and reports
a block with block().

Python:  open = door(items, source, reader)   items: the sources of the pack, from sources.load(pack)
         open(url, headers=None)              (status, text) of one request
         claim(source, days=7)                an agent in a browser: take the one search of the week
         block(source)                        an agent in a browser: record a block of today
         check_options(names)                 raises when an option of a library must not be passed

The conditions, with the place of each:
1. No login. A door sends no cookie and no login header, and it keeps no cookie between
   two requests. check_options() refuses each option of a library that carries one.
2. A refusal ends the door, for the run only. After a 401, a 403, a redirect to a login page
   or a page with a bot check, the door raises Blocked and opens no more address in this run.
   A door writes no record of a refusal and reads none: the next run asks the site again.
   One more try comes first, for an answer with a status of 400 or more and for a request
   with no answer: the door waits job_fetch.RETRY_PAUSE seconds and asks the same address one
   more time with the same client name. A 429 says "too many requests": there the wait is
   RATE_WAIT seconds, and the door waits at least SLOW seconds between two requests from then
   on. The second answer counts: a second 401, 403 or 429 is a block. A 404 and a 410 say
   "not there" and get no second request. A redirect to a login page and a page with a bot
   check get none too: the door has no way around them. A reader that sends its requests
   through a library has no door: script_reader.py says what holds there.
3. No proxy, no changed network path, no hidden client, no solved puzzle. A door has no such
   option, and it reads no network setting of the environment. check_options() refuses them.
4. Volume. At least WAIT seconds between two requests of a door, and for a source of LEAST
   the seconds that are named there. A reader can ask for more, never less. A door has no
   limit of searches in a day. An agent in a browser has one search a week.
5. Own use only. A door gives the text to its caller and writes it nowhere. No file of this
   folder publishes an ad or passes it on.
6. The status stays true. A door opens a host only for a status that the user switched on
   (unclear or forbidden). The switch changes no state: scripts/sources.py.
7. An honest client name. Each request carries the one client name of scripts/robots.py.
   A caller cannot change it.
8. No contact data that a site keeps behind a puzzle: a page with a puzzle is a block
   (condition 2). No key is in this folder: a reader that needs the public client name of a
   site names it in its own file, with the place where the site shows it.

A door opens only a host that holds the name of its source and that the user switched on for
its reader type. So the switch of one reader opens no host for another reader.

The record of the agents in a browser is one file in the folder of the logs: the searches of
the week and the blocks of a day. It holds the key of a source, a date and one word. It holds
no address and no search word. A door does not use it.

Test: python3 optional/restricted-sources/test_conditions.py
"""
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "scripts"))
import job_fetch  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

WAIT = 1.0  # the least seconds between two requests of one door
LEAST = {"arbeitsagentur": 0.3}  # a source with its own least wait: the search interface of the agency
RATE, RATE_WAIT, SLOW = 429, 10.0, 3.0  # "too many requests": the wait before the one new try, and the wait after it
SCRIPT_READERS = ("api", "pages")  # the reader types that open an address by a door
RECORD = "restricted-sources.json"  # in the folder of the logs
# A part of the name of an option that no reader passes to a library.
OPTION_PARTS = ("prox", "vpn", "stealth", "captcha", "cookie", "session", "login", "password", "credential", "auth", "token", "secret", "key")
# A part of the name of a header that no reader sends. A header with the public client name of a site is permitted.
HEADER_PARTS = ("cookie", "auth", "token", "secret", "session", "proxy")

Blocked = job_fetch.Blocked


class Refused(PermissionError):
    """A condition of this file refuses the call. No request was made."""


class Done(Exception):
    """The one search of this source for the week was made: an agent in a browser."""


def check_options(names):
    """Raise when one of the option names carries a login, a cookie, a proxy or a way around a block."""
    for name in names:
        if any(part in str(name).lower() for part in OPTION_PARTS):
            raise Refused("this option is never passed: " + str(name))


def _source(source):
    if source not in sources.RESTRICTED:
        raise Refused("not a source of this part")
    return source


def _record():
    return os.path.join(settings.path("logs"), RECORD)


def _load():
    try:
        with open(_record(), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        raise Refused("the record of the searches cannot be read: no search")
    return data


def _note(source, day, state):
    data = {**_load(), source: {"day": day.isoformat(), "state": state}}
    os.makedirs(os.path.dirname(_record()), exist_ok=True)
    with open(_record() + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(_record() + ".new", _record())


def _since(source, today):
    """(the days since the last record of the source, its state), or (None, "")."""
    last = _load().get(source)
    try:
        return (today - datetime.date.fromisoformat(last["day"])).days, last["state"]
    except (TypeError, KeyError, ValueError):
        if last is not None:
            raise Refused("the record of the searches cannot be read: no search") from None
        return None, ""


def blocked_today(source, today=None):
    days, state = _since(_source(source), today or datetime.date.today())
    return days is not None and days < 1 and state == "blocked"


def free(source, days=1, today=None):
    """For an agent in a browser: raise Blocked after a block of today, and Done when the one
    search of the last `days` days was made (7: of the week). It writes nothing."""
    since, state = _since(_source(source), today or datetime.date.today())
    if since is not None and since < 1 and state == "blocked":
        raise Blocked("this source refused the agent today: no search today")
    if since is not None and since < max(1, days):
        raise Done("the one search of this source was made")


def claim(source, days=1, today=None):
    """For an agent in a browser: take the one search of the source, when it is free(). The
    record is written before the first request, so a search that stops in the middle counts too."""
    free(source, days, today)
    _note(source, today or datetime.date.today(), "searched")


def block(source, today=None):
    """For an agent in a browser: record a block. The agent has no search of this source on that day."""
    _note(_source(source), today or datetime.date.today(), "blocked")


def _opener():
    """An opener that goes direct, follows no redirect and keeps no cookie."""
    return job_fetch._opener(job_fetch._NoRedirect(), job_fetch._Handlers())


def _get(url, headers):
    """One request on the real network: (status, body). For a redirect the body is the new address."""
    request = urllib.request.Request(url, headers=headers)
    try:
        with _opener().open(request, timeout=job_fetch.TIMEOUT) as answer:
            return answer.status, answer.read(job_fetch.MAX_BYTES)
    except urllib.error.HTTPError as error:
        with error:
            return error.code, (error.headers.get("Location") or "").encode()


def door(items, source, reader, wait=0.0, get=_get, sleep=time.sleep, clock=time.monotonic):
    """The door of one script reader for one run: for a search, and for the read of one page.
    It takes no search and keeps no record: a refusal stops this door, and a new door asks again."""
    _source(source)
    if reader not in SCRIPT_READERS:
        raise Refused("a door is for a script reader")
    state = {"stopped": False, "last": None, "wait": max(wait, LEAST.get(source, WAIT))}

    def allowed(url):
        if state["stopped"]:
            raise Blocked("this source is stopped for the run")
        if source not in (sources._host(url) or "").split("."):
            raise Refused("this address is not on a host of the source of this reader")
        if not sources.covered(items, url, reader):
            raise Refused("the user did not switch on this reader type for this host")
        robots.permitted(url, True)  # the line in the log of the run; the switch covers robots.txt

    def stop(kind):
        state["stopped"] = True
        raise Blocked(f"the site refused the request ({kind}): the source is stopped for the run")

    def ask(url, sent):
        """One request: (status, body). No answer is (None, the error)."""
        try:
            return get(url, sent)
        except (urllib.error.URLError, TimeoutError) as error:
            return None, error

    def open(url, headers=None):  # noqa: A001 - the name says what it does
        sent = dict(headers or {})
        if any(part in name.lower() for name in sent for part in HEADER_PARTS) or robots.HEADER.lower() in map(str.lower, sent):
            raise Refused("a reader sends no cookie, no login and no other client name")
        sent[robots.HEADER] = robots.USER_AGENT
        again = True
        for _ in range(job_fetch.HOPS):
            allowed(url)
            if state["last"] is not None:
                sleep(max(0.0, state["wait"] - (clock() - state["last"])))
            status, body = ask(url, sent)
            if again and (status is None or status >= 400 and status not in job_fetch.GONE):
                again = False  # an error: one wait and one more try for this address, and no third
                if status == RATE:  # too many requests: a longer wait, and slower from here on
                    state["wait"] = max(state["wait"], SLOW)
                sleep(RATE_WAIT if status == RATE else job_fetch.RETRY_PAUSE)
                status, body = ask(url, sent)
            if status is None:
                raise body
            state["last"] = clock()
            target = ""
            if status in robots.REDIRECTS:
                target = urllib.parse.urljoin(url, body.decode("utf-8", "replace")) if body else ""
                body = b""
            text = body.decode("utf-8", "replace")
            if status in job_fetch.BLOCK:
                stop(f"status {status}")
            if job_fetch.WALL.search(urllib.parse.urlsplit(target).path):
                stop("a login page")
            if any(mark in text.lower() for mark in job_fetch.BOT_CHECK):
                stop("a check for a robot")
            if not target:
                return status, text
            url = target
        raise OSError("too many redirects")

    return open
