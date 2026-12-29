#!/usr/bin/env python3
"""Tests of scripts/job_fetch.py: the page reader and its refusals.

The network is a table of invented pages. One test opens a server on this computer to
prove that a connection to it is refused. Each host name is invented and has no ending
of a real domain.

Run: python3 scripts/test_job_fetch.py
"""
import errno
import http.server
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_fetch  # noqa: E402
import make_cv_file  # noqa: E402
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

    def test_a_refusal_two_times_gives_the_status_back_and_the_next_page_of_the_host_is_asked(self):
        robots.SEEN.clear()
        get = self.site((404, b""), (403, b""), (200, b"open"), (403, b""), (403, b"no"), (200, b"next"))  # the robots.txt, then the pages
        check = job_fetch.make_check([], job_fetch.again(get, lambda seconds: None), PUBLIC)
        self.assertEqual(check(PAGE), (200, "open"))
        self.assertEqual(check(PAGE), (403, "no"))
        self.assertEqual(check("http://board-one/jobs/2"), (200, "next"))  # the host is not stopped
        self.assertEqual(len(get.asked), 6)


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

    def test_a_redirect_to_a_host_that_is_blocked_for_pages_is_refused(self):
        check, net = checker({**NO_RULES, PAGE: (302, b"http://board-two/x"), "http://board-two/x": (200, b"x")},
                             items=[source("http://board-two/jobs", "blocked")])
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
    def test_a_host_that_is_blocked_for_pages_is_refused_with_no_request(self):
        check, net = checker({**NO_RULES, PAGE: (200, b"x")}, items=[source("http://board-one/jobs", "blocked")])
        for url in (PAGE, "http://www.board-one/jobs/1", "http://de.board-one/jobs/1"):
            self.assertRaises(PermissionError, check, url)
            self.assertRaises(PermissionError, check.allowed, url)
            self.assertRaises(PermissionError, check.read, url)
        self.assertEqual(net.asked, [])

    def test_the_job_page_of_a_source_with_no_switch_is_read_when_its_robots_file_permits(self):
        """The ad page of a lead and the page of a role in the weekly check are read, also when the source
        has no switch: only the user closes a site."""
        for state in ("unclear", "forbidden"):
            robots.SEEN.clear()
            check, net = checker({**NO_RULES, PAGE: (200, b"x")}, items=[source("http://board-one/jobs", state)])
            self.assertEqual(check(PAGE), (200, "x"))
            self.assertEqual(net.asked, ["http://board-one/robots.txt", PAGE])  # robots.txt decides

    def test_the_job_page_of_a_source_of_another_reader_type_is_read(self):
        """A source that an API or an agent in a browser reads has no status for pages: the ad page of
        its lead is read all the same, so the lead gets a score."""
        for reader in ("api", "browser", "alert"):
            robots.SEEN.clear()
            item = source("http://board-one/jobs", "unclear", switched_on=True, by_default=True)
            item["reader"], item["status"] = reader, {reader: item["status"]["pages"]}
            check, net = checker({**NO_RULES, PAGE: (200, b"x")}, items=[item])
            self.assertEqual(check(PAGE), (200, "x"))

    def test_a_host_of_one_of_the_five_sources_with_no_reader_for_its_pages_gets_no_request(self):
        item = source("http://jobs.xing.example/search", "forbidden")
        item["status"]["browser"] = {**item["status"]["pages"], "switched_on": True}
        check, net = checker({"http://jobs.xing.example/robots.txt": (404, b""), "http://jobs.xing.example/1": (200, b"x")},
                             items=[item])
        self.assertRaises(PermissionError, check, "http://jobs.xing.example/1")
        self.assertRaises(PermissionError, check, "http://de.linkedin.example/jobs/view/1")  # no entry at all
        self.assertEqual(net.asked, [])

    def test_the_switch_of_the_user_opens_the_host_and_covers_its_robots_file(self):
        check, net = checker({PAGE: (200, b"x")}, items=[source("http://board-one/jobs", "forbidden", switched_on=True)])
        self.assertEqual(check(PAGE), (200, "x"))
        self.assertEqual(net.asked, [PAGE])

    def test_a_host_of_no_source_is_read_when_its_robots_file_permits(self):
        check, _ = checker({**NO_RULES, PAGE: (200, b"x")}, items=[source("http://board-two/jobs", "forbidden")])
        self.assertEqual(check(PAGE), (200, "x"))


class Refusals(Case):
    """A refusal counts for its one page: the status is given back, and no host is stopped."""

    def test_a_refused_page_gives_its_status_and_the_next_page_of_the_host_is_read(self):
        other = "http://board-one/jobs/2"
        for status in (403, 429, 401):
            robots.SEEN.clear()
            check, net = checker({**NO_RULES, PAGE: (status, b"no"), other: (200, b"x")})
            self.assertEqual(check(PAGE), (status, "no"))
            self.assertEqual(check(other), (200, "x"))
            self.assertEqual(check(PAGE), (status, "no"))  # the same page is asked again in the same run
            self.assertEqual(net.asked, ["http://board-one/robots.txt", PAGE, other, PAGE])

    def test_a_refused_page_stops_no_read_through_a_browser(self):
        browser = Browser({"http://board-one/jobs/2": (200, "", "# list")})
        check, _ = checker({**NO_RULES, PAGE: (403, b"")}, readers={"crawl4ai": browser})
        self.assertEqual(check(PAGE)[0], 403)
        self.assertEqual(check.read("http://board-one/jobs/2"), "# list")

    def test_a_refused_page_of_a_host_that_the_user_switched_on_gives_its_status_too(self):
        check, net = checker({PAGE: (429, b"")}, items=[source("http://board-one/jobs", "forbidden", switched_on=True)])
        self.assertEqual(check(PAGE), (429, ""))
        self.assertEqual(check(PAGE), (429, ""))
        self.assertEqual(net.asked, [PAGE, PAGE])

    def test_a_site_that_the_user_switched_off_gets_no_request_for_a_link_of_another_source(self):
        off = source("http://board-one/jobs", "unclear", switched_on=False)
        start = "http://employer-nine/go"
        check, net = checker({**NO_RULES, PAGE: (200, b"x"), "http://employer-nine/robots.txt": (404, b""), start: (302, PAGE.encode())}, items=[off])
        for url in (PAGE, start):  # the link itself, and a link that leads to the site
            with self.assertRaises(PermissionError) as told:
                check(url)
            self.assertEqual(str(told.exception), job_fetch.SITE_OFF)
        self.assertEqual([url for url in net.asked if "board-one" in url], [])
        self.assertEqual(check.asked(PAGE), (200, "x"))  # the user gave the link, or it is the ad of an application
        self.assertIn("http://board-one/robots.txt", net.asked)  # and its robots.txt is asked

    def test_a_redirect_to_a_login_page_is_not_followed_and_its_status_is_given_back(self):
        other = "http://board-one/jobs/2"
        for target in (b"http://board-one/login?next=1", b"http://board-one/authwall", b"../account/sign-in/"):
            robots.SEEN.clear()
            check, net = checker({**NO_RULES, PAGE: (302, target), other: (200, b"x")})
            self.assertEqual(check(PAGE), (302, ""))
            self.assertEqual(check(other), (200, "x"))  # the host is not stopped
            self.assertEqual(net.asked, ["http://board-one/robots.txt", PAGE, other])

    def test_a_page_with_the_mark_of_a_bot_check_is_given_back_as_each_other_page(self):
        """An open ad can hold such a mark in a script address: the caller judges the text of the page."""
        page = b"<script src='challenge-platform.js'></script><h1>Lagerleiter</h1> Verify you are human"
        check, net = checker({**NO_RULES, PAGE: (200, page)})
        self.assertEqual(check(PAGE), (200, page.decode()))
        self.assertEqual(check(PAGE)[0], 200)
        self.assertEqual(net.asked.count(PAGE), 2)

    def test_the_pages_of_one_host_are_read_at_the_same_time(self):
        both = threading.Barrier(2, timeout=5)  # with one page at a time the first read waits here and breaks the barrier

        def get(url):
            if not url.endswith("robots.txt"):
                both.wait()
            return (404, b"") if url.endswith("robots.txt") else (200, b"x")

        check = job_fetch.make_check([], get, PUBLIC)
        check.allowed(PAGE)  # the robots.txt is read before the two threads start
        found = []
        threads = [threading.Thread(target=lambda n=n: found.append(check(f"http://board-one/jobs/{n}"))) for n in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(found, [(200, "x")] * 2)


class CharacterSets(Case):
    def test_a_page_in_another_character_set_is_decoded_by_the_set_that_it_names(self):
        page = '<html><head><meta charset="windows-1252"></head><body>Lagerleiter für Köln, Größe</body></html>'
        check, _ = checker({**NO_RULES, PAGE: (200, page.encode("cp1252"))})
        self.assertEqual(check(PAGE), (200, page))

    def test_a_page_in_utf_8_stays_as_it_is_and_bad_bytes_with_no_named_set_are_replaced(self):
        check, _ = checker({**NO_RULES, PAGE: (200, "Größe".encode()), "http://board-one/jobs/2": (200, b"Gr\xf6\xdfe")})
        self.assertEqual(check(PAGE), (200, "Größe"))
        self.assertEqual(check("http://board-one/jobs/2"), (200, "Gr\ufffd\ufffde"))


class Browser:
    """A reader in the place of crawl4ai: (status, last address, text) from a table."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def __call__(self, url):
        self.asked.append(url)
        status, last, text = self.pages[url]
        return status, last or url, text


class Command(Case):
    """The command of the page reader: the application command reads the live ad with it."""

    def run_main(self, args, check):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {robots.LOG: os.devnull}), mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            code = job_fetch.main(args, check)
        return code, out.getvalue(), err.getvalue()

    def test_read_prints_the_text_and_status_prints_the_status_of_a_page_that_is_gone(self):
        browser = Browser({PAGE: (200, "", "# The ad")})
        check, _ = checker({**NO_RULES, PAGE: (404, b"gone")}, readers={"crawl4ai": browser})
        self.assertEqual(self.run_main(["read", PAGE], check)[:2], (0, "# The ad\n"))
        self.assertEqual(self.run_main(["status", PAGE], check)[:2], (0, "status 404\ngone\n"))

    def test_a_refusal_and_a_block_end_with_exit_3_and_print_no_text(self):
        check, net = checker({"http://board-one/robots.txt": (200, b"User-agent: *\nDisallow: /\n")})
        code, out, err = self.run_main(["read", PAGE], check)
        self.assertEqual((code, out), (3, ""))
        self.assertIn("forbidden", err)
        robots.SEEN.clear()
        check, _ = checker({**NO_RULES, PAGE: (403, b"")})
        code, out, err = self.run_main(["status", PAGE], check)
        self.assertEqual((code, out), (3, ""))
        self.assertIn("blocked", err)
        self.assertIn("no other way", err)

    def test_a_page_that_gives_no_text_is_exit_1_and_a_wrong_call_is_exit_2(self):
        check, _ = checker(NO_RULES, readers={"crawl4ai": Browser({PAGE: (500, "", "")})})
        self.assertEqual(self.run_main(["read", PAGE], check)[0], 1)
        for args in ([], ["read"], ["open", PAGE], ["read", PAGE, PAGE]):
            self.assertEqual(self.run_main(args, check)[0], 2, args)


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

    def test_a_refusal_is_raised_for_its_one_page_and_the_next_read_asks_again(self):
        other = "http://board-one/jobs/2"
        for status in (403, 429):
            robots.SEEN.clear()
            check, browser = self.reader({PAGE: (status, "", ""), other: (200, "", "# list")}, **{other: (200, b"x")})
            self.assertRaises(job_fetch.Blocked, check.read, PAGE)
            self.assertRaises(job_fetch.Blocked, check.read, PAGE, "jina")
            self.assertEqual(check.read(other), "# list")  # the host is not stopped
            self.assertEqual(check(other), (200, "x"))
            self.assertEqual(browser.asked, [PAGE, PAGE, other])

    def test_a_bot_check_and_a_login_page_are_refusals_of_their_one_page(self):
        for answer in ((200, "", "Please verify you are human"), (200, "http://board-one/login", "Sign in")):
            robots.SEEN.clear()
            check, browser = self.reader({PAGE: answer, "http://board-one/jobs/2": (200, "", "# list")})
            self.assertRaises(job_fetch.Blocked, check.read, PAGE)
            self.assertEqual(check.read("http://board-one/jobs/2"), "# list")
            self.assertEqual(browser.asked, [PAGE, "http://board-one/jobs/2"])

    def test_the_text_is_dropped_when_the_browser_ends_on_a_host_that_is_not_read(self):
        check, _ = self.reader({PAGE: (200, "http://board-two/x", "text")}, items=[source("http://board-two/jobs", "unclear")])
        self.assertRaises(PermissionError, check.read, PAGE)
        check, _ = self.reader({PAGE: (200, "file:///etc/passwd", "text")})
        self.assertRaises(ValueError, check.read, PAGE)

    def test_the_text_is_dropped_when_the_browser_ends_on_an_address_that_robots_forbids(self):
        rules = {"http://board-one/robots.txt": (200, b"User-agent: *\nDisallow: /private\n")}
        check, _ = self.reader({PAGE: (200, "http://board-one/private/x", "text")}, **rules)
        self.assertRaises(PermissionError, check.read, PAGE)

    def test_a_refusal_on_the_last_host_does_not_stop_that_host(self):
        other = "http://board-two/jobs/1"
        check, browser = self.reader({PAGE: (403, "http://board-two/stop", ""), other: (200, "", "x")},
                                     **{"http://board-two/robots.txt": (404, b"")})
        self.assertRaises(job_fetch.Blocked, check.read, PAGE)
        self.assertEqual(check.read(other), "x")
        self.assertEqual(browser.asked, [PAGE, other])

    def test_a_refusal_of_the_outside_reader_does_not_stop_it_for_the_next_page(self):
        other = "http://board-two/jobs/1"
        asked = []

        def outside(url):
            asked.append(url)
            if url == PAGE:
                raise job_fetch.Blocked("refused")
            return 200, url, "x"

        check, _ = checker({**NO_RULES, "http://board-two/robots.txt": (404, b"")}, readers={"jina": outside})
        self.assertRaises(job_fetch.Blocked, check.read, PAGE, "jina")
        self.assertEqual(check.read(other, "jina"), "x")
        self.assertEqual(asked, [PAGE, other])

    def test_another_status_raises(self):
        check, _ = self.reader({PAGE: (500, "", "")})
        self.assertRaises(OSError, check.read, PAGE)


class Files(Case):
    """An address that gives a file and no page."""

    def reader(self, body):
        def no_page(url):
            raise job_fetch.IsFile("this address is a file, not a page, and it is not read. " + job_fetch.BY_HAND)
        return checker({**NO_RULES, PAGE: (200, body)}, readers={"crawl4ai": no_page})[0]

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext is not installed")
    def test_a_pdf_gives_its_text_through_both_reads(self):
        check = self.reader(make_cv_file.pdf("A letter has one page.\nThe date is on the right."))
        for text in (check.read(PAGE), check(PAGE)[1]):
            self.assertIn("A letter has one page.", text)
            self.assertIn("The date is on the right.", text)

    def test_a_file_that_is_not_read_ends_with_one_line_that_says_what_the_user_can_do(self):
        cases = [(b"PK zip", "a file, not a page")]
        if shutil.which("pdftotext"):
            cases += [(make_cv_file.pdf(""), "pictures and no text"), (b"%PDF-1.4 damaged", "damaged or locked")]
        for body, words in cases:
            with self.assertRaisesRegex(job_fetch.ReadError, words) as caught:
                self.reader(body).read(PAGE)
            self.assertIn("Open it yourself", str(caught.exception))
        with mock.patch.object(job_fetch.shutil, "which", lambda name: None), self.assertRaisesRegex(job_fetch.ReadError, "not installed"):
            self.reader(b"%PDF-1.4").read(PAGE)

    def test_the_file_goes_through_the_checks_of_each_address(self):
        def no_page(url):
            raise job_fetch.IsFile("file")
        check, net = checker({**NO_RULES, PAGE: (302, b"http://inside/x")}, readers={"crawl4ai": no_page},
                             resolve=lambda host, port=None, **more: (PRIVATE if host == "inside" else PUBLIC)(host, port))
        self.assertRaises(ValueError, check.read, PAGE)
        self.assertNotIn("http://inside/x", net.asked)

    def test_the_cause_of_each_failure_is_in_plain_words_with_no_path_and_no_address(self):
        logs = settings.path("logs")
        cases = ((OSError(errno.EROFS, "Read-only", logs + "/secret-name"), "the personal folder is read-only for this program"),
                 (PermissionError(errno.EACCES, "denied", logs + "/secret-name"), "no permission for a file in the personal folder"),
                 (PermissionError(errno.EACCES, "denied", "/secret-name"), "no permission for a file in a folder outside the personal folder"),
                 (OSError(errno.ENOSPC, "full", "/secret-name"), "the disk is full"),
                 (TimeoutError("secret-name"), job_fetch.NO_ANSWER),
                 (urllib.error.URLError(socket.gaierror("secret-name")), job_fetch.NO_CONNECTION),
                 (urllib.error.URLError(TimeoutError()), job_fetch.NO_ANSWER),
                 (job_fetch.Blocked("the site refused the request"), "the site refused the request"),
                 (OSError("status 500"), "the site answered with the status 500"),
                 (OSError("secret-name"), "an error of the system (OSError)"))
        for error, words in cases:
            self.assertEqual(job_fetch.cause(error), words)

    def test_the_command_does_not_call_a_file_of_this_computer_forbidden(self):
        for error, code, line in ((PermissionError(errno.EACCES, "denied", settings.path("logs") + "/secret-name"), 1,
                                   "job_fetch: not read: no permission for a file in the personal folder\n"),
                                  (PermissionError("a rule of the site"), 3, "forbidden: a rule of the site\n")):
            check = mock.Mock(read=mock.Mock(side_effect=error))
            with mock.patch.dict(os.environ, {robots.LOG: os.devnull}), mock.patch("sys.stderr", io.StringIO()) as out:
                self.assertEqual(job_fetch.main(["read", PAGE], check), code)
            self.assertEqual(out.getvalue(), line)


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

    def test_the_local_reader_names_why_it_gave_no_page(self):
        for problem, words in (("Page.goto: Download is starting", "a file, not a page"), ("Page.goto: net::ERR_NAME_NOT_RESOLVED", "no connection"),
                               ("Page.goto: Timeout 60000ms exceeded", "no answer in time"), ("another", "gave no page")):
            run, _ = self.run_reader(json.dumps({"success": False, "error_message": problem, "markdown": None}))
            with self.assertRaisesRegex(job_fetch.ReadError, words):
                job_fetch.crawl4ai(PAGE, run, "crwl-tool")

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

    def test_the_outside_reader_asks_one_more_time_after_a_429_and_no_third_time(self):
        self.assertEqual(job_fetch.JINA_WAIT, 30)
        address = "https://%s/%s" % (job_fetch.OUTSIDE["jina"], PAGE)
        for answers, result in (([429, "# list"], (200, PAGE, "# list")), ([429, 429], job_fetch.Blocked), ([403], job_fetch.Blocked),
                                ([500], (500, PAGE, ""))):
            asked, waits, left = [], [], list(answers)

            def site(request, timeout=None):
                asked.append(request.full_url)
                answer = left.pop(0)
                if isinstance(answer, int):
                    raise urllib.error.HTTPError(request.full_url, answer, "refused", {}, None)
                return self.Answer(answer)

            if result is job_fetch.Blocked:
                self.assertRaises(job_fetch.Blocked, job_fetch.jina, PAGE, site, waits.append)
            else:
                self.assertEqual(job_fetch.jina(PAGE, site, waits.append), result)
            self.assertEqual(asked, [address] * len(answers))
            self.assertEqual(waits, [job_fetch.JINA_WAIT] * (answers[0] == 429))

    def test_the_outside_reader_gives_the_status_of_the_site_from_its_warning_line(self):
        Answer = self.Answer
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
