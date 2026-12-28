#!/usr/bin/env python3
"""The page reader: it reads one page of a job site, and it refuses what is not permitted.

Python:  check = make_check(items)    items: the sources of the pack, from sources.load(pack)
         check(url)                   (status, text) with one plain request for each address
         check.read(url)              the text as Markdown through a browser: the local crawl4ai
         check.read(url, "jina")      the same through the outside service: the reader of a list page
         check.allowed(url)           raises when the address must not be read
Command: python3 scripts/job_fetch.py read URL     print the text of one page, as Markdown
         python3 scripts/job_fetch.py status URL   one plain request: print its status and its text
         Exit 3: the address is forbidden or blocked. Each address gets a line in the file
         page-reader.jsonl of the logs folder. The application command reads the live ad and
         the page of the employer with these two commands.

Each HTTP status of a page is given back by check(), not raised: 404 says that an ad is gone,
and 403 says that the site refused this one page. All else raises ValueError, PermissionError
or OSError, and the caller keeps the lead.

The rules:
- Only http and https, and only a host of the public network: no address of the local
  network or of this computer. The connected address is tested again before the request
  is sent, because a name can give a new address the second time.
- The page of one job is read on each public host: the ad page of a lead, and the page of a
  role in the weekly check. The switch of a source closes no job page, so a lead of a source
  that an API, an agent in a browser or an alert email gave gets its ad text. Two cases are
  refused (sources.page_open): a host of one of the five sources with no reader that is on
  for its pages, and a host that is blocked for the reader type pages. No host has an
  exception in this file.
- robots.txt is asked through robots.py, for each address. This is the one reader that asks
  it: the readers of the feeds and of the employer boards read a public interface.
- A redirect is not followed blind: each new address goes through the same three checks.
- One more try after an error. When a plain request gets a status of 400 or more, or no
  answer, the reader waits RETRY_PAUSE seconds and asks the same address one more time, with
  the same client name. The second answer counts. A 404 and a 410 say "not there" and get no
  second request. again() is this rule, and the readers of the feeds and of the employer
  boards use it too. A read through a browser is asked one time. The outside service gets
  one more request after a 429, JINA_WAIT seconds later.
- A refusal counts for its one page. check() gives the status back (401, 403, 429) with the
  text of the answer, and the next page of the same host is asked as each other page. A
  redirect to a login page is not followed: its status is given back with no text. No host
  is stopped for the run, and the pages of one host are not read one at a time.
- A read through a browser raises Blocked for the one page that the site or the outside
  service refused, or that is a check for a robot. The next read asks again.
- The text of a page is decoded as a browser does it (page_decode.py): UTF-8 when the bytes
  are valid UTF-8, else the character set that the page names.
- The reader sends the one client name of robots.py. It uses no login and no cookie, and it
  has no way around a block: no changed network path, no hidden client, no solved puzzle.
- The outside service sees the address of each page that it reads. The local reader is
  the default of read(): the pages of setup (the terms of a site) are read with it. The list
  page of a source is read through the outside service when its entry names no reader
  (scripts/job_employer.py), and the user can pick the local reader for each source.

Test: python3 scripts/test_job_fetch.py
"""
import http.client
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True  # the command of the page reader writes nothing in this folder
import page_decode  # noqa: E402
import robots  # noqa: E402
import settings
import sources

READER = "pages"  # the reader type of this file in the status of the sources
DEFAULT = "crawl4ai"
OUTSIDE = {"jina": "r.jina.ai"}  # each reader that is an outside service, and its host
LIST_READER = "jina"  # the reader of a list page of a source whose entry names none (scripts/job_employer.py)
MAX_BYTES = 16_000_000  # some job pages hold more than 1 MB of images before the text, and the JSON list of a large employer holds more than 3 MB
TIMEOUT = 20
HOPS = 6
BLOCK = (401, 403, 429)
RETRY_PAUSE = 3  # seconds before the one new try of a request that got an error
JINA_WAIT = 30  # seconds before the one new request to the outside service after a 429: its free limit is for one minute
GONE = (404, 410)  # "not there" is an answer and no error: no new try
WALL = re.compile(r"/(?:login|log-in|signin|sign-in|authwall|checkpoint)(?:[/.]|$)", re.I)
TARGET_ERROR = re.compile(r"(?m)^Warning: Target URL returned error (\d{3})\b")  # a line of the outside service
BOT_CHECK = ("challenge-platform", "px-captcha", "captcha-delivery", "verify you are human",
             "are you a robot", "unusual traffic")


class Blocked(robots.Blocked, PermissionError):
    """The site refused this one request."""


def _host(url):
    host = (urllib.parse.urlsplit(url or "").hostname or "").rstrip(".")
    return host[4:] if host.startswith("www.") and len(host) > 4 else host


def _is_public(address):
    ip = ipaddress.ip_address(address)
    return ip.is_global and not ip.is_multicast


def _public(url, resolve):
    """ValueError unless the address is http(s) and each address of its host is public."""
    parts = urllib.parse.urlsplit(url or "")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("not an http(s) address")
    infos = resolve(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
    if not infos or not all(_is_public(info[4][0]) for info in infos):
        raise ValueError("not a public host")


def _peer_public(connection):
    """Close and refuse a connection to an address that is not public. It runs after the
    connect and before the request is sent."""
    if not _is_public(connection.sock.getpeername()[0]):
        connection.close()
        raise ValueError("connected to an address that is not public")


class _HTTP(http.client.HTTPConnection):
    def connect(self):
        super().connect()
        _peer_public(self)


class _HTTPS(http.client.HTTPSConnection):
    def connect(self):
        super().connect()
        _peer_public(self)


class _Handlers(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
    def http_open(self, request):
        return self.do_open(_HTTP, request)

    def https_open(self, request):
        return self.do_open(_HTTPS, request, context=self._context)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _opener(*handlers):
    """An opener that reads no network setting of the environment: the request goes direct,
    so the test of the connected address is a test of the site itself."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), *handlers)


def again(get, sleep=None):
    """`get` with one more try after an error. get(...) gives (status, body). After a status of
    400 or more that is not in GONE, and after a request with no answer (URLError, TimeoutError),
    it waits RETRY_PAUSE seconds and makes the same call one more time: so one lost connection
    does not lose a source. The second answer is given as it is, and its error is raised."""
    def one(*args):
        try:
            answer = get(*args)
            if answer[0] < 400 or answer[0] in GONE:
                return answer
        except (urllib.error.URLError, TimeoutError):
            pass
        (sleep or time.sleep)(RETRY_PAUSE)
        return get(*args)

    return one


def _get(url, sleep=None):
    """A request on the real network, with one more try after an error (again):
    (status, the first MAX_BYTES of the body). A redirect is not followed: its body is the new address."""
    return again(_once, sleep)(url)


def _once(url):
    """One request on the real network."""
    request = urllib.request.Request(url, headers={robots.HEADER: robots.USER_AGENT})
    try:
        with _opener(_NoRedirect(), _Handlers()).open(request, timeout=TIMEOUT) as answer:
            return answer.status, answer.read(MAX_BYTES)
    except urllib.error.HTTPError as error:
        with error:
            return error.code, (error.headers.get("Location") or "").encode()


def _tool():
    """The command of the local reader: from the computer file, or from the search path."""
    try:
        return settings.get("computer.tools.crwl")
    except settings.SettingsError:
        return shutil.which("crwl")


def crawl4ai(url, run=subprocess.run, tool=None):
    """(status, last address, Markdown) through the local browser of crawl4ai. It gets the
    client name and two wait values, and no other option."""
    tool = tool or _tool()
    if not tool:
        raise OSError("the local page reader is not installed")
    argv = [tool, "crawl", url, "-o", "all", "-b", "user_agent=" + robots.USER_AGENT,
            "-c", "wait_until=domcontentloaded,delay_before_return_html=3"]
    try:
        env = {name: value for name, value in os.environ.items() if not name.lower().endswith("_proxy")}
        done = run(argv, capture_output=True, text=True, timeout=120,
                   env={**env, "CRAWL4AI_NO_CLOUD_NOTICE": "1"})
        page = json.loads(done.stdout) if not done.returncode else None
        return (page.get("redirected_status_code") or page["status_code"],
                page.get("redirected_url") or url, page["markdown"]["raw_markdown"])
    except (subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        raise OSError("the local page reader gave no page") from None


def jina(url, open=None, sleep=time.sleep):  # noqa: A002 - the name says what it stands for
    """(status, address, Markdown) through the outside service. After a 429 it waits JINA_WAIT
    seconds and asks one more time. The service answers 200 and names the status of the site
    in a warning line: that status is given. A refusal by the service itself raises Blocked."""
    open = open or _opener().open  # noqa: A001
    request = urllib.request.Request("https://%s/%s" % (OUTSIDE["jina"], url),
                                     headers={robots.HEADER: robots.USER_AGENT})
    for last in (False, True):
        try:
            with open(request, timeout=60) as answer:
                text = answer.read(MAX_BYTES).decode("utf-8", "replace")
                error = TARGET_ERROR.search(text[:2000])
                return int(error[1]) if error else answer.status, url, text
        except urllib.error.HTTPError as error:
            with error:
                if error.code == 429 and not last:
                    sleep(JINA_WAIT)
                    continue
                if error.code in BLOCK:
                    raise Blocked("the outside reader refused the request") from None
                return error.code, url, ""


READERS = {"crawl4ai": crawl4ai, "jina": jina}


def make_check(items, get=_get, resolve=socket.getaddrinfo, readers=None):
    """The reader for one run. `resolve` is the early test of the host only: the real
    request tests the connected address too."""
    readers = READERS if readers is None else readers

    def door(url):
        """The checks that need no request: public, and not closed for the page reader."""
        _public(url, resolve)
        if not sources.page_open(items, url):
            raise PermissionError("the page reader does not read this host")

    def robots_get(url):
        door(url)
        return get(url)

    def allowed(url):
        door(url)
        if not robots.permitted(url, sources.covered(items, url, READER), robots_get):
            raise PermissionError(robots.refusal(url))

    def wall(address):
        return WALL.search(urllib.parse.urlsplit(address).path) is not None

    def check(url):
        for _ in range(HOPS):
            allowed(url)
            status, body = get(url)
            if status not in robots.REDIRECTS:
                return status, page_decode.decode_page(body) if body else ""
            target = urllib.parse.urljoin(url, body.decode("utf-8", "replace")) if body else ""
            if not target or wall(target):  # a login page is not asked: the status of this page is the answer
                return status, ""
            url = target
        raise OSError("too many redirects")

    def read(url, name=DEFAULT):
        """The text of the page as Markdown. The browser follows a redirect by itself, so the
        last address is tested after the read, and its text is dropped when it is refused.
        A refusal raises Blocked for this one page."""
        reader = readers[name]
        allowed(url)
        status, last, text = reader(url)
        if status in BLOCK or (last != url and wall(last)) or any(mark in text.lower() for mark in BOT_CHECK):
            raise Blocked("the site refused the request")
        if last != url:
            allowed(last)
        if status != 200:
            raise OSError("status %s" % status)
        return text

    check.allowed, check.read = allowed, read
    return check


def main(args, check=None):
    """The command of the page reader. The application command reads the live ad and the page of the
    employer with it. Exit 0: the page was read. Exit 3: the reader refused the address, and that is
    final for this run. Exit 1: the page gave no text."""
    if len(args) != 2 or args[0] not in ("read", "status"):
        print("usage: python3 scripts/job_fetch.py read URL     the text of one page, as Markdown\n"
              "       python3 scripts/job_fetch.py status URL   one plain request: its status and its text.\n"
              "                                                 404 or 410 says that the page is gone\n"
              "Exit 3: the address is forbidden or blocked. Try no other way to read it.", file=sys.stderr)
        return 2
    try:
        if not os.environ.get(robots.LOG):  # each address gets a line in the log of the personal folder
            os.makedirs(settings.path("logs"), exist_ok=True)
            os.environ[robots.LOG] = os.path.join(settings.path("logs"), "page-reader.jsonl")
        check = check or make_check(sources.load_all())
        if args[0] == "read":
            print(check.read(args[1]))
        else:
            status, text = check(args[1])
            if status in BLOCK:  # check() gives the status of a refused page back: here it is exit 3
                raise Blocked("the site refused the request")
            print(f"status {status}\n{text}")
    except Blocked:
        print("blocked: the site refused the request. Try no other way to read it.", file=sys.stderr)
        return 3
    except PermissionError as error:
        print(f"forbidden: {error}", file=sys.stderr)
        return 3
    except (ValueError, OSError, settings.SettingsError) as error:
        print(f"job_fetch: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
