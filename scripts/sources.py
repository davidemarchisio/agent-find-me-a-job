#!/usr/bin/env python3
"""The status of the sources, and the one list of hosts that are not read.

This is the one place that decides if a reader may open a host. No other file holds a list
of hosts. A reader asks may_open() before it opens an address, then it opens the address
with robots.fetch(url, covered(...)).

Python:   load(pack)                        the sources of a pack; SourcesError when the file has a problem
          problems(items)                   the problems of the form: field names, never a value
          on(status), allowed_access(status), expired(status), shown(status)
          switch(source, reader, value)     the switch of the user for one source, with each reader type of it
          switched_off(source)              True when the user switched the source off
          not_read(items)                   the list: (host, reader type), one entry for each pair
          may_open(items, url, reader)      False when the host is on the list for this reader type
          user_off(items, url)              True when the user switched the site of the address off
          page_open(items, url, asked)      True when the page reader may ask for the page of one job on the host
          off(items, url)                   True when no reader type may open the host
          load_all()                        the sources of each pack of the user
          restricted(url)                   True for a host of one of the five sources
          never_sampled(url)                True for a host that the leakage sample never reads
          covered(items, url, reader)       True when robots.txt is covered by a switch
Commands: sources.py check PACK
          sources.py status PACK                        address, reader type, status as it is shown
          sources.py list PACK                          the hosts that are not read: host, reader type
          sources.py may PACK READER URL                exit 0 the reader may open it, exit 1 it may not
          sources.py switch PACK ADDRESS READER on|off

The file is <personal folder>/region/<pack>/sources.json. Setup writes it. One source:

    {"reader": "pages",                  the reader type that reads this source
     "address": "https://...",           the address that is read; its host is the host of the source
     "country": "DE",                    the country where the test ran
     "tested": "2030-06-01",             the test date         (these three: only for a tested source)
     "ads": 7,                           the number of ads
     "samples": ["https://..."],         sample links
     "ats": "...", "name": "...",        only for an employer board: its ATS and the employer (scripts/fetch_ats.py)
     "page": {"kind": "list", ...},      only for a site that is read by its pages (scripts/job_employer.py)
     "feed": {"kind": "json", ...},      only for a feed or a job API; it needs "name" (scripts/job_sources.py)
     "local": true,                      only for a source of the country; with no mark it is global
     "links_page": "https://...",         only for a website with a search by word: a page of the site with a link of that search
     "place_address": "https://...",      only for a source with a search by place: the address with {place}, on the same host
     "platform": "...",                  only when sources on other hosts are one platform: they count as one
     "test": {"state": "works", ...},    the result of the test "a source works" (scripts/source_works.py)
     "reached": false,                   only after a search gave its ads a score: true when one of them reached the limit
                                         of a job card. With false it does not count for the state "ready" (source_works.count)
     "default": true,                    only for a source of a shared pack that setup switches on by default
     "field": "...",                     only for an employer of a shared pack: what the employer does
     "no_fit": "...",                    only for an employer of a shared pack that does not fit the direction of the user:
                                         the sign of the titles for which this holds (setup_sources.py fit). It gets no test
     "note": "...",                      only when the user must know more: what the source is for, a duty
     "status": {"pages": {"state": "forbidden",
                          "quote": "the deciding sentence, quoted",
                          "link": "https://... where the sentence is",
                          "read": "2030-06-01",
                          "switched_on": true,
                          "by_default": true}}}    only with the switch on: setup set it, not the user

The rules:
- The reader types: api (script on an API or feed), pages (script on pages), browser (agent in
  a browser), alert (alert email), connector (official connector), hand (by hand).
- The states: allowed, unclear, forbidden, blocked. Allowed is on, and the user can switch it
  off ("switched_on": false, shown as "allowed, switched off by the user"). Unclear and forbidden
  have a switch, and they are on only with the switch on. Setup writes the switch on for each
  source that it finds, with the mark "by_default" (the third group below), and the user can
  switch each source off and on. One switch counts for the whole source: "off" closes each reader
  type of it, and "on" opens the same ones again. A saved file where only one reader type is off
  counts as off for the whole source. The switch never changes the
  state: "on by default" and "switched on by the user" never become "allowed". Blocked is off and
  has no switch. A reader type with no status is off and has no switch: setup reads the terms first.
- One group is on by default: the readers of the five sources of RESTRICTED. Setup writes their
  entries with the switch on and the mark "by_default". Their state stays forbidden, and it is
  shown as "forbidden, on by default". The user can switch each of them off, and the first
  switch of the user removes the mark.
- A second group is on by default: the job sites of a shared pack that an agent in a browser reads
  in the weekly search. Such a source has the mark "default" in the pack. Setup writes the switch
  and the mark "by_default" into each status of it that is unclear or forbidden. The state stays
  as the pack names it, and it is shown as "unclear, on by default" or "forbidden, on by default".
  The user can switch each of them off.
- A third group is on by default: each other source that setup finds, and each source of a
  shared pack. Setup writes the switch and the mark "by_default" into the status of the reader
  type of the source when it is unclear or forbidden (scripts/setup_sources.py: add, start).
  The state stays as the terms say. The user can switch each of them off.
- The leakage sample (scripts/job_leakage.py) reads no source of NEVER_SAMPLED.
- A status is valid for 90 days from the date read. After that it is shown as expired, and the
  user starts the new read. To expire changes no switch.
- The list has one entry for each host of a source and each reader type that is not on for
  that host. A host is open for a reader type when one source on it is on for that type and
  no source on it is blocked for that type. A name below a listed host (de.<host>) is not
  read either, with one case: a name that is the host of a source of its own follows its own
  sources, and only a block on the host above closes it. A host of no source is not on the
  list: robots.txt decides for it.
- One case is different: the five sources whose terms forbid automated reading (RESTRICTED).
  A host with one of these names gets a request only when a source on exactly that host is on
  for the reader type. With no such source it gets no request at all, also not for its
  robots.txt. The names are here, and in no other file of the base install.
  One more case: the door of a reader of the optional part opens the page of a job on each
  host of the site of its entry (the entry names the host of the search interface, and a job
  page is on the host of the site for one country). Its rule is in the folder of that part.
- The list is for what a search reads as a list: a feed, an API, a board, a list page. The
  page of one job is another case (page_open): the page reader asks for the ad page of a
  lead and for the page of a role in the weekly check on each host, also on the host of a
  source that has no reader or that has a status for another reader type only. Three cases
  stay closed: a host of one of the five sources follows the list for the reader type pages,
  a host that is blocked for pages gets no request, and a site that the user switched off
  gets no request for a page that is only a link of another source. A link that the user
  gives and the ad page of an application are open on such a site. robots.txt decides after that.
- The list knows hosts and reader types. Which pages of an open host a reader reads (a search,
  a list page, one job page) is a rule of that reader.
"""
import datetime
import re
import sys
import urllib.parse

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402

READERS = ("api", "pages", "browser", "alert", "connector", "hand")
STATES = ("allowed", "unclear", "forbidden", "blocked")
SWITCH = ("unclear", "forbidden")  # the states that the user can switch on
TESTS = ("works", "fails", "needs a reader")  # the states of the test of a source
UNTESTED = ("adzuna",)  # the kinds of a feed whose reader never ran against the real service: it is off
OPTIONAL = ("tested", "ads", "samples", "ats", "name", "page", "feed", "local", "platform", "test", "reached", "default", "links_page",
            "field", "no_fit", "place_address")
VALID_DAYS = 90
RESTRICTED = ("linkedin", "indeed", "glassdoor", "xing", "arbeitsagentur")  # a part of the host name, between two dots
NEVER_SAMPLED = ("linkedin",)  # of RESTRICTED: no agent in a browser reads the whole job list of such a site
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class SourcesError(Exception):
    """A problem with the status file or with a question. The text never holds a value."""


def _date(value):
    try:
        return datetime.date.fromisoformat(value) if isinstance(value, str) and DATE.fullmatch(value) else None
    except ValueError:
        return None


def _host(url):
    """The host of a web address in one form, or None."""
    try:
        parts = urllib.parse.urlsplit(url if isinstance(url, str) else "")
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    return host[4:] if host.startswith("www.") and len(host) > 4 else host


def _reader(reader):
    if reader not in READERS:
        raise SourcesError("unknown reader type")
    return reader


def on(status):
    """True when this reader type of the source is on."""
    if not isinstance(status, dict):
        return False
    state = status.get("state")
    if state == "allowed":
        return status.get("switched_on") is not False  # on, until the user switches it off
    return state in SWITCH and status.get("switched_on") is True


def allowed_access(status):
    """True only for the state allowed. A source that the user switched on never counts."""
    return isinstance(status, dict) and status.get("state") == "allowed"


def expired(status, today=None):
    """True when the status was read more than 90 days ago, or has no date that can be read."""
    read = _date(status.get("read"))
    return read is None or ((today or datetime.date.today()) - read).days > VALID_DAYS


def shown(status, today=None):
    """The status as the user sees it. The state is always the first word."""
    words = [str(status.get("state"))]
    if status.get("state") == "allowed" and status.get("switched_on") is False:
        words.append("switched off by the user")
    if status.get("state") in SWITCH and status.get("switched_on") is True:
        words.append("on by default" if status.get("by_default") is True else "switched on by the user")
    if expired(status, today):
        words.append("expired")
    return ", ".join(words)


def no_reader(source):
    """True for a source with no working reader: its test says so, or its reader is off in the system (UNTESTED).
    It gets no request, so it is on no list of the sites that a search reads."""
    test, feed = source.get("test"), source.get("feed")
    return (isinstance(test, dict) and test.get("state") == "needs a reader") or (
        isinstance(feed, dict) and feed.get("kind") in UNTESTED)


def switched_off(source):
    """True when the user switched this source off. Only the user writes the value false, and it counts for
    the whole source: an older version saved it for one reader type and left the others on."""
    return any(isinstance(status, dict) and status.get("switched_on") is False for status in source.get("status", {}).values())


def _all_off(source):
    """Switch each reader type of the source that is on to off."""
    for status in source["status"].values():
        if on(status):
            status["switched_on"] = False
            status.pop("by_default", None)


def switch(source, reader, value):
    """Set the switch of the user for one source. "off" switches off each reader type that is on. "on"
    switches on the named reader type and each one that was switched off. The states stay."""
    statuses = source.get("status", {})
    status = statuses.get(_reader(reader))
    if not isinstance(status, dict):
        raise SourcesError("this reader type has no status: no switch")
    if status.get("state") not in ("allowed", *SWITCH):
        raise SourcesError("this state has no switch")
    if not value:
        _all_off(source)
        status["switched_on"] = False
        return
    for one in statuses.values():
        if one is status or one.get("switched_on") is False:
            if one["state"] == "allowed":  # on with no switch: only the "off" of the user is saved
                one.pop("switched_on", None)
            else:
                one["switched_on"] = True
                one.pop("by_default", None)  # from here on the switch is the act of the user


def _hosts(items):
    """{host: {reader type: [the status of each source on the host]}}"""
    hosts = {}
    for source in items:
        host = _host(source.get("address"))
        if host:
            for reader in READERS:
                hosts.setdefault(host, {r: [] for r in READERS})[reader].append(source.get("status", {}).get(reader))
    return hosts


def _open(statuses):
    blocked = any(isinstance(s, dict) and s.get("state") == "blocked" for s in statuses)
    return not blocked and any(on(s) for s in statuses)


def not_read(items):
    """The list of hosts that are not read: (host, reader type), sorted, each pair one time."""
    return sorted((host, reader) for host, readers in _hosts(items).items()
                  for reader, statuses in readers.items() if not _open(statuses))


def restricted(url):
    """True when the host of the address holds the name of one of the five sources."""
    return any(part in RESTRICTED for part in (_host(url) or "").split("."))


def never_sampled(url):
    """True when the host of the address holds a name of NEVER_SAMPLED."""
    return any(part in NEVER_SAMPLED for part in (_host(url) or "").split("."))


def may_open(items, url, reader):
    """False when the host of the address is on the list for this reader type, or is no host."""
    _reader(reader)
    host, hosts = _host(url), _hosts(items)
    if not host or (restricted(url) and not _open(hosts.get(host, {}).get(reader, ()))):
        return False
    if host in hosts:  # a source on exactly this host decides for it; a block on a host above still closes it
        return _open(hosts[host][reader]) and not any(
            host.endswith("." + h) and any(isinstance(s, dict) and s.get("state") == "blocked" for s in readers[reader])
            for h, readers in hosts.items())
    return not any(r == reader and host.endswith("." + h) for h, r in not_read(items))


def user_off(items, url):
    """True when the user switched the site of this address off. A source on exactly this host decides for
    it, else a source on a host above it. A host with one more source that is on (two employers on
    one host) is not off."""
    hosts = {}
    for source in items:
        hosts.setdefault(_host(source.get("address")), []).append(source)
    host = _host(url) or ""
    near = [hosts[host]] if host in hosts else [found for h, found in hosts.items() if h and host.endswith("." + h)]
    return any(any(map(switched_off, found))
               and not any(on(status) for source in found if not switched_off(source) for status in source.get("status", {}).values())
               for found in near)


def page_open(items, url, asked=False):
    """True when the page reader may ask for the page of one job on this host: the ad page of a lead,
    and the page of a role in the weekly check. What a search reads as a list closes no job page: so a
    lead of a source that is read by its API, by an agent in a browser or by an alert email gets its ad
    text, and so does a lead on the host of a source that has no reader. Three cases are closed: a host
    of one of the five sources follows may_open() for the reader type pages, a host that is blocked for
    pages (or a name below it) gets no request, and a site that the user switched off gets none for a
    page that is only a link of another source. asked: the user gave the link, or it is the ad of an
    application: the switch of the user does not close it. robots.txt is asked after this by the page reader."""
    host = _host(url)
    if not host:
        return False
    if restricted(url):
        return may_open(items, url, "pages")
    if not asked and user_off(items, url):
        return False
    return not any((host == h or host.endswith("." + h))
                   and any(isinstance(s, dict) and s.get("state") == "blocked" for s in readers["pages"])
                   for h, readers in _hosts(items).items())


def off(items, url):
    """True when no reader type may open the host: a host of a source with no reader type on, or of one of
    the five sources with no switch. A host of no source is not off."""
    return not any(may_open(items, url, reader) for reader in READERS)


def covered(items, url, reader):
    """True when the user switched this reader type on for a source on exactly this host.
    The value for robots.fetch(url, covered): the switch covers the robots.txt of that host."""
    if not may_open(items, url, reader):
        return False
    return any(isinstance(s, dict) and s.get("state") in SWITCH and on(s)
               for s in _hosts(items).get(_host(url), {}).get(reader, ()))


def _expression(value):
    try:
        return isinstance(value, str) and bool(value) and bool(re.compile(value))
    except re.error:
        return False


def _page(page):
    """True for a page entry with a kind and the fields that its kind needs (scripts/job_employer.py)."""
    if not isinstance(page, dict):
        return False
    if page.get("kind") in ("list", "sitemap"):
        return _expression(page.get("link")) and ("range" not in page or _expression(page["range"]))
    return page.get("kind") == "json" and all(isinstance(page.get(f), str) and page[f] for f in ("link", "title"))


def _feed(feed):
    """True for a feed entry with a kind and the fields that its kind needs (scripts/job_sources.py)."""
    if not isinstance(feed, dict):
        return False
    if feed.get("kind") == "json":
        if "by_hand" in feed and feed["by_hand"] is not True:
            return False
        return all(isinstance(feed.get(f), str) and feed[f] for f in ("link", "title"))
    if feed.get("kind") == "rss":
        return (all(f not in feed or _expression(feed[f]) for f in ("company", "location", "deadline"))
                and ("deadline" not in feed or set("ymd") <= set(re.compile(feed["deadline"]).groupindex)))
    return feed.get("kind") == "adzuna"


def _test(test):
    """True for a saved test of the form that scripts/source_works.py writes."""
    return (isinstance(test, dict) and test.get("state") in TESTS
            and all(isinstance(test.get(f, False), bool) for f in ("own_titles", "list_only")) and isinstance(test.get("why", ""), str)
            and isinstance(test.get("dates", []), list) and all(d == "" or _date(d) for d in test.get("dates", [])))


def _status_problems(status, at):
    if not isinstance(status, dict):
        return ["invalid: " + at]
    found = []
    if "state" not in status:
        found.append(f"missing: {at}.state")
    elif status["state"] not in STATES:
        found.append(f"invalid: {at}.state")
    for field in ("quote", "link"):
        if not isinstance(status.get(field), str) or not status[field].strip():
            found.append(f"missing: {at}.{field}")
    if status.get("read") in settings.EMPTY:
        found.append(f"missing: {at}.read")
    elif not _date(status["read"]):
        found.append(f"invalid: {at}.read")
    if "switched_on" in status and (not isinstance(status["switched_on"], bool) or status.get("state") not in SWITCH
                                    and (status.get("state"), status["switched_on"]) != ("allowed", False)):
        found.append(f"invalid: {at}.switched_on")
    if "by_default" in status and (status["by_default"] is not True or status.get("switched_on") is not True):
        found.append(f"invalid: {at}.by_default")
    return found


def problems(items):
    """The problems of the form of the sources: field names and kinds of problem, never a value."""
    if not isinstance(items, list):
        return ["invalid: sources"]
    found = []
    for number, source in enumerate(items):
        at = f"sources[{number}]"
        if not isinstance(source, dict):
            found.append("invalid: " + at)
            continue
        checks = {
            "reader": lambda v: v in READERS,
            "address": _host,
            "country": lambda v: isinstance(v, str) and re.fullmatch(r"[A-Z]{2}", v),
            "status": lambda v: isinstance(v, dict),
            "tested": _date,
            "ads": lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0,
            "samples": lambda v: isinstance(v, list) and all(_host(link) for link in v),
            "ats": lambda v: isinstance(v, str) and v.strip(),
            "name": lambda v: isinstance(v, str) and v.strip(),
            "page": _page,
            "feed": _feed,
            "local": lambda v: isinstance(v, bool),
            "platform": lambda v: isinstance(v, str) and v.strip(),
            "test": _test,
            "reached": lambda v: isinstance(v, bool),
            "default": lambda v: v is True,
            "links_page": _host,
            "field": lambda v: isinstance(v, str) and v.strip(),
            "no_fit": lambda v: isinstance(v, str) and v.strip(),
            "place_address": lambda v: "{place}" in str(v) and _host(v) and _host(v) == _host(source.get("address")),
        }
        for field, good in checks.items():
            if field not in source:
                if field not in OPTIONAL or (field == "name" and "feed" in source):
                    found.append(f"missing: {at}.{field}")  # the output of a feed must name its source
            elif not good(source[field]):
                found.append(f"invalid: {at}.{field}")
        statuses = source.get("status") if isinstance(source.get("status"), dict) else {}
        if any(reader not in READERS for reader in statuses):
            found.append(f"unknown reader type: {at}.status")  # the name is free text: not printed
        for reader in READERS:
            if reader in statuses:
                found += _status_problems(statuses[reader], f"{at}.status.{reader}")
    return found


def load(pack):
    """The sources of a pack. A file with a problem gives no list, so it opens no host."""
    try:
        items = settings.get(f"sources.{pack}.sources")
    except settings.SettingsError as error:
        raise SourcesError(str(error)) from None
    if problems(items):
        raise SourcesError(f"the status file has a problem: run sources.py check {pack}")
    for source in items:
        if switched_off(source):  # a file of an older version can hold one status that is off beside one that is on
            _all_off(source)
    return items


def by_hand(urls):
    """True when a program can open no address of a job, because each one is a link of a feed with the mark "by_hand":
    robots.txt forbids it, and the user opens the page."""
    try:
        entries = load_all()
    except SourcesError:
        return False
    marked = {_host(entry["address"]) for entry in entries if isinstance(entry.get("feed"), dict) and "by_hand" in entry["feed"]}
    return bool(urls) and marked.issuperset(map(_host, urls))


def load_all():
    """The sources of each pack of the user, in one list."""
    try:
        packs = settings.get("profile.regions")
    except settings.SettingsError as error:
        raise SourcesError(str(error)) from None
    return [item for pack in packs for item in load(pack)]


def main(args):
    try:
        if args[:1] == ["check"] and len(args) == 2:
            try:
                found = problems(settings.get(f"sources.{args[1]}.sources"))
            except settings.SettingsError as error:
                found = [str(error)]
            print("\n".join(found) if found else "the status file is complete")
            return 1 if found else 0
        if args[:1] == ["status"] and len(args) == 2:
            for source in load(args[1]):
                for reader in READERS:
                    if reader in source["status"]:
                        print(source["address"], reader, shown(source["status"][reader]), sep="\t")
        elif args[:1] == ["list"] and len(args) == 2:
            for host, reader in not_read(load(args[1])):
                print(host, reader, sep="\t")
        elif args[:1] == ["may"] and len(args) == 4:
            return 0 if may_open(load(args[1]), args[3], args[2]) else 1
        elif args[:1] == ["switch"] and len(args) == 5 and args[4] in ("on", "off"):
            items = load(args[1])
            found = [source for source in items if source["address"] == args[2]]
            if not found:
                raise SourcesError("no source has this address")
            for source in found:
                switch(source, args[3], args[4] == "on")
            settings.set(f"sources.{args[1]}.sources", items)
            print("saved")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (SourcesError, settings.SettingsError) as error:
        print(f"sources: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"sources: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
