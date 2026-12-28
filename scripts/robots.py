#!/usr/bin/env python3
"""The robots.txt check and the client name: the one place that each reader uses.

Python:   fetch(url, covered=False)      the body of the page; Forbidden when robots.txt forbids it
          permitted(url, covered=False)  True when the address may be read
          allowed(text, url)             the same question for a given text of a robots.txt
Command:  robots.py URL                  for an agent in a browser: exit 0 permitted, exit 1 forbidden,
                                         exit 2 the call is wrong (not one address): nothing was asked

A reader opens an address with fetch() only, or asks permitted() before it opens the address
by other means. No other file sets a client name.

The rules:
- A rule is compared with the full address after the host: the path and the query. `*` is
  each text, `$` is the end of the address. The longest rule that matches decides, and
  Allow wins over a Disallow of the same length.
- The group for the name that the readers send and the group for all agents are both read.
  An address is permitted only when both permit it.
- Each host has its own robots.txt, so each employer board on its own host is checked by
  itself. The file is read one time for each host in one run and is not kept after the run.
- No robots.txt (404 or 410): permitted. A robots.txt that cannot be read (a block, a server
  error, no answer): forbidden.
- When a site answers with a redirect, the new address goes through the same check first.
- With `covered=True` no robots.txt is read. A caller sets it for a source that has the
  switch of the user for this reader type, or a key that the service gave to the user.
  The caller reads that from the status of the source. It covers the host of the source
  and no other host.
- This file asks one time for each address. The request of a reader makes one more try after
  an error by itself (job_fetch.again). A block (401, 403, 429) raises Blocked: the reader stops.
- The log of a run: when the variable AFMAJ_FETCH_LOG names a file, each address that a
  reader asks for gets one line there, as JSON: the time, the address and the robots.txt
  result. A forbidden address is not opened. The robots.txt of a host gets its own line.
  The address has no user part and no value of its query.
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "agent-find-me-a-job"  # the name of the tool: no person, no account
HEADER = "User-Agent"  # the header of a request, and in lower case the field of a robots.txt
REDIRECTS = (301, 302, 303, 307, 308)
MAX = 500 * 1024  # bytes of a robots.txt that are read
SEEN = {}  # (scheme, host) -> the text of its robots.txt, None when it cannot be read
LOG = "AFMAJ_FETCH_LOG"  # the variable that names the log of a run


class Forbidden(Exception):
    """robots.txt forbids the address, or the robots.txt cannot be read."""


class Blocked(Exception):
    """The site refused the request. No more request in this run."""


def _groups(text):
    """The rules for the name of the tool and the rules for all agents, each as (allow, pattern)."""
    named, for_all = [], []
    current, agent_lines = [], False
    for line in text.lstrip("\ufeff").splitlines():
        field, colon, value = line.split("#", 1)[0].partition(":")
        field, value = field.strip().lower(), value.strip()
        if field == HEADER.lower():
            if not agent_lines:
                current, agent_lines = [], True
            if value == "*":
                current.append(for_all)
            elif value and value.lower() in USER_AGENT:  # a part of the name counts too: more rules, never fewer
                current.append(named)
        elif colon and field in ("allow", "disallow"):
            agent_lines = False
            if value:
                for rules in current:
                    rules.append((field == "allow", value))
    return named, for_all


def _matches(pattern, target):
    """True when the pattern matches the start of the target. Each part is searched one time
    from left to right, so a rule with many `*` costs no more than a plain one."""
    end = pattern.endswith("$")
    first, *rest = (pattern[:-1] if end else pattern).split("*")
    if not target.startswith(first):
        return False
    if not rest:
        return not end or first == target
    at = len(first)
    for part in rest[:-1]:
        at = target.find(part, at)
        if at < 0:
            return False
        at += len(part)
    if end:
        return len(target) - len(rest[-1]) >= at and target.endswith(rest[-1])
    return target.find(rest[-1], at) >= 0


def _permits(rules, target, form):
    best = (0, True)
    for allow, pattern in rules:
        pattern = form(pattern)
        if _matches(pattern, form(target)):
            best = max(best, (len(pattern), allow))
    return best[1]


def allowed(text, url):
    """True when the text of a robots.txt permits the address, by both groups and in both forms
    of the address: as written, and with each coded letter (%xx) decoded."""
    parts = urllib.parse.urlsplit(url)
    target = (parts.path or "/") + ("?" + parts.query if parts.query else "")
    return all(_permits(rules, target, form)
               for rules in _groups(text) for form in (str, urllib.parse.unquote))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _get(url):
    """One request with the client name: (status, body). For a redirect the body is the new address."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("not a web address")
    request = urllib.request.Request(url, headers={HEADER: USER_AGENT})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=30) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as error:
        return error.code, (error.headers.get("Location") or "").encode()


def _follow(url, get, check=None):
    for _ in range(6):
        if check:
            check(url)
        status, body = get(url)
        if not (status in REDIRECTS and body):
            return status, body
        url = urllib.parse.urljoin(url, body.decode("utf-8", "replace"))
    raise OSError("too many redirects")


def _read(scheme, host, get):
    try:
        status, body = _follow("%s://%s/robots.txt" % (scheme, host), get)
    except (OSError, ValueError):
        return None
    if status == 200:
        return body[:MAX].decode("utf-8", "replace")
    return "" if status in (404, 410) else None


def _log(address, result):
    """One line in the log of the run. The address is written with no user part and with the
    names of its query only: a value of a query can be a key or a search word of the user."""
    if os.environ.get(LOG):
        parts = urllib.parse.urlsplit(address)
        names = "&".join(name for name, _ in urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
        shown = "%s://%s%s%s" % (parts.scheme, parts.netloc.rpartition("@")[2], parts.path, "?" + names if names else "")
        with open(os.environ[LOG], "a", encoding="utf-8") as f:
            line = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "address": shown, "robots": result}
            f.write(json.dumps(line, ensure_ascii=False) + "\n")


def permitted(url, covered=False, get=None):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return False
    if covered:
        _log(url, "covered: robots.txt is not asked")
        return True
    key = (parts.scheme, parts.netloc.lower())
    if key not in SEEN:
        SEEN[key] = _read(*key, get or _get)
        _log("%s://%s/robots.txt" % key, "robots.txt cannot be read" if SEEN[key] is None else "robots.txt was asked")
    ok = SEEN[key] is not None and allowed(SEEN[key], url)
    _log(url, "permitted" if ok else "forbidden: not opened")
    return ok


def refusal(url):
    """The words for an address that permitted() refused: robots.txt forbids it, or robots.txt cannot be read."""
    parts = urllib.parse.urlsplit(url)
    if SEEN.get((parts.scheme, parts.netloc.lower()), "") is None:
        return "robots.txt of this host cannot be read, so this address is not opened"
    return "robots.txt does not permit this address"


def fetch(url, covered=False, get=None):
    """The body of the page. Raises Forbidden, Blocked, or OSError for each other answer that is not 200."""
    get = get or _get
    source = urllib.parse.urlsplit(url).netloc.lower()

    def check(address):
        here = urllib.parse.urlsplit(address).netloc.lower()
        if not permitted(address, covered and here == source, get):
            raise Forbidden(refusal(address))

    status, body = _follow(url, get, check)
    if status in (401, 403, 429):
        raise Blocked("the site refused the request: status %d" % status)
    if status != 200:
        raise OSError("status %d" % status)
    return body


if __name__ == "__main__":
    if len(sys.argv) != 2:  # its own code: exit 1 says "forbidden" only
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    ok = permitted(sys.argv[1])
    print("permitted" if ok else "forbidden")
    sys.exit(0 if ok else 1)
