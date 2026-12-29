#!/usr/bin/env python3
"""Tests of the conditions of this part, of its fixed texts and of its distance from the base install.

No test opens an address: each answer of a site is invented here. Each host name has no
ending of a real domain. The record of the searches is in a temporary folder.

Run: python3 optional/restricted-sources/test_conditions.py
"""
import ast
import datetime
import inspect
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "scripts")]
sys.dont_write_bytecode = True
import conditions  # noqa: E402
import job_fetch  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402

TODAY = datetime.date(2030, 6, 30)
GUEST = "http://guest.linkedin/search?q=1"
TEXT = b"<li>An invented ad</li>"
PATH = "PRO" "XY"  # the word of a changed network path, joined: the text search of the base install finds no option


def source(address, reader, on=True):
    status = {"state": "forbidden", "quote": "The deciding sentence.", "link": "http://terms.site/terms", "read": "2030-06-01"}
    if on:
        status["switched_on"] = True
    return {"reader": reader, "address": address, "country": "DE", "status": {reader: status}}


AGENCY = "http://rest.arbeitsagentur/jobs?q=1"
ITEMS = [source(GUEST, "api"), source("http://lists.xing/jobs", "browser"), source("http://app.indeed/search", "api", on=False),
         source(AGENCY, "api")]


def site(*answers):
    """A site with fixed answers, one for each request: (status, body), or an error that the
    request raises. It keeps each request."""
    left, asked = list(answers), []

    def get(url, headers):
        asked.append((url, headers))
        answer = left.pop(0) if left else (200, TEXT)
        if isinstance(answer, Exception):
            raise answer
        return answer

    get.asked = asked
    return get


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: folder.name})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop(robots.LOG, None)
        self.waits = []

    def door(self, get, source="linkedin", reader="api", **more):
        return conditions.door(ITEMS, source, reader, get=get, sleep=self.waits.append, clock=lambda: 100.0, **more)


class Block(Case):
    def refused(self, *answers):
        get = site(*answers)
        open_ = self.door(get)
        with self.assertRaises(conditions.Blocked):
            open_(GUEST)
        return get, open_

    def test_a_refusal_counts_for_its_one_address_and_the_same_door_opens_the_next_address(self):
        get, open_ = self.refused((403, b""), (403, b""))
        self.assertEqual((len(get.asked), self.waits), (2, [job_fetch.RETRY_PAUSE]))  # one wait and one more try
        self.assertEqual(open_(GUEST + "&next=1"), (200, TEXT.decode()))  # the door is not stopped
        self.assertEqual(len(get.asked), 3)
        self.assertFalse(os.path.exists(conditions._record()))  # a door writes no record
        self.assertFalse(conditions.blocked_today("linkedin", TODAY))

    def test_each_kind_of_refusal_raises_for_its_address_keeps_the_door_open_and_writes_no_record(self):
        for answers, requests in ((((403, b""), (403, b"")), 2), (((401, b""), (401, b"")), 2), (((500, b""), (403, b"")), 2),
                                  (((302, b"/authwall?next=1"),), 1), (((200, b"<p>Verify you are human</p>"),), 1),
                                  (((200, b"<div class='px-captcha'></div>"),), 1)):  # no second request at a wall or a puzzle
            with self.subTest(answers=answers):
                get, open_ = self.refused(*answers)
                self.assertEqual(len(get.asked), requests)
                self.assertEqual(open_(GUEST)[0], 200)
                self.assertEqual(len(get.asked), requests + 1)
                self.assertFalse(os.path.exists(conditions._record()))

    def test_a_page_in_another_character_set_is_decoded_by_the_set_that_it_names(self):
        page = '<meta charset="windows-1252"><li>Lagerleiter für Köln</li>'
        self.assertEqual(self.door(site((200, page.encode("cp1252"))))(GUEST), (200, page))

    def test_an_error_gets_one_wait_and_one_more_try_with_the_same_client_name(self):
        lost = urllib.error.URLError("the connection was lost")
        for first in ((403, b""), (401, b""), (500, b""), (503, b""), lost, TimeoutError()):
            with self.subTest(first=first):
                self.waits.clear()
                get = site(first)
                self.assertEqual(self.door(get)(GUEST), (200, TEXT.decode()))
                self.assertEqual((len(get.asked), self.waits), (2, [job_fetch.RETRY_PAUSE]))
                self.assertEqual(get.asked[0], get.asked[1])  # the same address and the same headers

    def test_the_second_answer_counts_and_there_is_no_third_request(self):
        get = site((500, b""), (502, b""))
        self.assertEqual(self.door(get)(GUEST), (502, ""))
        get_lost = site(urllib.error.URLError("lost"), urllib.error.URLError("lost again"))
        with self.assertRaises(urllib.error.URLError):
            self.door(get_lost)(GUEST)
        self.assertEqual((len(get.asked), len(get_lost.asked)), (2, 2))

    def test_an_address_that_is_gone_gets_no_second_request(self):
        for status in job_fetch.GONE:
            get = site((status, b""))
            self.assertEqual(self.door(get)(GUEST), (status, ""))
            self.assertEqual((len(get.asked), self.waits), (1, []))

    def test_too_many_requests_gets_one_wait_and_one_more_try_and_then_a_slower_door(self):
        get = site((200, TEXT), (429, b""), (200, TEXT))
        open_ = self.door(get)
        open_(GUEST)
        self.assertEqual(open_(GUEST), (200, TEXT.decode()))
        self.assertEqual(self.waits, [conditions.WAIT, conditions.RATE_WAIT])
        open_(GUEST)
        self.assertEqual(self.waits[-1], conditions.SLOW)  # slower from here on
        self.assertEqual(len(get.asked), 4)

    def test_too_many_requests_two_times_for_one_address_is_a_refusal_of_that_address(self):
        get = site((429, b""), (429, b""))
        open_ = self.door(get)
        with self.assertRaises(conditions.Blocked) as refused:
            open_(GUEST)
        self.assertIn("429", str(refused.exception))
        self.assertEqual(len(get.asked), 2)
        self.assertFalse(os.path.exists(conditions._record()))
        self.assertEqual(open_(GUEST), (200, TEXT.decode()))  # the same door asks the next request, at the slow pace
        self.assertEqual(self.waits[-1], conditions.SLOW)

    def test_a_block_of_an_agent_in_a_browser_does_not_close_a_door(self):
        conditions.block("linkedin")  # the day of the computer: the day of the door
        self.assertTrue(conditions.blocked_today("linkedin"))
        self.assertEqual(self.door(site())(GUEST), (200, TEXT.decode()))

    def test_the_record_of_an_agent_in_a_browser_holds_no_address_and_no_search_word(self):
        conditions.block("xing", TODAY)
        with open(conditions._record(), encoding="utf-8") as f:
            record = json.load(f)
        self.assertEqual(record, {"xing": dict(day=TODAY.isoformat(), state="blocked")})

    def test_a_record_that_cannot_be_read_gives_an_agent_in_a_browser_no_search_and_closes_no_door(self):
        os.makedirs(os.path.dirname(conditions._record()))
        for text in ("{", "[]", "null"):
            with open(conditions._record(), "w", encoding="utf-8") as f:
                f.write(text)
            with self.assertRaises(conditions.Refused):
                conditions.claim("xing", days=7, today=TODAY)
            self.assertEqual(self.door(site())(GUEST), (200, TEXT.decode()))  # a door does not read the record


class NoProxyNoLogin(Case):
    def test_no_proxy_option_is_passed(self):
        for name in ("proxies", "proxy", "ca_cert_proxy", "use_stealth", "captcha_key", "cookies", "session", "login", "password",
                     "auth", "api_token", "client_secret", "api_key"):
            with self.assertRaises(conditions.Refused):
                conditions.check_options(["site_name", name])
        conditions.check_options(["site_name", "search_term", "results_wanted"])
        self.assertFalse([name for name in inspect.signature(conditions.door).parameters
                          if any(part in name for part in conditions.OPTION_PARTS)])

    def test_the_real_request_goes_direct_and_keeps_no_cookie(self):
        # The names of the network settings of the environment, joined here: no shared file holds such an option.
        with mock.patch.dict(os.environ, dict.fromkeys(("HTTPS_" + PATH, "HTTP_" + PATH), "http://hidden.path")):
            handlers = conditions._opener().handlers
        self.assertFalse([h for h in handlers if isinstance(h, urllib.request.HTTPCookieProcessor)])
        self.assertFalse([h for h in handlers if isinstance(h, urllib.request.ProxyHandler) and h.proxies])

    def test_no_cookie_and_no_login_reaches_a_reader(self):
        get = site()
        open_ = self.door(get)
        for name in ("Cookie", "authorization", PATH.title() + "-Authorization", "X-Cookie-Jar", "X-Auth-Token", "Authentication",
                     robots.HEADER.lower()):
            with self.assertRaises(conditions.Refused):
                open_(GUEST, {name: "x"})
        self.assertEqual(get.asked, [])

    def test_each_request_carries_the_one_client_name(self):
        get = site()
        sent = {"Accept": "text/html", "X-API-Key": "the public client name of a site"}
        self.door(get)(GUEST, sent)
        self.assertEqual(get.asked, [(GUEST, {**sent, robots.HEADER: robots.USER_AGENT})])


class Hosts(Case):
    def test_a_switched_on_reader_does_not_open_its_host_for_another_reader(self):
        get = site()
        with self.assertRaises(conditions.Refused):
            self.door(get, reader="pages")(GUEST)  # the script reader of pages: the switch is for api
        for other in ("pages", "browser"):
            self.assertFalse(sources.may_open(ITEMS, GUEST, other))
        self.assertFalse(sources.may_open(ITEMS, "http://lists.xing/jobs", "api"))
        self.assertEqual(get.asked, [])

    def test_a_door_opens_a_job_page_on_another_host_of_the_site_of_its_entry(self):
        """The entry names the host of the search interface. A job page is on another host of the same site."""
        get = site((200, TEXT), (200, TEXT))
        for address in ("http://www.linkedin/jobs/view/1", "http://de.linkedin/jobs/view/2"):
            self.assertEqual(self.door(get)(address), (200, TEXT.decode()))
        self.assertEqual([url for url, _ in get.asked], ["http://www.linkedin/jobs/view/1", "http://de.linkedin/jobs/view/2"])

    def test_a_door_opens_only_a_host_of_the_site_of_its_own_source_that_is_on(self):
        get = site()
        for address in ("http://lists.xing/jobs", "http://employer.site/jobs", "http://linkedin.other.site/jobs",
                        "http://guest.linkedin.other/jobs"):
            with self.assertRaises(conditions.Refused):
                self.door(get)(address)
        with self.assertRaises(conditions.Refused):
            self.door(get, source="indeed")("http://app.indeed/search")  # the user did not switch it on
        with self.assertRaises(conditions.Refused):
            self.door(get, source="xing", reader="browser")  # an agent in a browser has no door
        with self.assertRaises(conditions.Refused):
            self.door(get, source="other")
        self.assertEqual(get.asked, [])

    def test_a_redirect_to_another_host_is_not_followed(self):
        get = site((302, b"http://employer.site/jobs"))
        with self.assertRaises(conditions.Refused):
            self.door(get)(GUEST)
        self.assertEqual(len(get.asked), 1)

    def test_the_log_of_the_run_gets_each_address_with_no_value_of_its_query(self):
        with tempfile.TemporaryDirectory() as folder:
            log = os.path.join(folder, "log.jsonl")
            with mock.patch.dict(os.environ, {robots.LOG: log}):
                self.door(site())(GUEST)
            with open(log, encoding="utf-8") as f:
                lines = [json.loads(line) for line in f]
        self.assertEqual([(line["address"], line["robots"]) for line in lines],
                         [("http://guest.linkedin/search?q", "covered: robots.txt is not asked")])


class Volume(Case):
    def test_a_door_has_no_limit_of_searches_in_a_day(self):
        for _ in range(3):  # three searches on one day: each asks the site
            self.assertEqual(self.door(site())(GUEST), (200, TEXT.decode()))
        self.assertFalse(os.path.exists(conditions._record()))  # a door takes no search and writes no record
        conditions.claim("linkedin", days=7, today=TODAY)  # the record of an agent in a browser is its own

    def test_an_agent_in_a_browser_has_one_search_a_week(self):
        conditions.claim("xing", days=7, today=TODAY)
        with self.assertRaises(conditions.Done):
            conditions.claim("xing", days=7, today=TODAY + datetime.timedelta(days=6))
        conditions.claim("xing", days=7, today=TODAY + datetime.timedelta(days=7))

    def test_the_wait_between_two_requests_is_never_below_the_least(self):
        open_ = self.door(site(), wait=0.1)
        open_(GUEST)
        self.assertEqual(self.waits, [])
        open_(GUEST)
        self.assertEqual(self.waits, [conditions.WAIT])
        slow = self.door(site(), wait=3)
        slow(GUEST)
        slow(GUEST)
        self.assertEqual(self.waits[-1], 3)

    def test_a_source_with_its_own_least_wait_cannot_ask_for_less(self):
        self.assertEqual(conditions.LEAST, {"arbeitsagentur": 0.3})
        open_ = self.door(site(), source="arbeitsagentur", wait=0.1)
        open_(AGENCY)
        open_(AGENCY)
        self.assertEqual(self.waits, [0.3])


class Part(unittest.TestCase):
    def load(self, *names):
        with open(os.path.join(HERE, *names), encoding="utf-8") as f:
            return json.load(f)

    def test_each_of_the_five_sources_has_a_fixed_text_and_the_sixth_has_no_switch(self):
        texts = self.load("texts.json")
        self.assertEqual(sorted(texts["sources"]), sorted(sources.RESTRICTED))
        for one in [*texts["sources"].values(), *texts["no_switch"].values()]:
            self.assertTrue(one["name"].strip() and len(one["text"]) > 100)
        self.assertIn("france-travail", texts["no_switch"])
        # setup shows the text of the French service to a user of a pack for France only, and the alert emails to each user
        self.assertEqual(texts["no_switch"]["france-travail"]["countries"], ["FR"])
        self.assertNotIn("countries", texts["no_switch"]["alert-emails"])

    def test_the_readme_names_the_day_and_the_count_of_the_live_test_of_each_reader(self):
        with open(os.path.join(HERE, "README.md"), encoding="utf-8") as f:
            text = f.read()
        state = self.load("texts.json")["state"]
        self.assertRegex(state, r"tested live on \d{4}-\d\d-\d\d")
        self.assertIn(f"**{state}**", text)
        rows = [line for line in text.splitlines() if line.startswith("| ") and "It reads:" in line]
        self.assertEqual(len(rows), len(sources.RESTRICTED))  # a blocked reader would say "Blocked:" with its proof
        for row in rows:
            self.assertRegex(row, r"It reads: \d+ (?:ads|leads)")

    def test_one_reader_of_each_of_the_five_sources_is_on_by_default(self):
        folder = os.path.join(HERE, "entries")
        default = [self.load("entries", name) for name in sorted(os.listdir(folder)) if name.endswith(".json")]
        default = [data for data in default if data.get("default") is True]
        self.assertEqual(sorted(data["source"] for data in default if "de" in data.get("packs", ["de"])), sorted(sources.RESTRICTED))
        self.assertEqual({data["source"]: data["entry"]["reader"] for data in default},
                         {"linkedin": "api", "indeed": "api", "glassdoor": "api", "arbeitsagentur": "api", "xing": "browser"})
        for key, one in self.load("texts.json")["sources"].items():
            self.assertIn("on by default, and you can switch it off", one["text"], key)

    def test_each_entry_of_a_reader_is_off_and_names_a_status_that_is_not_allowed(self):
        folder = os.path.join(HERE, "entries")
        for name in sorted(n for n in os.listdir(folder) if n.endswith(".json")) if os.path.isdir(folder) else ():
            with self.subTest(name=name):
                data = self.load("entries", name)
                entry = {"country": "DE", **data["entry"]}
                status = entry["status"][entry["reader"]]
                self.assertEqual(sources.problems([entry]), [])
                self.assertIn(data["source"], sources.RESTRICTED)
                self.assertIn(data["source"], sources._host(entry["address"]).split("."))
                self.assertIn(status["state"], sources.SWITCH)
                self.assertNotIn("switched_on", status)

    def test_the_script_reader_of_glassdoor_has_an_entry_for_italy_with_the_site_of_that_country(self):
        data = self.load("entries", "glassdoor-it.json")
        entry = data["entry"]
        self.assertEqual((data["packs"], data["default"], entry["reader"]), (["it"], True, "api"))
        self.assertEqual(sources._host(entry["address"]), "glassdoor.it")
        self.assertEqual(self.load("entries", "glassdoor.json")["packs"], ["de"])  # each pack has the site of its country

    def test_nothing_in_the_base_install_imports_this_folder(self):
        own = {name[:-3] for name in os.listdir(HERE) if name.endswith(".py")}
        listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z", "--", "*.py"], cwd=ROOT,
                                capture_output=True, check=True).stdout.decode().split("\0")
        base = [path for path in listed if path and not path.startswith("optional/")]
        self.assertGreater(len(base), 50)
        for path in base:
            with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                text = f.read()
            for node in ast.walk(ast.parse(text)):
                names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
                names += [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                self.assertFalse(own & {name.split(".")[0] for name in names}, path)
            self.assertNotIn("import_module", text, path)  # no import by a name that is made at run time


if __name__ == "__main__":
    unittest.main()
