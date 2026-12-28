#!/usr/bin/env python3
"""Tests of scripts/robots.py: the one robots.txt check and the one client name.

No test opens an outside address. The answers of a host are given by a function,
and one test starts a server on the local address to read the header that is sent.
Each host name is invented and has no ending of a real domain.

Run: python3 scripts/test_robots.py
"""
import http.server
import os
import re
import subprocess
import sys
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import robots  # noqa: E402

ALL = "User-agent: *\n"
NAMED = "User-agent: %s\n" % robots.USER_AGENT


class Host:
    """The answers of invented hosts: {host: (status, text of robots.txt)}. It records each address."""

    def __init__(self, answers):
        self.answers = answers
        self.asked = []

    def __call__(self, url):
        self.asked.append(url)
        host = url.split("/")[2]
        if url.endswith("/robots.txt"):
            answer = self.answers[host]
            if isinstance(answer, Exception):
                raise answer
            return answer
        return 200, b"page of " + host.encode()


class Wildcards(unittest.TestCase):
    """The two cases of the hand test: the parser of the standard library permitted both."""

    def test_a_rule_for_each_address_with_a_query(self):
        text = ALL + "Disallow: /*?*\n"
        self.assertTrue(robots.allowed(text, "http://board-one/jobs"))
        self.assertFalse(robots.allowed(text, "http://board-one/jobs?q=nurse"))
        self.assertFalse(robots.allowed(text, "http://board-one/?page=2"))

    def test_a_rule_for_some_filters_only(self):
        text = ALL + "Disallow: /*?*sort=\nDisallow: /*.pdf$\n"
        self.assertTrue(robots.allowed(text, "http://board-one/jobs?q=nurse"))
        self.assertFalse(robots.allowed(text, "http://board-one/jobs?q=nurse&sort=date"))
        self.assertFalse(robots.allowed(text, "http://board-one/ad.pdf"))
        self.assertTrue(robots.allowed(text, "http://board-one/ad.pdf?view=1"))

    def test_the_end_mark_and_the_longest_rule(self):
        text = ALL + "Disallow: /jobs\nAllow: /jobs$\nAllow: /jobs?page=\n"
        self.assertTrue(robots.allowed(text, "http://board-one/jobs"))
        self.assertFalse(robots.allowed(text, "http://board-one/jobs/17"))
        self.assertFalse(robots.allowed(text, "http://board-one/jobs?q=nurse"))
        self.assertTrue(robots.allowed(text, "http://board-one/jobs?page=2"))

    def test_two_rules_of_the_same_length_permit(self):
        text = ALL + "Disallow: /jobs\nAllow: /jobs\n"
        self.assertTrue(robots.allowed(text, "http://board-one/jobs"))

    def test_an_empty_rule_and_an_empty_file_permit(self):
        self.assertTrue(robots.allowed(ALL + "Disallow:\n", "http://board-one/jobs"))
        self.assertTrue(robots.allowed("", "http://board-one/jobs"))

    def test_a_coded_letter_in_a_rule_or_in_the_address(self):
        text = ALL + "Disallow: /priv%61te\nDisallow: /closed\n"
        self.assertFalse(robots.allowed(text, "http://board-one/private"))
        self.assertFalse(robots.allowed(text, "http://board-one/clo%73ed"))

    def test_a_rule_with_many_wildcards_is_decided_at_once(self):
        text = ALL + "Disallow: /" + "*a" * 40 + "*b$\n"
        started = time.monotonic()
        self.assertTrue(robots.allowed(text, "http://board-one/" + "a" * 5000))
        self.assertFalse(robots.allowed(text, "http://board-one/" + "a" * 5000 + "b"))
        self.assertLess(time.monotonic() - started, 2)

    def test_the_end_mark_with_wildcards_before_it(self):
        text = ALL + "Disallow: /*ab*ab$\nDisallow: /x*$\n"
        self.assertFalse(robots.allowed(text, "http://board-one/abab"))
        self.assertTrue(robots.allowed(text, "http://board-one/ab"))
        self.assertTrue(robots.allowed(text, "http://board-one/ababc"))
        self.assertFalse(robots.allowed(text, "http://board-one/xyz"))

    def test_comments_spaces_and_capitals_of_a_field(self):
        text = "# the rules\nUSER-AGENT : *  # all\n  disallow :  /closed  # no\n"
        self.assertFalse(robots.allowed(text, "http://board-one/closed"))
        self.assertTrue(robots.allowed(text, "http://board-one/open"))


class Agents(unittest.TestCase):
    def test_the_group_for_the_name_of_the_tool_counts_alone_when_the_file_has_one(self):
        """The rule of the robots.txt standard: the group for all agents is for an agent with no group of its own."""
        text = NAMED + "Disallow: /named\n\n" + ALL + "Disallow: /all\n"
        self.assertFalse(robots.allowed(text, "http://board-one/named"))
        self.assertTrue(robots.allowed(text, "http://board-one/all"))
        self.assertTrue(robots.allowed(text, "http://board-one/jobs"))

    def test_a_named_group_that_forbids_nothing_permits_each_address(self):
        text = NAMED + "Disallow:\n\n" + ALL + "Disallow: /\n"
        self.assertTrue(robots.allowed(text, "http://board-one/jobs"))

    def test_with_no_group_for_the_name_of_the_tool_the_group_for_all_agents_counts(self):
        text = "User-agent: otherbot\nAllow: /\n\n" + ALL + "Disallow: /all\n"
        self.assertFalse(robots.allowed(text, "http://board-one/all"))
        self.assertTrue(robots.allowed(text, "http://board-one/jobs"))

    def test_a_file_with_a_rule_for_the_named_agent_only(self):
        text = "User-agent: %s\n" % robots.USER_AGENT.upper() + "Disallow: /\n"
        self.assertFalse(robots.allowed(text, "http://board-one/jobs"))

    def test_the_rule_of_another_agent_is_not_read(self):
        text = "User-agent: otherbot\nDisallow: /\n\n" + ALL + "Disallow: /closed\n"
        self.assertTrue(robots.allowed(text, "http://board-one/jobs"))

    def test_two_agent_lines_share_one_group_and_two_groups_are_joined(self):
        text = "User-agent: otherbot\n" + NAMED + "Disallow: /one\n\n" + NAMED + "Disallow: /two\n"
        self.assertFalse(robots.allowed(text, "http://board-one/one"))
        self.assertFalse(robots.allowed(text, "http://board-one/two"))


class Run(unittest.TestCase):
    def setUp(self):
        robots.SEEN.clear()

    def test_each_board_has_its_own_file(self):
        host = Host({"a.boards": (200, b"User-agent: *\nAllow: /\n"),
                     "b.boards": (200, b"User-agent: *\nDisallow: /\n")})
        self.assertTrue(robots.permitted("http://a.boards/jobs", get=host))
        self.assertFalse(robots.permitted("http://b.boards/jobs", get=host))
        self.assertEqual(host.asked, ["http://a.boards/robots.txt", "http://b.boards/robots.txt"])

    def test_one_read_of_the_file_for_each_host_in_one_run(self):
        host = Host({"board-one": (200, b"User-agent: *\nDisallow: /*?*\n")})
        self.assertTrue(robots.permitted("http://board-one/jobs", get=host))
        self.assertFalse(robots.permitted("http://board-one/jobs?q=nurse", get=host))
        self.assertEqual(len(host.asked), 1)

    def test_no_file_permits_and_a_file_that_the_site_refuses_or_that_cannot_be_read_forbids(self):
        """A status from 400 to 499 says that the host has no robots.txt for this reader: each address is
        permitted. 401 and 403 are a refusal, and a server error is no answer: both forbid."""
        for status, expected in ((404, True), (410, True), (400, True), (429, True), (401, False), (403, False), (500, False), (503, False)):
            robots.SEEN.clear()
            host = Host({"board-one": (status, b"")})
            self.assertIs(robots.permitted("http://board-one/jobs", get=host), expected, status)
        robots.SEEN.clear()
        host = Host({"board-one": OSError("no answer")})
        self.assertFalse(robots.permitted("http://board-one/jobs", get=host))

    def test_the_words_of_a_refusal_say_if_the_file_forbids_or_cannot_be_read(self):
        host = Host({"board-one": (500, b""), "board-two": (200, b"User-agent: *\nDisallow: /\n")})
        for name, words in (("board-one", "cannot be read"), ("board-two", "does not permit")):
            self.assertFalse(robots.permitted(f"http://{name}/jobs", get=host))
            self.assertIn(words, robots.refusal(f"http://{name}/jobs"))
            with self.assertRaisesRegex(robots.Forbidden, words):
                robots.fetch(f"http://{name}/jobs", get=host)

    def test_an_address_that_is_not_a_web_address_is_forbidden(self):
        host = Host({})
        self.assertFalse(robots.permitted("ftp://board-one/jobs", get=host))
        self.assertFalse(robots.permitted("jobs.html", get=host))
        self.assertEqual(host.asked, [])

    def test_a_source_that_the_user_switched_on_is_not_checked(self):
        host = Host({"board-one": (200, b"User-agent: *\nDisallow: /\n")})
        self.assertTrue(robots.permitted("http://board-one/jobs", covered=True, get=host))
        self.assertEqual(host.asked, [])

    def test_fetch_refuses_a_forbidden_address_and_does_not_open_it(self):
        host = Host({"board-one": (200, b"User-agent: *\nDisallow: /*?*\n")})
        with self.assertRaises(robots.Forbidden):
            robots.fetch("http://board-one/jobs?q=nurse", get=host)
        self.assertEqual(host.asked, ["http://board-one/robots.txt"])
        self.assertEqual(robots.fetch("http://board-one/jobs", get=host), b"page of board-one")

    def test_a_redirect_is_checked_before_it_is_followed(self):
        asked = []
        pages = {"http://board-one/robots.txt": (200, b"User-agent: *\nDisallow: /*?*\n"),
                 "http://board-one/old": (302, b"/new"),
                 "http://board-one/new": (200, b"the new page"),
                 "http://board-one/moved": (301, b"http://board-two/jobs"),
                 "http://board-one/search": (302, b"/new?q=nurse"),
                 "http://board-two/robots.txt": (301, b"http://board-two/rules"),
                 "http://board-two/rules": (200, b"User-agent: *\nDisallow: /\n")}

        def get(url):
            asked.append(url)
            return pages[url]

        self.assertEqual(robots.fetch("http://board-one/old", get=get), b"the new page")
        with self.assertRaises(robots.Forbidden):
            robots.fetch("http://board-one/search", get=get)
        with self.assertRaises(robots.Forbidden):  # the switch of one source covers no other host
            robots.fetch("http://board-one/moved", covered=True, get=get)
        self.assertNotIn("http://board-one/new?q=nurse", asked)
        self.assertNotIn("http://board-two/jobs", asked)

    def test_fetch_makes_one_try_and_raises_on_a_block(self):
        calls = []

        def blocked(url):
            calls.append(url)
            return (404, b"") if url.endswith("/robots.txt") else (403, b"")

        with self.assertRaises(robots.Blocked):
            robots.fetch("http://board-one/jobs", get=blocked)
        self.assertEqual(calls, ["http://board-one/robots.txt", "http://board-one/jobs"])


class Handler(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        Handler.seen.append((self.path, self.headers.get(robots.HEADER)))
        body = b"User-agent: *\nDisallow: /*?*\n" if self.path == "/robots.txt" else b"the page"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ClientName(unittest.TestCase):
    def test_each_request_sends_the_one_name(self):
        robots.SEEN.clear()
        del Handler.seen[:]
        server = http.server.HTTPServer(("localhost", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = "http://localhost:%d" % server.server_address[1]
            self.assertEqual(robots.fetch(base + "/jobs"), b"the page")
            with self.assertRaises(robots.Forbidden):
                robots.fetch(base + "/jobs?q=nurse")
            script = os.path.join(ROOT, "scripts", "robots.py")
            for address, code, word in ((base + "/jobs", 0, "permitted\n"), (base + "/jobs?q=nurse", 1, "forbidden\n")):
                command = subprocess.run([sys.executable, "-B", script, address], capture_output=True, text=True)
                self.assertEqual((command.returncode, command.stdout), (code, word))
        finally:
            server.shutdown()
            server.server_close()
        # two reads by fetch, then one read of the rules by each of the two commands
        self.assertEqual([path for path, name in Handler.seen], ["/robots.txt", "/jobs", "/robots.txt", "/robots.txt"])
        self.assertEqual({name for path, name in Handler.seen}, {robots.USER_AGENT})

    def test_a_wrong_call_of_the_command_has_its_own_exit_code_and_is_not_forbidden(self):
        script = os.path.join(ROOT, "scripts", "robots.py")
        for more in ([], ["https://one.example/", "https://two.example/"]):
            command = subprocess.run([sys.executable, "-B", script, *more], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual((command.returncode, command.stdout), (2, ""))
            self.assertIn("exit 2 the call is wrong", command.stderr)

    def test_the_name_is_a_plain_token_of_the_tool(self):
        self.assertRegex(robots.USER_AGENT, r"\A[a-z-]+\Z")

    def test_one_place_in_the_shared_files_sets_the_header(self):
        """The text search: the header name in quotes is in scripts/robots.py, one time, and nowhere else."""
        header = re.compile("[\"']%s[\"']" % robots.HEADER, re.I)
        files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT,
                               capture_output=True, text=True, check=True).stdout.split("\0")
        found = []
        for name in filter(None, files):
            try:
                with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                    found += [name] * len(header.findall(f.read()))
            except (OSError, UnicodeDecodeError):
                pass
        self.assertEqual(found, ["scripts/robots.py"])


if __name__ == "__main__":
    unittest.main()
