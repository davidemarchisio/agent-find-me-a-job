#!/usr/bin/env python3
"""The page reader: it reads one page of a job site, and it refuses what is not permitted.

Python:  check = make_check(items)    items: the sources of the pack, from sources.load(pack)
         check(url)                   (status, text) with one plain request for each address
         check.read(url)              the text as Markdown through a browser: the local crawl4ai
         check.read(url, "jina")      the same through the outside service, when the user picked it
         check.allowed(url)           raises when the address must not be read

An HTTP status that is no block is given back by check(), not raised: 404 says that an ad
is gone. All else raises ValueError, PermissionError or OSError, and the caller keeps the lead.

The rules:
- Only http and https, and only a host of the public network: no address of the local
  network or of this computer. The connected address is tested again before the request
  is sent, because a name can give a new address the second time.
- A host on the list of hosts that are not read is refused for this reader type (pages).
  The list comes from sources.py. No host has an exception in this file.
- robots.txt is asked through robots.py, for each address.
- A redirect is not followed blind: each new address goes through the same three checks.
- One more try after an error. When a plain request gets a status of 400 or more, or no
  answer, the reader waits RETRY_PAUSE seconds and asks the same address one more time, with
  the same client name. The second answer counts. A 404 and a 410 say "not there" and get no
  second request. again() is this rule, and the readers of the feeds and of the employer
  boards use it too. A read through a browser is asked one time.
- A block is a "no". After a 401, a 403, a 429 that the second request got too, a redirect
  to a login page or a page with a bot check, the reader raises Blocked and stops that host
  for the run: no new request goes to it, with no reader.
- The reader sends the one client name of robots.py. It uses no login and no cookie, and it
  has no way around a block: no changed network path, no hidden client, no solved puzzle.
- The outside service sees the address of each page that it reads. So the local reader is
  the default.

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
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import robots
import settings
import sources

READER = "pages"  # the reader type of this file in the status of the sources
DEFAULT = "crawl4ai"
OUTSIDE = {"jina": "r.jina.ai"}  # each reader that is an outside service, and its host
MAX_BYTES = 16_000_000  # some job pages hold more than 1 MB of images before the text, and the JSON list of a large employer holds more than 3 MB
TIMEOUT = 20
HOPS = 6
BLOCK = (401, 403, 429)
RETRY_PAUSE = 3  # seconds before the one new try of a request that got an error
GONE = (404, 410)  # "not there" is an answer and no error: no new try
WALL = re.compile(r"/(?:login|log-in|signin|sign-in|authwall|checkpoint)(?:[/.]|$)", re.I)
TARGET_ERROR = re.compile(r"(?m)^Warning: Target URL returned error (\d{3})\b")  # a line of the outside service
BOT_CHECK = ("challenge-platform", "px-captcha", "captcha-delivery", "verify you are human",
             "are you a robot", "unusual traffic")


class Blocked(robots.Blocked, PermissionError):
    """The site refused the request, or the host is stopped for the run. No more request in this run."""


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


def jina(url, open=None):  # noqa: A002 - the name says what it stands for
    """(status, address, Markdown) through the outside service. One request, also after a 429.
    The service answers 200 and names the status of the site in a warning line: that status
    is given. A block by the service itself raises Blocked."""
    open = open or _opener().open  # noqa: A001
    request = urllib.request.Request("https://%s/%s" % (OUTSIDE["jina"], url),
                                     headers={robots.HEADER: robots.USER_AGENT})
    try:
        with open(request, timeout=60) as answer:
            text = answer.read(MAX_BYTES).decode("utf-8", "replace")
            error = TARGET_ERROR.search(text[:2000])
            return int(error[1]) if error else answer.status, url, text
    except urllib.error.HTTPError as error:
        with error:
            if error.code in BLOCK:
                raise Blocked("the outside reader refused the request") from None
            return error.code, url, ""


READERS = {"crawl4ai": crawl4ai, "jina": jina}


def make_check(items, get=_get, resolve=socket.getaddrinfo, readers=None):
    """The reader for one run. `resolve` is the early test of the host only: the real
    request tests the connected address too."""
    readers = READERS if readers is None else readers
    stopped, locks = set(), {}

    def door(url):
        """The checks that need no request: public, not stopped, not on the list."""
        _public(url, resolve)
        if _host(url) in stopped:
            raise Blocked("this host is stopped for the run")
        if not sources.may_open(items, url, READER):
            raise PermissionError("the host is on the list of hosts that are not read")

    def robots_get(url):
        door(url)
        return get(url)

    def allowed(url):
        door(url)
        if not robots.permitted(url, sources.covered(items, url, READER), robots_get):
            raise PermissionError(robots.refusal(url))

    def stop(*names):
        stopped.update(names)
        raise Blocked("the site refused the request: the host is stopped for the run")

    def one_at_a_time(url):
        """One request at a time for each host, so that a block stops the next request too."""
        _public(url, resolve)
        return locks.setdefault(_host(url), threading.Lock())

    def blocked(status, address, text):
        return (status in BLOCK or WALL.search(urllib.parse.urlsplit(address).path) is not None
                or any(mark in text.lower() for mark in BOT_CHECK))

    def check(url):
        with one_at_a_time(url):
            hosts = []
            for _ in range(HOPS):
                allowed(url)
                hosts.append(_host(url))
                status, body = get(url)
                target = ""
                if status in robots.REDIRECTS:
                    target = urllib.parse.urljoin(url, body.decode("utf-8", "replace")) if body else ""
                    body = b""
                text = body.decode("utf-8", "replace")
                if blocked(status, target, text):
                    stop(*hosts)
                if not target:
                    return status, text
                url = target
            raise OSError("too many redirects")

    def read(url, name=DEFAULT):
        """The text of the page as Markdown. The browser follows a redirect by itself, so the
        last address is tested after the read, and its text is dropped when it is refused."""
        reader = readers[name]
        with one_at_a_time(url):
            allowed(url)
            if name in OUTSIDE and OUTSIDE[name] in stopped:
                raise Blocked("the outside reader is stopped for the run")
            try:
                status, last, text = reader(url)
            except Blocked:  # the reader itself was refused: an outside service stops for each host
                stop(OUTSIDE.get(name) or _host(url))
            if blocked(status, last if last != url else "", text):
                stop(_host(url), _host(last))
            if last != url:
                allowed(last)
            if status != 200:
                raise OSError("status %s" % status)
            return text

    check.allowed, check.read = allowed, read
    return check
