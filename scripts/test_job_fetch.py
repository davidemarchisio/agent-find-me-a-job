#!/usr/bin/env python3
"""Tests of scripts/job_fetch.py: the page reader and its refusals.

The network is a table of invented pages. One test opens a server on this computer to
prove that a connection to it is refused. Each host name is invented and has no ending
of a real domain.

Run: python3 scripts/test_job_fetch.py
"""
import http.server
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_fetch  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402


def addresses(*found):
    return lambda host, port=None, **more: [(socket.AF_INET, 0, 0, "", (address, 0)) for address in found]


PUBLIC = addresses("93.184.216.34")
PRIVATE = addresses("10.0.0.5")
NO_RULES = {"http://board-one/robots.txt": (404, b"")}
PAGE = "http://board-one/jobs/1"


def no_host(*args, **more):
    raise socket.gaierror("no host")


def source(address, state, **more):
    status = {"state": state, "quote": "The deciding sentence.", "link": address, "read": "2030-06-01", **more}
    return {"reader": "pages", "address": address, "country": "DE", "status": {"pages": status}}


class Net:
    """get(url) -> (status, bytes) from a table. An address that is not in it raises,
    as a lost connection does."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def __call__(self, url):
        self.asked.append(url)
        if url not in self.pages:
            raise OSError("down")
        return self.pages[url]


def checker(pages, resolve=PUBLIC, items=(), **more):
    net = Net(pages)
    return job_fetch.make_check(list(items), net, resolve, **more), net


class Case(unittest.TestCase):
    def setUp(self):
        robots.SEEN.clear()


class Pages(Case):
    def test_it_gives_the_status_and_the_text(self):
        check, _ = checker({**NO_RULES, PAGE: (200, "Stelle besetzt ü".encode())})
        self.assertEqual(check(PAGE), (200, "Stelle besetzt ü"))

    def test_a_status_that_is_no_block_is_given_back(self):
        check, _ = checker({**NO_RULES, PAGE: (404, b"")})
        self.assertEqual(check(PAGE), (404, ""))

    def test_one_request_reads_a_large_job_list_and_cuts_a_body_at_the_size_limit(self):
        class Answer:
            status = 200

            def __init__(self, size):
                self.body = io.BytesIO(b"x" * size)

            def __enter__(self):
                return self

            def __exit__(self, *error):
                return False

            def read(self, most):
                return self.body.read(most)

        self.assertGreater(job_fetch.MAX_BYTES, 3_000_000)  # the JSON list of a large employer holds more than 3 MB
        for size, read in ((4_000_000, 4_000_000), (job_fetch.MAX_BYTES + 10, job_fetch.MAX_BYTES)):
            opener = types.SimpleNamespace(open=lambda request, timeout, size=size: Answer(size))
            with mock.patch.object(job_fetch, "_opener", lambda *handlers: opener):
                status, body = job_fetch._get(PAGE)
            self.assertEqual((status, len(body)), (200, read))

    def test_only_http_and_https(self):
        check, net = checker({})
        for url in ("file:///etc/passwd", "ftp://board-one/j", "javascript:1", "", None):
            for ask in (check, check.allowed, check.read):
                self.assertRaises(ValueError, ask, url)
        self.assertEqual(net.asked, [])


class Again(Case):
    """One more try after an error: the rule of the plain requests of the page reader, the feeds and the employer boards."""

    def site(self, *answers):
        left, asked = list(answers), []

        def get(*args):
            asked.append(args)
            answer = left.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        get.asked = asked
        return get

    def test_an_error_gets_one_more_try_after_the_pause(self):
        self.assertEqual(job_fetch.RETRY_PAUSE, 3)
        lost = urllib.error.URLError("the connection was lost")
        for first in ((403, b""), (429, b""), (401, b""), (500, b""), (503, b""), lost, TimeoutError()):
            with self.subTest(first=first):
                get, waits = self.site(first, (200, b"page")), []
                self.assertEqual(job_fetch.again(get, waits.append)(PAGE, None), (200, b"page"))
                self.assertEqual((get.asked, waits), ([(PAGE, None)] * 2, [job_fetch.RETRY_PAUSE]))  # the same call a second time

    def test_the_second_answer_counts_and_there_is_no_third_request(self):
        get = self.site((500, b""), (403, b""))
        self.assertEqual(job_fetch.again(get, lambda seconds: None)(PAGE), (403, b""))
        lost = self.site(urllib.error.URLError("lost"), urllib.error.URLError("lost again"))
        with self.assertRaisesRegex(urllib.error.URLError, "lost again"):
            job_fetch.again(lost, lambda seconds: None)(PAGE)
        self.assertEqual((len(get.asked), len(lost.asked)), (2, 2))

    def test_a_good_answer_a_redirect_and_an_address_that_is_gone_get_one_request(self):
        for answer in ((200, b"page"), (302, b"/login"), (404, b""), (410, b"")):
            get, waits = self.site(answer), []
            self.assertEqual(job_fetch.again(get, waits.append)(PAGE), answer)
            self.assertEqual((len(get.asked), waits), (1, []))

    def test_an_address_that_is_refused_gets_no_second_request(self):
        get = self.site(ValueError("connected to an address that is not public"))
        with self.assertRaises(ValueError):
            job_fetch.again(get, lambda seconds: None)(PAGE)
        self.assertEqual(len(get.asked), 1)

    def test_the_request_of_the_page_reader_makes_the_new_try(self):
        waits = []
        with mock.patch.object(job_fetch, "_once", side_effect=[(503, b""), (200, b"page")]) as once:
            self.assertEqual(job_fetch._get(PAGE, waits.append), (200, b"page"))
        self.assertEqual((once.call_args_list, waits), ([mock.call(PAGE)] * 2, [job_fetch.RETRY_PAUSE]))

    def test_a_refusal_one_time_stops_no_host_and_a_refusal_two_times_stops_it(self):
        robots.SEEN.clear()
        get = self.site((404, b""), (403, b""), (200, b"open"), (403, b""), (403, b""))  # the robots.txt, then the page
        check = job_fetch.make_check([], job_fetch.again(get, lambda seconds: None), PUBLIC)
        self.assertEqual(check(PAGE), (200, "open"))
        with self.assertRaises(job_fetch.Blocked):
            check(PAGE)
        with self.assertRaises(job_fetch.Blocked):
            check(PAGE)  # the host is stopped for the run
        self.assertEqual(len(get.asked), 5)


class PrivateAddresses(Case):
    def test_a_private_address_is_refused_with_no_request(self):
        check, net = checker({**NO_RULES, PAGE: (200, b"x")}, PRIVATE)
        self.assertRaises(ValueError, check, PAGE)
        self.assertRaises(ValueError, check.read, PAGE)
        self.assertEqual(net.asked, [])

    def test_a_host_with_no_address_is_refused_with_no_request(self):
        check, net = checker({**NO_RULES, PAGE: (200, b"x")}, no_host)
        self.assertRaises(OSError, check, PAGE)
        self.assertEqual(net.asked, [])

    def test_this_computer_is_refused(self):
        loopback = lambda *a, **k: [(socket.AF_INET6, 0, 0, "", ("::1", 0, 0, 0))]  # noqa: E731
        self.assertRaises(ValueError, checker({}, loopback)[0], PAGE)

    def test_a_host_with_one_private_address_or_none_is_refused(self):
        for resolve in (addresses("93.184.216.34", "10.0.0.5"), addresses(), addresses("224.0.0.1")):
            self.assertRaises(ValueError, checker({}, resolve)[0], PAGE)

    def test_a_real_connection_to_this_computer_is_refused_before_a_request_is_sent(self):
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(200)
                self.end_headers()

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            self.assertRaises(ValueError, job_fetch._get, f"http://127.0.0.1:{server.server_port}/x")
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(seen, [])


class Redirects(Case):
    def test_a_redirect_is_followed_when_the_new_address_is_permitted(self):
        check, net = checker({**NO_RULES, PAGE: (302, b"2"), "http://board-one/jobs/2": (200, b"open")})
        self.assertEqual(check(PAGE), (200, "open"))

    def test_a_redirect_to_a_private_host_is_refused(self):
        def resolve(host, port=None, **more):
            return (PRIVATE if host == "inside" else PUBLIC)(host)

        check, net = checker({**NO_RULES, PAGE: (302, b"http://inside/x"), "http://inside/x": (200, b"secret")},
                             resolve)
        self.assertRaises(ValueError, check, PAGE)
        self.assertFalse([url for url in net.asked if "inside" in url])

    def test_a_redirect_to_a_file_is_refused(self):
        check, _ = checker({**NO_RULES, PAGE: (301, b"file:///etc/passwd")})
        self.assertRaises(ValueError, check, PAGE)

    def test_a_redirect_to_a_host_on_the_list_is_refused(self):
        check, net = checker({**NO_RULES, PAGE: (302, b"http://board-two/x"), "http://board-two/x": (200, b"x")},
                             items=[source("http://board-two/jobs", "forbidden")])
        self.assertRaises(PermissionError, check, PAGE)
        self.assertFalse([url for url in net.asked if "board-two" in url])

    def test_the_robots_file_of_the_new_host_decides_too(self):
        check, net = checker({**NO_RULES, PAGE: (302, b"http://board-two/x"), "http://board-two/x": (200, b"x"),
                              "http://board-two/robots.txt": (200, b"User-agent: *\nDisallow: /\n")})
        self.assertRaises(PermissionError, check, PAGE)
        self.assertNotIn("http://board-two/x", net.asked)

    def test_a_circle_of_redirects_ends(self):
        check, net = checker({**NO_RULES, PAGE: (302, PAGE.encode())})
        self.assertRaises(OSError, check, PAGE)
        self.assertEqual(net.asked.count(PAGE), job_fetch.HOPS)


class Robots(Case):
    def test_a_forbidden_address_is_not_read_and_the_file_is_read_one_time(self):
        rules = b"User-agent: *\nDisallow: /private\nDisallow: /*?page=\n"
        check, net = checker({"http://board-one/robots.txt": (200, rules), "http://board-one/open/1": (200, b"x"),
                              "http://board-one/open/2": (200, b"x")})
        self.assertRaises(PermissionError, check, "http://board-one/private/1")
        self.assertRaises(PermissionError, check, "http://board-one/open/1?page=2")  # a rule with a wildcard
        check("http://board-one/open/1")
        check("http://board-one/open/2")
        self.assertEqual(net.asked, ["http://board-one/robots.txt", "http://board-one/open/1",
                                     "http://board-one/open/2"])

    def test_a_robots_file_that_cannot_be_read_forbids(self):
        for answer in ({"http://board-one/robots.txt": (403, b"")}, {"http://board-one/robots.txt": (500, b"")}, {}):
            robots.SEEN.clear()
            check, net = checker({**answer, PAGE: (200, b"x")})
            self.assertRaises(PermissionError, check, PAGE)
            self.assertRaises(PermissionError, check, PAGE)
            self.assertEqual(net.asked, ["http://board-one/robots.txt"])

    def test_no_host_has_an_exception(self):
        """A job page of a site that forbids all: no other address of the site is asked in its place."""
        check, net = checker({"http://board-one/robots.txt": (200, b"User-agent: *\nDisallow: /\n")})
        for url in ("http://board-one/jobs/view/42", "http://board-one/jobs/view/a-title-42/?trk=x"):
            self.assertRaises(PermissionError, check, url)
        self.assertEqual(net.asked, ["http://board-one/robots.txt"])


class HostsThatAreNotRead(Case):
    def test_a_host_on_the_list_is_refused_with_no_request(self):
        for state in ("unclear", "forbidden", "blocked"):
            check, net = checker({**NO_RULES, PAGE: (200, b"x")}, items=[source("http://board-one/jobs", state)])
            for url in (PAGE, "http://www.board-one/jobs/1", "http://de.board-one/jobs/1"):
                self.assertRaises(PermissionError, check, url)
                self.assertRaises(PermissionError, check.allowed, url)
                self.assertRaises(PermissionError, check.read, url)
            self.assertEqual(net.asked, [])

    def test_the_switch_of_another_reader_type_does_not_open_the_host(self):
        item = source("http://board-one/jobs", "forbidden")
        item["status"]["browser"] = {**item["status"]["pages"], "switched_on": True}
        check, net = checker({**NO_RULES, PAGE: (200, b"x")}, items=[item])
        self.assertRaises(PermissionError, check, PAGE)
        self.assertEqual(net.asked, [])

    def test_the_switch_of_the_user_opens_the_host_and_covers_its_robots_file(self):
        check, net = checker({PAGE: (200, b"x")}, items=[source("http://board-one/jobs", "forbidden", switched_on=True)])
        self.assertEqual(check(PAGE), (200, "x"))
        self.assertEqual(net.asked, [PAGE])

    def test_a_host_of_no_source_is_read_when_its_robots_file_permits(self):
        check, _ = checker({**NO_RULES, PAGE: (200, b"x")}, items=[source("http://board-two/jobs", "forbidden")])
        self.assertEqual(check(PAGE), (200, "x"))


class Blocks(Case):
    def test_a_block_stops_the_host_for_the_run_with_no_second_request(self):
        for status in (403, 429, 401):
            robots.SEEN.clear()
            check, net = checker({**NO_RULES, PAGE: (status, b""), "http://board-one/jobs/2": (200, b"x")})
            self.assertRaises(job_fetch.Blocked, check, PAGE)
            for url in (PAGE, "http://board-one/jobs/2", "http://www.board-one/jobs/2"):
                self.assertRaises(job_fetch.Blocked, check, url)
                self.assertRaises(job_fetch.Blocked, check.read, url)
            self.assertEqual(net.asked, ["http://board-one/robots.txt", PAGE])

    def test_a_block_is_a_refusal_for_each_caller(self):
        check, _ = checker({**NO_RULES, PAGE: (403, b"")})
        self.assertRaises(PermissionError, check, PAGE)
        self.assertRaises(robots.Blocked, check, PAGE)

    def test_a_block_stops_the_host_also_when_the_user_switched_it_on(self):
        check, net = checker({PAGE: (429, b"")}, items=[source("http://board-one/jobs", "forbidden", switched_on=True)])
        self.assertRaises(job_fetch.Blocked, check, PAGE)
        self.assertRaises(job_fetch.Blocked, check, PAGE)
        self.assertEqual(net.asked, [PAGE])

    def test_a_block_of_one_host_does_not_stop_another_host(self):
        check, _ = checker({**NO_RULES, PAGE: (403, b""), "http://board-two/robots.txt": (404, b""),
                            "http://board-two/jobs/1": (200, b"x")})
        self.assertRaises(job_fetch.Blocked, check, PAGE)
        self.assertEqual(check("http://board-two/jobs/1"), (200, "x"))

    def test_a_redirect_to_a_login_page_is_a_block(self):
        for target in (b"http://board-one/login?next=1", b"http://board-one/authwall", b"../account/sign-in/"):
            robots.SEEN.clear()
            check, net = checker({**NO_RULES, PAGE: (302, target)})
            self.assertRaises(job_fetch.Blocked, check, PAGE)
            self.assertRaises(job_fetch.Blocked, check, PAGE)
            self.assertEqual(net.asked, ["http://board-one/robots.txt", PAGE])

    def test_a_page_with_a_bot_check_is_a_block(self):
        check, net = checker({**NO_RULES, PAGE: (200, b"<title>One moment</title> Verify you are human")})
        self.assertRaises(job_fetch.Blocked, check, PAGE)
        self.assertRaises(job_fetch.Blocked, check, PAGE)
        self.assertEqual(net.asked.count(PAGE), 1)

    def test_a_word_in_an_ad_is_no_block(self):
        check, _ = checker({**NO_RULES, PAGE: (200, b"You sign in new staff and plan the logins of the hall.")})
        self.assertEqual(check(PAGE)[0], 200)

    def test_the_pages_of_one_host_are_read_one_at_a_time(self):
        busy, overlap = threading.Lock(), []

        def get(url):
            if url.endswith("robots.txt"):
                return 404, b""
            overlap.append(not busy.acquire(blocking=False))
            time.sleep(0.02)  # a slow page: with no lock the next thread starts here
            busy.release()
            return 200, b"x"

        check = job_fetch.make_check([], get, PUBLIC)
        threads = [threading.Thread(target=check, args=(f"http://board-one/jobs/{n}",)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(overlap, [False] * 8)


class Browser:
    """A reader in the place of crawl4ai: (status, last address, text) from a table."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def __call__(self, url):
        self.asked.append(url)
        status, last, text = self.pages[url]
        return status, last or url, text


class ReadThroughABrowser(Case):
    def reader(self, pages, items=(), **net):
        browser = Browser(pages)
        check, _ = checker({**NO_RULES, **net}, items=items, readers={"crawl4ai": browser, "jina": browser})
        return check, browser

    def test_the_local_reader_is_the_default(self):
        self.assertEqual(job_fetch.DEFAULT, "crawl4ai")
        self.assertNotIn(job_fetch.DEFAULT, job_fetch.OUTSIDE)
        local, outside = Browser({PAGE: (200, "", "# local")}), Browser({PAGE: (200, "", "# outside")})
        check, _ = checker(NO_RULES, readers={"crawl4ai": local, "jina": outside})
        self.assertEqual(check.read(PAGE), "# local")
        self.assertEqual(outside.asked, [])
        self.assertEqual(check.read(PAGE, "jina"), "# outside")

    def test_robots_decides_before_the_browser_starts(self):
        check, browser = self.reader({PAGE: (200, "", "x")}, **{"http://board-one/robots.txt": (200, b"User-agent: *\nDisallow: /\n")})
        self.assertRaises(PermissionError, check.read, PAGE)
        self.assertEqual(browser.asked, [])

    def test_a_block_stops_the_host_for_each_reader(self):
        for status in (403, 429):
            robots.SEEN.clear()
            check, browser = self.reader({PAGE: (status, "", "")})
            self.assertRaises(job_fetch.Blocked, check.read, PAGE)
            self.assertRaises(job_fetch.Blocked, check.read, PAGE)
            self.assertRaises(job_fetch.Blocked, check.read, PAGE, "jina")
            self.assertRaises(job_fetch.Blocked, check, PAGE)
            self.assertEqual(browser.asked, [PAGE])

    def test_a_bot_check_and_a_login_page_are_blocks(self):
        for answer in ((200, "", "Please verify you are human"), (200, "http://board-one/login", "Sign in")):
            robots.SEEN.clear()
            check, browser = self.reader({PAGE: answer})
            self.assertRaises(job_fetch.Blocked, check.read, PAGE)
            self.assertRaises(job_fetch.Blocked, check.read, PAGE)
            self.assertEqual(browser.asked, [PAGE])

    def test_the_text_is_dropped_when_the_browser_ends_on_a_host_that_is_not_read(self):
        check, _ = self.reader({PAGE: (200, "http://board-two/x", "text")}, items=[source("http://board-two/jobs", "unclear")])
        self.assertRaises(PermissionError, check.read, PAGE)
        check, _ = self.reader({PAGE: (200, "file:///etc/passwd", "text")})
        self.assertRaises(ValueError, check.read, PAGE)

    def test_the_text_is_dropped_when_the_browser_ends_on_an_address_that_robots_forbids(self):
        rules = {"http://board-one/robots.txt": (200, b"User-agent: *\nDisallow: /private\n")}
        check, _ = self.reader({PAGE: (200, "http://board-one/private/x", "text")}, **rules)
        self.assertRaises(PermissionError, check.read, PAGE)

    def test_a_block_on_the_last_host_stops_that_host_too(self):
        other = "http://board-two/jobs/1"
        check, browser = self.reader({PAGE: (403, "http://board-two/stop", ""), other: (200, "", "x")},
                                     **{"http://board-two/robots.txt": (404, b"")})
        self.assertRaises(job_fetch.Blocked, check.read, PAGE)
        self.assertRaises(job_fetch.Blocked, check.read, other)
        self.assertEqual(browser.asked, [PAGE])

    def test_a_block_of_the_outside_reader_stops_it_for_each_host(self):
        other = "http://board-two/jobs/1"
        asked = []

        def refused(url):
            asked.append(url)
            raise job_fetch.Blocked("refused")

        local = Browser({other: (200, "", "x")})
        check, _ = checker({**NO_RULES, "http://board-two/robots.txt": (404, b"")},
                           readers={"crawl4ai": local, "jina": refused})
        self.assertRaises(job_fetch.Blocked, check.read, PAGE, "jina")
        self.assertRaises(job_fetch.Blocked, check.read, other, "jina")
        self.assertEqual(asked, [PAGE])
        self.assertEqual(check.read(other), "x")  # the local reader goes on with the other host

    def test_a_block_of_the_site_through_the_outside_reader_stops_the_site_only(self):
        other = "http://board-two/jobs/1"
        check, browser = self.reader({PAGE: (403, "", ""), other: (200, "", "x")},
                                     **{"http://board-two/robots.txt": (404, b"")})
        self.assertRaises(job_fetch.Blocked, check.read, PAGE, "jina")
        self.assertRaises(job_fetch.Blocked, check.read, PAGE, "jina")
        self.assertEqual(check.read(other, "jina"), "x")
        self.assertEqual(browser.asked, [PAGE, other])

    def test_another_status_raises(self):
        check, _ = self.reader({PAGE: (500, "", "")})
        self.assertRaises(OSError, check.read, PAGE)


class Readers(Case):
    def run_reader(self, stdout, returncode=0):
        calls = []

        def run(argv, **more):
            calls.append((argv, more))
            return types.SimpleNamespace(returncode=returncode, stdout=stdout, stderr="")

        return run, calls

    def test_the_local_reader_gets_the_client_name_and_no_option_around_a_block(self):
        page = {"status_code": 200, "redirected_url": None, "markdown": {"raw_markdown": "# Lagerleiter"}}
        run, calls = self.run_reader(json.dumps(page))
        self.assertEqual(job_fetch.crawl4ai(PAGE, run, "crwl-tool"), (200, PAGE, "# Lagerleiter"))
        argv, more = calls[0]
        self.assertEqual(argv[:3], ["crwl-tool", "crawl", PAGE])
        self.assertIn("user_agent=" + robots.USER_AGENT, argv)
        words = " ".join(argv).lower()
        for word in ("pro" "xy", "ste" "alth", "ma" "gic", "simulate", "profile", "cookie", "random"):
            self.assertNotIn(word, words)
        self.assertNotIn("-p", argv)

    def test_no_reader_takes_a_network_path_from_the_environment(self):
        name = "HTTPS_PRO" "XY"
        before = os.environ.get(name)
        os.environ[name] = "http://inside:1"
        try:
            run, calls = self.run_reader("{}")
            self.assertRaises(OSError, job_fetch.crawl4ai, PAGE, run, "crwl-tool")
            self.assertNotIn(name, calls[0][1]["env"])
            self.assertIn("PATH", calls[0][1]["env"])
            def paths(opener):
                return [handler.proxies for handler in opener.handlers if hasattr(handler, "proxies")]

            self.assertTrue(paths(urllib.request.build_opener()))  # a plain opener takes the variable
            self.assertEqual(paths(job_fetch._opener()), [])
        finally:
            if before is None:
                del os.environ[name]
            else:
                os.environ[name] = before

    def test_the_local_reader_gives_the_last_status_and_address(self):
        page = {"status_code": 302, "redirected_status_code": 403, "redirected_url": "http://board-one/stop",
                "markdown": {"raw_markdown": ""}}
        run, _ = self.run_reader(json.dumps(page))
        self.assertEqual(job_fetch.crawl4ai(PAGE, run, "crwl-tool"), (403, "http://board-one/stop", ""))

    def test_the_local_reader_raises_when_it_gives_no_page(self):
        for stdout, code in (("", 1), ("no page", 0), ("[]", 0), ('{"status_code": 200, "markdown": null}', 0)):
            run, _ = self.run_reader(stdout, code)
            self.assertRaises(OSError, job_fetch.crawl4ai, PAGE, run, "crwl-tool")

        def slow(argv, **more):
            raise subprocess.TimeoutExpired(argv, 1)

        self.assertRaises(OSError, job_fetch.crawl4ai, PAGE, slow, "crwl-tool")

    def test_the_command_of_the_local_reader_comes_from_the_computer_file(self):
        before = os.environ.get(settings.VARIABLE)
        with tempfile.TemporaryDirectory() as my:
            os.environ[settings.VARIABLE] = my
            try:
                tool = os.path.join(my, "crwl")
                settings.set("computer.tools.crwl", tool)
                self.assertEqual(job_fetch._tool(), tool)
            finally:
                if before is None:
                    del os.environ[settings.VARIABLE]
                else:
                    os.environ[settings.VARIABLE] = before

    def test_the_outside_reader_makes_one_request_also_after_a_429(self):
        asked = []

        def refuse(request, timeout=None):
            asked.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", {}, None)

        self.assertRaises(job_fetch.Blocked, job_fetch.jina, PAGE, refuse)
        self.assertEqual(asked, ["https://%s/%s" % (job_fetch.OUTSIDE["jina"], PAGE)])

    def test_the_outside_reader_gives_the_status_of_the_site_from_its_warning_line(self):
        class Answer:
            status = 200

            def __init__(self, text):
                self.text = text

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size):
                return self.text.encode()

        blocked = "Title: \n\nURL Source: %s\n\nWarning: Target URL returned error 403: Forbidden\n\nMarkdown Content:\n" % PAGE
        self.assertEqual(job_fetch.jina(PAGE, lambda request, timeout=None: Answer(blocked))[0], 403)
        plain = "Title: Lagerleiter\n\nMarkdown Content:\nYou write a warning: no error 403 here.\n"
        self.assertEqual(job_fetch.jina(PAGE, lambda request, timeout=None: Answer(plain)), (200, PAGE, plain))


class SharedFiles(Case):
    # A setting, an argument or a field with one of the two words in its name.
    OPTION = re.compile(r"(?i)[\w-]*(?:pro" r"xy|pro" r"xies|ste" r"alth)[\w-]*[\"']?[ \t]*[:=]"
                        r"|--[\w-]*(?:pro" r"xy|ste" r"alth)")

    def test_no_shared_file_holds_an_option_for_a_changed_network_path_or_a_hidden_client(self):
        listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT,
                                capture_output=True, check=True)
        found = []
        for path in filter(None, listed.stdout.decode().split("\0")):
            full = os.path.join(ROOT, path)
            if os.path.isfile(full):
                with open(full, encoding="utf-8", errors="replace") as f:
                    found += [path for line in f if self.OPTION.search(line)]
        self.assertEqual(found, [])

    def test_the_search_finds_an_option(self):
        for line in ("pro" "xy = None", '"pro' 'xies": {', "enable_ste" "alth=True", "--pro" "xy-server x",
                     "HTTPS_PRO" "XY=http://x"):
            self.assertTrue(self.OPTION.search(line), line)
        self.assertFalse(self.OPTION.search("The reader has no pro" "xy and no ste" "alth mode."))


if __name__ == "__main__":
    unittest.main()
