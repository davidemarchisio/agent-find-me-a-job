#!/usr/bin/env python3
"""Tests of scripts/setup_sources.py: the tool of `/setup sources`.

No test opens an address. Each host name is invented and has no ending of a real domain.
Each test points the personal folder at a temporary folder with a profile written by hand.

Run: python3 scripts/test_setup_sources.py
"""
import contextlib
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_fetch  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import setup_sources as setup  # noqa: E402
import source_works  # noqa: E402
import sources  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "setup_sources.py")
TODAY = datetime.date(2030, 6, 30)
PACK = "north"
BOARD = "http://board-one/jobs"
FEED = "http://feed-one/jobs.json"
PROFILE = {"format": 1, "person": {"country": "DE"}, "targets": {"titles": ["Nurse"]}, "regions": [PACK]}


def entry(address=BOARD, reader="pages", state="allowed", **more):
    status = {"state": state, "quote": "The deciding sentence.", "link": "http://board-one/terms", "read": "2030-06-01"}
    return {"reader": reader, "address": address, "country": "DE", "status": {reader: status}, **more}


def feed(address=FEED, **more):
    return entry(address, "api", name="Feed one", feed={"kind": "json", "link": "{url}", "title": "title"}, **more)


def ads(count=6):
    return [{"source": "Feed one", "title": "Nurse %d" % n, "url": "http://feed-one/ad/%d" % n, "location": "Town",
             "posted": "2030-06-%02d" % (n + 1), "jd": "The full text."} for n in range(count)]


def reader(status="ok", jobs=None):
    """A reader of the system with a fixed answer. It keeps the sources that it was given."""
    seen = []

    def read(pack, items):
        seen.append(items)
        return [{"source": "Feed one", "status": status, "jobs": 0, "error": ""}, *(ads() if jobs is None else jobs)]

    return {name: read for name in setup.READERS}, seen


def pages(text="<p>Apply now</p>", error=None):
    """A page reader with a fixed answer. It keeps the addresses that it was asked for."""
    asked = []

    def check(url, *more):
        asked.append(url)
        if error:
            raise error
        return 200, text

    check.read = lambda url, *more: check(url)[1]
    check.asked = asked
    return check


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.my = folder.name
        with open(os.path.join(self.my, "profile.json"), "w", encoding="utf-8") as f:
            json.dump(PROFILE, f)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        real = settings.path  # no folder of the readers of the five sources: no reader is on by default in a test of the base
        patch = mock.patch.object(settings, "path", lambda name, pack=None: os.path.join(self.my, "no-part")
                                  if name == "restricted-sources" else real(name, pack))
        patch.start()
        self.addCleanup(patch.stop)
        robots.SEEN.clear()

    def run_tool(self, *args):
        return subprocess.run([sys.executable, "-B", SCRIPT, *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, env={**os.environ, settings.VARIABLE: self.my})

    def saved(self):
        return settings.get(f"sources.{PACK}.sources")

    def run_value(self, name):
        return settings.get(f"sources.{PACK}.run.{name}")


class Help(Case):
    def test_the_help_gives_the_form_of_an_entry_for_each_reader_with_one_example_that_the_tool_saves(self):
        text = self.run_tool("--help").stdout
        examples = [json.loads(line.split("example:", 1)[1]) for line in text.splitlines() if line.strip().startswith("example:")]
        kinds = [(one["reader"], one.get("ats") and "ats", (one.get("feed") or one.get("page") or {}).get("kind")) for one in examples]
        self.assertEqual(kinds, [("api", None, "json"), ("api", None, "rss"), ("api", "ats", None), ("pages", None, "list"),
                                 ("pages", None, "sitemap"), ("pages", None, "json"), ("browser", None, None)])
        setup.start(today=TODAY)
        for one in examples:  # each example is an entry that `add` saves as it is
            setup.add(PACK, one)
        self.assertEqual(len(self.saved()), len(examples))
        for part in ("{q} works in the address of a feed of the kinds json and rss and of a page of the kinds list and json",
                     '"link" of a list page and of a sitemap is a regular expression', "--links-page is an option of `test`, never of `read`",
                     "One `read` serves one `test`"):
            self.assertIn(part, " ".join(text.split()))


    def test_the_help_answers_what_a_session_looked_for_in_the_code(self):
        text = " ".join(self.run_tool("--help").stdout.split())
        self.assertNotRegex(text.split("The form of a source entry")[0], r"scripts/\w+\.py")
        form = text.split("The form of a source entry")[1].split("The rules:")[0]
        self.assertNotRegex(form, r"scripts/\w+\.py")  # the form sends nobody to a file of the system
        for system in setup.fetch_ats.ATS:
            self.assertIn(system, form)
        for state in sources.STATES:
            self.assertIn(f"{state}:", form)
        for field in ("company", "location", "posted", "deadline", "text", "countries", "newest_first", "max_pages", "first", "step",
                      "pause", "max_ads", "split", "range"):
            self.assertIn(f'"{field}"', form)
        for part in ("How the test judges an ad", "region.PACK.closed_words", "region.PACK.city_names", "profile.targets.title_words",
                     "opens 5 pages at most", "At least 3 sources work", "exit 3", "Open no file of scripts/"):
            self.assertIn(part, form)


class Start(Case):
    def test_a_run_with_no_named_country_takes_the_country_of_the_person_when_the_pack_covers_it(self):
        for listed, country in ((["AT", "DE"], "DE"), (["AT", "CH"], "AT")):
            settings.set(f"region.{PACK}.countries", json.dumps(listed))
            settings.clear(f"sources.{PACK}.run")
            self.assertEqual(setup.start(PACK, today=TODAY)["country"], country, listed)

    def test_the_command_runs_from_a_profile_written_by_hand(self):
        done = self.run_tool("start")
        self.assertEqual(done.returncode, 0, done.stderr)
        answer = json.loads(done.stdout)
        self.assertEqual((answer["pack"], answer["country"], answer["run"], answer["left"]), (PACK, "DE", "new", 20))
        self.assertEqual(settings.get(f"region.{PACK}.countries"), ["DE"])
        first = self.saved()  # the command reads the real folder of the readers: only what is on by default is there
        self.assertEqual(len(first), len(answer["on by default"]))
        for one in first:
            self.assertTrue(sources.restricted(one["address"]))
            self.assertEqual(sources.shown(one["status"][one["reader"]], datetime.date.fromisoformat(one["status"][one["reader"]]["read"])),
                             "forbidden, on by default")
        self.assertEqual(self.run_tool("add", PACK, json.dumps(entry())).returncode, 0)
        self.assertEqual(sources.problems(self.saved()), [])
        self.assertEqual([line for line in settings.check() if PACK in line], [])  # the two files of the pack

    def test_a_command_before_start_is_refused(self):
        done = self.run_tool("add", PACK, json.dumps(entry()))
        self.assertEqual(done.returncode, 1)
        self.assertIn("no run is open", done.stderr)


class Add(Case):
    def test_a_quote_that_permits_nothing_or_needs_a_consent_is_never_allowed(self):
        setup.start(today=TODAY)
        for quote in ("Die Inhalte sind geschützt. (The terms name no automated reading.)",
                      "Das Auslesen ist nur mit unserer Zustimmung gestattet.", "You may copy the ads only with our written consent.",
                      "E' vietato copiare gli annunci se non dietro autorizzazione scritta."):
            one = entry("http://board-consent/jobs")
            one["status"]["pages"]["quote"] = quote
            with self.assertRaisesRegex(setup.SetupError, "The state is unclear"):
                setup.add(PACK, one)
            one["status"]["pages"]["state"] = "unclear"
            setup.add(PACK, one)  # it is saved, and on by default
            self.assertTrue(sources.on(self.saved()[-1]["status"]["pages"]))
        one["status"]["pages"] = {**entry()["status"]["pages"], "quote": "You may use the ads, and no permission must be asked for."}
        setup.add(PACK, one)

    def test_no_shipped_source_is_allowed_with_a_quote_that_permits_nothing(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "regions"))):
            path = os.path.join(ROOT, "regions", name, "sources.json")
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    found = [(source["address"], reader) for source in json.load(f)["sources"] for reader, status in source["status"].items()
                             if status["state"] == "allowed" and setup.NO_PERMISSION.search(status["quote"])]
                self.assertEqual(found, [], name)

    def setUp(self):
        super().setUp()
        setup.start(today=TODAY)

    def test_an_entry_with_a_problem_is_not_saved_and_not_counted(self):
        bad = entry()
        del bad["status"]["pages"]["quote"]
        with self.assertRaises(setup.SetupError) as error:
            setup.add(PACK, bad)
        self.assertIn("status.pages.quote", str(error.exception))
        self.assertEqual((self.saved(), self.run_value("checked")), ([], "0"))

    def test_one_of_the_five_sources_gets_no_entry(self):
        with self.assertRaises(setup.SetupError):
            setup.add(PACK, entry("http://jobs.glassdoor/list"))
        self.assertEqual(self.saved(), [])

    def test_add_switches_each_found_source_on_by_default_and_keeps_the_switch_of_the_user(self):
        """Each source that setup finds is read. The state stays as the terms say, and the user can switch it off."""
        switched = entry(state="unclear")
        switched["status"]["pages"]["switched_on"] = True
        with self.assertRaises(setup.SetupError):  # the entry of an agent holds no switch: setup writes it
            setup.add(PACK, switched)
        for state in ("unclear", "forbidden"):
            setup.add(PACK, entry(state=state))
            status = self.saved()[0]["status"]["pages"]
            self.assertEqual((status["state"], status["switched_on"], status["by_default"]), (state, True, True))
            self.assertEqual(sources.shown(status, TODAY), state + ", on by default")
            self.assertFalse(sources.allowed_access(status))  # on by default is never "allowed"
            self.assertTrue(sources.may_open(self.saved(), BOARD, "pages"))
        items = self.saved()
        sources.switch(items[0], "pages", False)
        settings.set(f"sources.{PACK}.sources", items)
        setup.add(PACK, entry(state="forbidden", name="Board one"))
        self.assertEqual(self.saved()[0]["status"]["pages"]["switched_on"], False)  # the "off" of the user stays
        self.assertNotIn("by_default", self.saved()[0]["status"]["pages"])
        self.assertFalse(sources.may_open(self.saved(), BOARD, "pages"))
        setup.add(PACK, entry(state="allowed"))  # new terms: the "off" of the user stays
        self.assertFalse(sources.may_open(self.saved(), BOARD, "pages"))
        setup.switch(PACK, BOARD, True)
        for state in ("allowed", "blocked"):  # allowed is on with no switch, and blocked has none
            setup.add(PACK, entry(state=state))
            self.assertNotIn("switched_on", self.saved()[0]["status"]["pages"])
        self.assertEqual(len(self.saved()), 1)

    def test_one_switch_of_the_user_switches_each_saved_list_of_the_site_off(self):
        one = entry(BOARD, "browser", "unclear", name="Board one")
        one["status"]["browser"].update(switched_on=True, by_default=True)
        one["status"]["pages"] = dict(one["status"]["browser"])
        second = entry("http://www.board-one/feed.xml", "api", "unclear")  # the same site: a second list with no name
        employers = [entry(f"http://ats-one/{name}", "api", name=name, ats="ats-one") for name in ("First", "Second")]
        setup._save(PACK, [one, second, *employers])
        settings.set(f"sources.{PACK}.run.state", "ended")
        setup.start(today=TODAY)
        self.assertFalse(sources.off(self.saved(), BOARD))
        setup.switch(PACK, BOARD, False)
        self.assertTrue(sources.off(self.saved(), BOARD))
        self.assertFalse(sources.page_open(self.saved(), "http://board-one/job/1"))
        settings.set(f"sources.{PACK}.run.state", "ended")
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])  # a new run writes no switch for it
        self.assertTrue(sources.off(self.saved(), BOARD))
        setup.switch(PACK, "http://ats-one/First", False)  # two employers on one host are two sources
        self.assertEqual([sources.on(s["status"]["api"]) for s in self.saved()[2:]], [False, True])
        setup.switch(PACK, BOARD, True)
        self.assertEqual([sources.on(s) for one in self.saved()[:2] for s in one["status"].values()], [True, True, True])
        setup.switch(PACK, BOARD, False)
        setup.add(PACK, entry("http://board-one/more", state="unclear"))  # a new list of a site that is off is off too
        self.assertTrue(sources.off(self.saved(), BOARD))

    def test_a_new_run_switches_on_each_saved_source_that_has_no_switch_yet(self):
        """A source that the pack of the user brought, or that an earlier run saved with no switch."""
        setup.end(PACK, TODAY)
        own = entry(state="unclear")
        other = entry("http://board-two/jobs", state="forbidden")
        other["status"]["api"] = dict(other["status"]["pages"])  # a status of another reader type: not changed
        off = entry("http://board-three/jobs", state="unclear")
        off["status"]["pages"]["switched_on"] = False
        settings.set(f"sources.{PACK}.sources", [own, other, off, entry("http://board-four/jobs", state="blocked")])
        with mock.patch.object(setup, "optional", lambda pack: {}), mock.patch.object(setup, "_shipped", lambda pack: []):
            done = setup.start(PACK, today=TODAY)
        self.assertEqual(done["on by default"], ["board-one (pages)", "board-two (pages)"])
        shown = [sources.shown(one["status"]["pages"], TODAY) for one in self.saved()]
        self.assertEqual(shown, ["unclear, on by default", "forbidden, on by default", "unclear", "blocked"])
        self.assertNotIn("switched_on", self.saved()[1]["status"]["api"])

    def test_add_writes_no_test_field_and_keeps_a_saved_test(self):
        setup.add(PACK, entry(tested="2030-06-01", ads=9, test={"state": "works"}))
        self.assertNotIn("test", self.saved()[0])
        items = self.saved()
        items[0].update(tested="2030-06-02", ads=7)
        settings.set(f"sources.{PACK}.sources", items)
        setup.add(PACK, entry())
        self.assertEqual(self.saved()[0]["ads"], 7)

    def test_a_new_number_of_ads_keeps_the_test_of_a_site_and_another_way_to_read_it_does_not(self):
        page = {"kind": "list", "link": "/job/"}
        setup.add(PACK, entry(page=page))
        items = self.saved()
        items[0].update(tested="2030-06-02", ads=7, test={"state": "works"})
        settings.set(f"sources.{PACK}.sources", items)
        for number in (10, 25):
            setup.add(PACK, entry(page={**page, "max_ads": number}))
            self.assertEqual((self.saved()[0]["page"]["max_ads"], self.saved()[0]["test"]), (number, {"state": "works"}))
        setup.add(PACK, entry(page=page))
        self.assertEqual(self.saved()[0]["test"], {"state": "works"})
        setup.add(PACK, entry(page={**page, "link": "/jobs/"}))
        self.assertNotIn("test", self.saved()[0])


class Limits(Case):
    def setUp(self):
        super().setUp()
        setup.start(today=TODAY)

    def test_the_run_stops_at_the_limit_of_candidates(self):
        settings.set("computer.loops.source_candidates", 2)
        for number in range(2):
            setup.add(PACK, entry("http://board-%d/jobs" % number))
        done = self.run_tool("add", PACK, json.dumps(entry("http://board-9/jobs")))
        self.assertEqual(done.returncode, setup.STOP)
        self.assertIn("save and stop", done.stderr)
        self.assertEqual(len(self.saved()), 2)
        self.assertEqual(setup.start()["left"], 0)

    def test_the_run_stops_at_the_token_limit(self):
        settings.set("profile.limits.agents_week_tokens", 1000)
        self.assertEqual(setup.tokens(PACK, "400"), 400)
        setup.add(PACK, entry())
        done = self.run_tool("tokens", PACK, "600")
        self.assertEqual(done.returncode, setup.STOP)
        with self.assertRaises(setup.Stop):
            setup.add(PACK, entry("http://board-9/jobs"))
        self.assertEqual(len(self.saved()), 1)


class ForcedStop(Case):
    def test_a_new_start_goes_on_with_no_lost_source(self):
        default = len(json.loads(self.run_tool("start").stdout)["on by default"])  # from the real folder of the readers
        for number in range(2):
            self.assertEqual(self.run_tool("add", PACK, json.dumps(entry("http://board-%d/jobs" % number))).returncode, 0)
        self.run_tool("tokens", PACK, "5000")
        answer = json.loads(self.run_tool("start").stdout)  # the session ended with no warning: a new one starts
        self.assertEqual((answer["run"], answer["checked"], answer["left"], answer["tokens"]), ("continued", 2, 18, 5000))
        self.assertEqual(answer["on by default"], [])  # written one time, at the begin of the run
        self.assertEqual([kept["address"] for kept in answer["kept"]][default:], ["http://board-0/jobs", "http://board-1/jobs"])
        self.run_tool("add", PACK, json.dumps(entry("http://board-2/jobs")))
        self.assertEqual(len(self.saved()), default + 3)
        self.assertEqual(self.run_value("checked"), "3")

    def test_a_stop_in_the_middle_of_a_save_keeps_the_file_before(self):
        setup.start(today=TODAY)
        setup.add(PACK, entry())
        with mock.patch("os.replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                setup.add(PACK, entry("http://board-2/jobs"))
        self.assertEqual([s["address"] for s in sources.load(PACK)], [BOARD])
        self.assertEqual(setup.start()["checked"], 1)

    def test_a_run_that_ended_is_followed_by_a_new_run(self):
        setup.start(today=TODAY)
        setup.add(PACK, entry())
        setup.end(PACK, TODAY)
        answer = setup.start(today=TODAY)
        self.assertEqual((answer["run"], answer["checked"], len(answer["kept"])), ("new", 0, 1))


class Log(Case):
    def setUp(self):
        super().setUp()
        setup.start(today=TODAY)

    def get(self, url):
        if url.endswith("/robots.txt"):
            return 200, b"User-agent: *\nDisallow: /private/\n"
        return 200, b"a page"

    def test_the_log_lists_each_address_with_its_robots_result(self):
        self.assertTrue(setup.may(PACK, "browser", "http://board-one/jobs?page=3", self.get))
        self.assertFalse(setup.may(PACK, "browser", "http://board-one/private/list", self.get))
        lines, bad = setup.log(PACK)
        self.assertEqual([(line["address"], line["robots"]) for line in lines], [
            ("http://board-one/robots.txt", "robots.txt was asked"),
            ("http://board-one/jobs?page", "permitted"),
            ("http://board-one/private/list", "forbidden: not opened"),
        ])
        self.assertEqual(bad, 0)
        done = self.run_tool("log", PACK)
        self.assertEqual(done.returncode, 0)
        self.assertIn("http://board-one/jobs?page\tpermitted", done.stdout)

    def test_the_readers_of_the_system_write_the_same_log(self):
        setup._log(PACK)
        self.assertEqual(robots.fetch("http://feed-one/jobs.json", get=self.get), b"a page")
        self.assertEqual([line["address"] for line in setup.log(PACK)[0]],
                         ["http://feed-one/robots.txt", "http://feed-one/jobs.json"])

    def test_the_log_holds_no_key_and_no_search_word(self):
        setup._log(PACK)
        robots.permitted("http://user:secret@feed-one/search?app_key=secret&what=nurse", get=self.get)
        text = "".join(line["address"] for line in setup.log(PACK)[0])
        self.assertNotIn("secret", text)
        self.assertNotIn("nurse", text)
        self.assertIn("http://feed-one/search?app_key&what", text)

    def test_a_new_run_begins_with_an_empty_log(self):
        setup._log(PACK)
        robots._log("http://board-one/jobs", "permitted")
        setup.end(PACK, TODAY)
        setup.start(today=TODAY)
        self.assertEqual(setup.log(PACK), ([], 0))

    def test_the_log_of_the_run_before_is_kept_and_the_command_shows_it_on_request(self):
        setup._log(PACK)
        robots._log("http://board-one/jobs", "permitted")
        setup.end(PACK, TODAY)
        setup.start(today=TODAY)
        robots._log("http://board-two/jobs", "permitted")
        setup.end(PACK, TODAY)
        setup.start(today=TODAY)
        self.assertEqual([line["address"] for line in setup.log(PACK, earlier=True)[0]],
                         ["http://board-one/jobs", "http://board-two/jobs"])
        done = self.run_tool("log", PACK, "--all")
        self.assertEqual((done.returncode, done.stdout.count("\tpermitted")), (0, 2))
        self.assertEqual(self.run_tool("log", PACK).stdout, "")

    def test_the_tokens_of_the_last_part_are_added_after_the_end_of_the_run(self):
        setup.tokens(PACK, "400")
        setup.end(PACK, TODAY)
        done = self.run_tool("tokens", PACK, "600")
        self.assertEqual((done.returncode, self.run_value("tokens"), self.run_value("state")), (0, "1000", "ended"), done.stderr)
        self.assertEqual(self.run_tool("log", PACK).returncode, 0)  # no new run was needed: the log is the one of this run

    def test_a_source_with_the_switch_is_logged_as_covered(self):
        setup._log(PACK)
        self.assertTrue(robots.permitted("http://board-one/jobs", True, self.get))
        self.assertEqual(setup.log(PACK)[0][0]["robots"], "covered: robots.txt is not asked")

    def test_no_request_and_no_line_for_one_of_the_five_sources(self):
        asked = []
        self.assertFalse(setup.may(PACK, "browser", "http://www.linkedin/jobs", lambda url: asked.append(url)))
        self.assertEqual((asked, setup.log(PACK)), ([], ([], 0)))

    def test_the_log_command_fails_on_a_line_of_one_of_the_five_sources(self):
        setup._log(PACK)
        robots._log("http://de.indeed/jobs", "permitted")
        done = self.run_tool("log", PACK)
        self.assertEqual(done.returncode, 1)
        self.assertIn("1 line(s)", done.stderr)

    def test_no_log_without_the_variable(self):
        os.environ.pop(robots.LOG, None)
        self.assertTrue(robots.permitted("http://board-one/jobs", get=self.get))
        self.assertEqual(setup.log(PACK), ([], 0))

    def tearDown(self):
        os.environ.pop(robots.LOG, None)


class Test(Case):
    def setUp(self):
        super().setUp()
        setup.start(today=TODAY)
        self.addCleanup(os.environ.pop, robots.LOG, None)

    def test_read_and_test_save_the_test_and_the_state(self):
        setup.add(PACK, feed(local=True))
        setup.add(PACK, entry())
        readers, seen = reader()
        status, found = setup.read_source(PACK, FEED, readers)
        self.assertEqual((status["status"], len(found)), ("ok", 6))
        self.assertEqual([("feed" in s, "page" in s) for s in seen[0]], [(True, False), (False, False)])
        check = pages()
        result, state = setup.test_source(PACK, FEED, {1, 2, 3, 4, 5, 6}, {1, 2, 3, 4, 5, 6}, check=check, today=TODAY)
        self.assertEqual((result["state"], state), ("works", "limited"))
        source = self.saved()[0]
        self.assertEqual((source["tested"], source["ads"], source["test"]["own_titles"]), ("2030-06-30", 6, True))
        self.assertEqual(settings.get(f"sources.{PACK}.state.state"), "limited")
        self.assertEqual(sources.problems(self.saved()), [])
        self.assertEqual(check.asked, [])  # an item with the full text is not opened

    def test_a_source_with_ads_in_a_script_that_is_off_gets_no_test(self):
        setup.add(PACK, feed(local=True))
        settings.set("profile.scripts_off", "LATIN")  # the ads of the stand-in reader are in Latin letters
        with self.assertRaises(setup.SetupError) as error:
            setup.read_source(PACK, FEED, reader()[0])
        self.assertIn("no test for this source", str(error.exception))
        with self.assertRaises(setup.SetupError):
            setup.test_source(PACK, FEED, {1}, {1}, check=pages(), today=TODAY)  # no read was kept for a test

    def test_fetch_makes_no_request_to_one_of_the_five_sources(self):
        asked = []
        check = job_fetch.make_check([], get=lambda url: asked.append(url), resolve=lambda *a: [(0, 0, 0, "", ("1.1.1.1", 0))])
        for url in ("http://www.linkedin/legal", "http://de.indeed/robots.txt"):
            with self.assertRaises(PermissionError):
                setup.fetch(PACK, url, True, check)
        self.assertEqual((asked, setup.log(PACK)[0]), ([], []))

    def test_one_read_serves_one_test(self):
        setup.add(PACK, feed())
        setup.read_source(PACK, FEED, reader()[0])
        setup.test_source(PACK, FEED, {1}, {1}, check=pages(), today=TODAY)
        with self.assertRaises(setup.SetupError):
            setup.test_source(PACK, FEED, {1}, {1}, check=pages(), today=TODAY)

    def test_a_block_in_a_test_sets_the_status_to_blocked(self):
        setup.add(PACK, entry(page={"kind": "list", "link": "x"}))
        jobs = [dict(ad, url="http://board-one/ad/%d" % n, jd="") for n, ad in enumerate(ads())]
        setup.read_source(PACK, BOARD, reader(jobs=jobs)[0])
        numbers = {1, 2, 3, 4, 5, 6}
        result, _ = setup.test_source(PACK, BOARD, numbers, numbers, check=pages(error=job_fetch.Blocked("refused")), today=TODAY)
        self.assertEqual(result["state"], "fails")
        self.assertEqual(self.saved()[0]["status"]["pages"]["state"], "blocked")

    def test_an_ad_with_no_mark_does_not_count(self):
        setup.add(PACK, feed())
        setup.read_source(PACK, FEED, reader()[0])
        result, _ = setup.test_source(PACK, FEED, {1, 2}, {3, 4, 5, 6}, check=pages(), today=TODAY)
        self.assertEqual((result["state"], result["ads"]), ("fails", 0))

    def test_a_test_needs_the_ads_of_this_source(self):
        setup.add(PACK, feed())
        with self.assertRaises(setup.SetupError):
            setup.test_source(PACK, FEED, check=pages(), today=TODAY)

    def test_a_website_with_a_search_by_word_needs_a_link_of_the_site_and_an_interface_for_programs_needs_none(self):
        address = "http://board-one/search?q={q}"
        setup.add(PACK, entry(address, page={"kind": "list", "link": "x"}))
        setup.read_source(PACK, address, reader()[0])
        with self.assertRaisesRegex(setup.SetupError, "--links-page URL"):
            setup.test_source(PACK, address, {1}, {1}, check=pages(), today=TODAY)
        for text, state in (("See [cooks](http://board-one/search?q=cook) and http://board-one/about", "works"),
                            ("no link of the search here", "fails")):
            setup.read_source(PACK, address, reader()[0])
            result, _ = setup.test_source(PACK, address, {1}, {1}, "http://board-one/start/" + state, check=pages(text), today=TODAY)
            self.assertEqual(result["state"], state)
        setup.add(PACK, feed("http://feed-one/search?q={q}"))
        setup.read_source(PACK, "http://feed-one/search?q={q}", reader()[0])
        result, _ = setup.test_source(PACK, "http://feed-one/search?q={q}", {1}, {1}, check=pages(), today=TODAY)
        self.assertEqual(result["state"], "works")

    def test_a_website_with_the_search_word_in_the_path_passes_with_a_link_of_the_site(self):
        address = "http://board-one/jobs/{q}"
        setup.add(PACK, entry(address, page={"kind": "list", "link": "x"}))
        for text, state in (("See [cooks](http://board-one/jobs/cook)", "works"), ("See http://board-one/about", "fails")):
            setup.read_source(PACK, address, reader()[0])
            result, _ = setup.test_source(PACK, address, {1}, {1}, "http://board-one/start/" + state, check=pages(text), today=TODAY)
            self.assertEqual(result["state"], state, result["why"])

    def test_with_no_numbers_the_filter_of_the_search_judges_the_ads(self):
        setup.add(PACK, feed())
        settings.set("profile.targets.titles", ["Nurse"])
        jobs = [dict(one, title=title, url="http://feed-one/ad/%d" % n)
                for n, (one, title) in enumerate(zip(ads(), ("Nurse (m/w/d)", "Cook", "Head nurse")))]
        setup.read_source(PACK, FEED, reader(jobs=jobs)[0])
        with mock.patch.object(setup.job_flags, "foreign", lambda place: False):
            result, _ = setup.test_source(PACK, FEED, check=pages(), today=TODAY)
        self.assertEqual((result["state"], result["ads"]), ("works", 2))

    def warehouse(self, *jobs, places=("Musterstadt", "remote"), text="The full text.", **more):
        """A user who wants to lead a warehouse in one town, and no job of level 0: the result of one test of the filter."""
        setup.add(PACK, feed(**more))
        settings.set("profile.targets.titles", ["Lagerleiter"])
        settings.set("profile.targets.title_words", ["Lager"])
        settings.set("profile.targets.levels", [{"level": 0, "words": ["Fachkraft", "Mitarbeiter"]}, {"level": 2, "words": ["Leiter"]}])
        settings.set(setup.job_levels.EXCLUDED, [0])
        settings.set("profile.places", list(places))
        found = [dict(one, title=title, location=place, jd=text, url="http://feed-one/ad/%d" % n)
                 for n, (one, (title, place)) in enumerate(zip(ads(), jobs))]
        setup.read_source(PACK, FEED, reader(jobs=found)[0])
        return setup.test_source(PACK, FEED, check=pages(), today=TODAY)[0]

    def test_the_filter_uses_the_places_and_the_excluded_levels_of_the_user(self):
        # a lead role in another town, and two roles of an excluded level in the town of the user: no ad that the search keeps
        result = self.warehouse(("Lagerleiter", "Nordhausen"), ("Lagermitarbeiter", "Musterstadt"),
                                ("Fachkraft für Lagerlogistik", "Musterstadt"))
        self.assertEqual((result["state"], result["ads"]), ("fails", 0))
        self.assertEqual(result["why"], "it gave 3 ads, none for your titles and places. Of these: 1 for your titles, 2 in your region, none with both")
        self.assertNotEqual(source_works.region_state(self.saved()), "ready")

    def test_the_filter_knows_the_forms_of_a_level_word_and_a_wanted_title_wins(self):
        for name, value in (("title_words", ["Lager", "Magazzin"]), ("titles", ["Lagerleiter", "Fachkraft Lager"]), ("excluded_levels", [0]),
                            ("levels", [{"level": 0, "words": ["magazziniere", "Fachkraft"]}])):
            settings.set(f"profile.targets.{name}", value)
        for title, fits in (("Magazzinieri notturni", False), ("Fachkräfte Umschlag Lager", False), ("Fachkräfte Lager", True), ("Lagerleiter", True)):
            self.assertEqual(setup._for_title({"title": title}), fits, title)

    def test_the_cause_says_if_the_site_gave_no_ad_or_ads_of_other_jobs_only(self):
        """The reader of a feed drops the ads with other titles before the test sees them."""
        setup.add(PACK, feed())
        settings.set(f"region.{PACK}.country_names", ["Germany"])
        for rows, why in (([], "it gave no ad"), ([{"title": f"Cook {n}", "url": f"http://feed-one/ad/{n}"} for n in range(4)],
                                                  "it gave 4 ads, none for your titles and places")):
            setup.read_source(PACK, FEED, {"feed": lambda pack, items, rows=rows: setup.job_sources.read(
                items, titles=["Nurse"], get=lambda url: (200, json.dumps(rows).encode()))})
            result = setup.test_source(PACK, FEED, check=pages(), today=TODAY)[0]
            self.assertEqual((result["state"], result["why"]), ("fails", why))

    def test_a_reader_that_is_off_in_the_system_is_not_asked_and_is_not_on_the_list_of_the_sites_that_are_read(self):
        address = "http://leads-one/search"
        setup.add(PACK, entry(address, "api", name="Leads one", feed={"kind": "adzuna"}))
        self.assertIn("reads: 0.", source_works.count_line(self.saved()))  # also before the test
        setup.read_source(PACK, address)
        result = setup.test_source(PACK, address, check=pages(), today=TODAY)[0]
        self.assertEqual(result["state"], "fails")
        self.assertRegex(result["why"], "^it was not asked: this reader is built and not tested")
        self.assertEqual([one["name"] for one in setup.screen(PACK)["off"]], ["Leads one"])
        self.assertIn("reads: 0. Passed their test: 0. Did not pass: 0.", source_works.count_line(self.saved()))

    def test_the_filter_keeps_an_ad_in_a_place_of_the_user_or_with_remote_work(self):
        for place in ("Musterstadt", "12345 Musterstadt, Germany", "Remote"):
            with self.subTest(place=place):
                self.assertEqual(self.warehouse(("Lagerleiter", place))["state"], "works")
        # a whole country: each town of it is in the region
        self.assertEqual(self.warehouse(("Lagerleiter", "Nordhausen"), places=["Germany"])["state"], "works")

    def test_a_town_fits_with_its_local_name_and_with_the_name_of_the_user_in_both_directions(self):
        for names in ({"Vienna": "Wien"}, {"Wien": "Vienna"}):
            settings.clear(f"region.{PACK}.city_names")
            for other, name in names.items():
                settings.set(f"region.{PACK}.city_names.{other}", name)
            setup.job_flags.job_state._WORDS.clear()
            for places in (["Vienna"], ["Wien"], ["Vienna", "Wien", "remote"]):
                settings.set("profile.places", places)
                for place, fits in (("1100 Wien", True), ("1010 Vienna, Austria", True), ("Wien", True), ("4020 Linz", False)):
                    self.assertEqual(not setup.job_flags.not_a_place_of_the_user(place), fits, (names, places, place))

    def test_an_ad_with_no_place_is_in_the_region_only_when_its_text_names_a_place_of_the_user(self):
        result = self.warehouse(("Lagerleiter", ""), ("Lagerleiter", None))
        self.assertEqual((result["state"], result["why"]),
                         ("fails", "it gave 2 ads, none for your titles and places. Of these: 2 for your titles, 0 in your region, none with both"))
        self.assertEqual(self.warehouse(("Lagerleiter", ""), text="Unser Lager ist in Musterstadt.")["state"], "works")
        self.assertEqual(self.warehouse(("Lagerleiter", ""), text="You work fully remote.")["state"], "works")

    def test_an_ad_of_a_search_for_a_town_of_the_user_fits_also_with_the_name_of_a_town_beside_it(self):
        jobs = (("Lagerleiter", "Nordhausen"), ("Lagerleiter", ""), ("Lagerleiter", "Paris, France"))
        self.assertEqual(self.warehouse(*jobs)["state"], "fails")  # the source has no search for a town
        town = {"place_address": FEED + "?where={place}"}
        result = self.warehouse(*jobs, **town)
        self.assertEqual((result["state"], result["ads"]), ("works", 2))  # the ad in another country stays out
        self.assertEqual(self.warehouse(jobs[1], places=["Germany"], **town)["state"], "fails")  # a whole country: no town was asked

    def test_a_page_is_kept_for_the_run_and_a_second_look_makes_no_request(self):
        url, check = "http://board-one/terms", pages("the terms")
        for _ in range(2):
            self.assertEqual(setup.fetch(PACK, url, check=check), (200, "the terms"))
        self.assertEqual(check.asked, [url])
        self.assertEqual(setup.fetch(PACK, url, True, check), (200, "the terms"))  # the plain text is another page
        self.assertEqual(len(check.asked), 2)
        for error in (OSError("no answer"), PermissionError("no")):  # what gave no page is asked again
            with self.assertRaises(OSError):
                setup.fetch(PACK, url + "/2", check=pages(error=error))
        self.assertEqual(setup.fetch(PACK, url + "/2", check=pages("later")), (200, "later"))
        fault = lambda url: (503, "")  # noqa: E731
        fault.read = None
        self.assertEqual(setup.fetch(PACK, url + "/3", True, fault), (503, ""))
        self.assertEqual(setup.fetch(PACK, url + "/3", True, pages("now")), (200, "now"))
        setup.end(PACK, TODAY)
        setup.start(today=TODAY)
        setup.fetch(PACK, url, check=check)
        self.assertEqual(len(check.asked), 3)  # a new run asks again

    def test_the_command_for_all_sources_prints_the_time_of_each_site(self):
        out = io.StringIO()
        with mock.patch.object(setup, "test_all", lambda pack: iter([("One", "works", ""), ("Two", "fails", "it gave no ad")])), \
                mock.patch.object(setup.time, "monotonic", side_effect=[10.0, 12.2, 96.2]), contextlib.redirect_stdout(out):
            self.assertEqual(setup.main(["test", PACK]), 0)
        self.assertEqual(out.getvalue().splitlines()[:2], ["works: One (2 s)", "fails: Two (84 s): it gave no ad"])

    def test_an_employer_of_the_pack_that_does_not_fit_the_direction_of_the_user_is_not_tested(self):
        board = {**entry("http://clinic-one/xml", "api", name="Clinic One"), "ats": "personio"}
        setup.add(PACK, board)
        setup.add(PACK, feed())
        read = mock.Mock(side_effect=setup.SetupError("read"))
        with mock.patch.object(setup, "_shipped", lambda pack: [{**board, "field": "animal clinics"}, feed()] if pack == PACK else []):
            self.assertEqual(setup.fit(PACK), [("Clinic One", "http://clinic-one/xml", "animal clinics", True)])
            self.assertEqual(setup.fit(PACK, "http://clinic-one/xml", False)[0][3], False)
            with self.assertRaises(setup.SetupError):  # a job site has no field: it is always tested
                setup.fit(PACK, FEED, False)
            self.assertEqual(sources.problems(self.saved()), [])
            self.assertEqual([(name, state) for name, state, _ in setup.test_all(PACK, TODAY, read)],
                             [("Clinic One", "not tested"), ("Feed one", "no test")])
            self.assertEqual(read.call_count, 1)
            self.assertTrue(sources.on(self.saved()[0]["status"]["api"]))  # it stays on
            settings.set("profile.targets.titles", ["Vet"])  # another direction: the answer holds no longer
            self.assertEqual((setup.fit(PACK)[0][3], len(list(setup.test_all(PACK, TODAY, read))), read.call_count), (True, 2, 3))
            setup.fit(PACK, "http://clinic-one/xml", False)
            self.assertEqual(setup.fit(PACK, "http://clinic-one/xml", True)[0][3], True)

    def test_the_plain_fetch_prints_the_text_and_says_when_the_answer_is_empty(self):
        for body, shown in (("User-agent: *\nDisallow: /search", "status 200\nUser-agent: *\nDisallow: /search\n"),
                            ("", "status 200\nthe answer has no text: the file is empty\n"),
                            (" \n", "status 200\nthe answer has no text: the file is empty\n")):
            out = io.StringIO()
            with mock.patch.object(setup, "fetch", return_value=(200, body)), contextlib.redirect_stdout(out):
                self.assertEqual(setup.main(["fetch", PACK, "http://board-one/robots.txt", "--plain"]), 0)
            self.assertEqual(out.getvalue(), shown)

    def test_a_test_by_hand_is_not_overwritten_by_the_command_for_all_sources(self):
        setup.add(PACK, feed())
        setup.read_source(PACK, FEED, reader()[0])
        setup.test_source(PACK, FEED, set(), set(), check=pages(), today=TODAY)  # a person judged: no ad fits
        read = mock.Mock(side_effect=AssertionError("a source with a test by hand is not read again"))
        found = list(setup.test_all(PACK, TODAY, read))
        self.assertEqual([(name, state) for name, state, _ in found], [("Feed one", "fails")])
        self.assertIn("judged by hand in this run: kept", found[0][2])
        self.assertEqual(self.saved()[0]["test"]["state"], "fails")
        self.assertEqual(sources.problems(self.saved()), [])
        setup.end(PACK, TODAY)
        setup.start(today=TODAY + datetime.timedelta(days=1))  # a new run tests the source again
        with mock.patch.object(setup.job_flags, "foreign", lambda place: False):
            found = list(setup.test_all(PACK, TODAY + datetime.timedelta(days=1), lambda pack, address, today: setup.read_source(pack, address, reader()[0], today),
                                        lambda pack, address, today: setup.test_source(pack, address, check=pages(), today=today)))
        self.assertEqual([state for _, state, _ in found], ["works"])

    def test_one_command_tests_each_source_that_is_on_and_says_why_one_did_not_pass(self):
        settings.set("profile.targets.titles", ["Nurse"])
        other = "http://feed-two/all.json"
        for one in (feed(), {**feed(other), "name": "Feed two"}, entry(),entry("http://board-two/jobs", "browser")):  # the last two have no reader
            setup.add(PACK, one)
        answers = {FEED: reader()[0], other: reader("failed", [])[0]}
        with mock.patch.object(setup.job_flags, "foreign", lambda place: False):
            found = list(setup.test_all(PACK, TODAY, lambda pack, address, today: setup.read_source(pack, address, answers[address], today),
                                        lambda pack, address, today: setup.test_source(pack, address, check=pages(), today=today)))
        self.assertEqual([state for _, state, _ in found], ["works", "fails"])
        self.assertRegex(found[1][2], r"^it was not read \(failed\): .+")
        answer = setup.end(PACK, TODAY)
        self.assertEqual((answer["count"], [why for _, why in answer["not passed"]]), (source_works.count_line(self.saved()), [found[1][2]]))

    def all_sources(self, asked):
        """The command for all sources, with stand-ins for the reader and for the pages. asked: gets each request."""
        check = pages("See [cooks](http://board-one/jobs/cook)")
        read = lambda pack, address, today: asked.append(address) or setup.read_source(pack, address, reader()[0], today)  # noqa: E731
        with mock.patch.object(setup.job_flags, "foreign", lambda place: False):
            found = [line[1:] for line in setup.test_all(PACK, TODAY, read, lambda pack, address, today: setup.test_source(
                pack, address, check=check, today=today))]
        asked.extend(url for url in check.asked if url.endswith("/start"))
        return found

    def test_the_wish_to_see_the_sites_first_is_kept_for_a_new_session_until_the_list_is_shown(self):
        self.assertEqual(setup.start(PACK, "DE", TODAY)["show the job sites first"], False)
        settings.set(setup.SHOW_FIRST, "yes")
        self.assertEqual([setup.start(PACK, "DE", TODAY)["show the job sites first"] for _ in range(2)], [True, True])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(setup.main(["screen", PACK]), 0)
        self.assertEqual(setup.start(PACK, "DE", TODAY)["show the job sites first"], False)
        with open(os.path.join(settings.ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            self.assertIn(f"python3 scripts/settings.py set {setup.SHOW_FIRST} yes", f.read())

    def test_the_number_of_ads_of_a_site_changes_with_one_command_and_its_test_stays(self):
        address = "http://board-one/jobs?q={q}&page={n}"
        entry = {name: value for name, value in feed(address).items() if name != "feed"}
        setup.add(PACK, {**entry, "page": {"kind": "list", "link": "x", "max_ads": 10}, "reader": "pages", "status": {"pages": entry["status"]["api"]}})
        items = self.saved()
        items[0].update(tested="2030-06-30", test={"state": "works", "why": ""})
        settings.set(f"sources.{PACK}.sources", items)
        setup.end(PACK, TODAY)  # it works with no open run
        done = lambda *args: subprocess.run([sys.executable, "-B", os.path.join(settings.ROOT, "scripts", "setup_sources.py"), "ads", PACK, *args],  # noqa: E731
                                            capture_output=True, text=True, stdin=subprocess.DEVNULL)
        for wrong in ("0", "-3", "2.5", "many", ""):
            answer = done(address, wrong)
            self.assertEqual((answer.returncode, self.saved()), (1, items), wrong)
            self.assertIn("a whole number above 0", answer.stderr)
        answer = done(address, "25")
        self.assertEqual((answer.returncode, answer.stdout.strip()), (0, "One read of Feed one opens up to 25 ads now, and it was 10. It reads up to 25 pages of the list, and it was 10. Its test stays."))
        self.assertEqual(self.saved(), [{**items[0], "page": {**items[0]["page"], "max_ads": 25, "max_pages": 25}}])
        self.assertIn("opens up to 5 ads now, and it was 25. Its test stays.", done(address, "5").stdout)
        self.assertEqual(self.saved()[0]["page"]["max_pages"], 25)
        self.assertEqual(done("http://nowhere/", "5").returncode, 1)

    def test_the_test_of_a_site_uses_the_page_that_its_read_opened(self):
        entry = {name: value for name, value in feed().items() if name != "feed"}
        setup.add(PACK, {**entry, "page": {"kind": "list", "link": "x"}, "reader": "pages", "status": {"pages": entry["status"]["api"]}})
        for page, state in (({"status": 200, "text": "Apply now"}, "works"), ({"status": 404, "text": ""}, "fails"),
                            ({"error": "OSError('down')"}, "fails"), (None, "works")):
            ad = {"title": "Nurse", "url": "http://board-one/ad/1", **({"page": page} if page else {})}
            setup.read_source(PACK, FEED, {"page": lambda pack, items, ad=ad: [{"source": "x", "status": "ok", "jobs": 1}, ad]}, TODAY)
            check = pages()
            self.assertEqual(setup.test_source(PACK, FEED, {1}, {1}, check=check, today=TODAY)[0]["state"], state, page)
            self.assertEqual(check.asked, [] if page else ["http://board-one/ad/1"])

    def test_the_command_for_all_sources_leaves_out_a_world_search_that_a_country_search_replaces(self):
        setup.add(PACK, feed())
        asked = []
        with mock.patch.object(setup.job_sources, "replaced", return_value={FEED}):
            self.assertEqual(self.all_sources(asked), [("not tested", setup.job_sources.REPLACED)])
        self.assertEqual(asked, [])

    def test_the_command_for_one_source_tests_a_world_search_that_the_user_names(self):
        setup.add(PACK, feed())
        read, seen = reader()
        with mock.patch.object(setup.job_sources, "replaced", return_value={FEED}), \
                mock.patch.object(setup.job_flags, "foreign", lambda place: False):
            setup.read_source(PACK, FEED, read, TODAY)
            self.assertEqual(setup.test_source(PACK, FEED, check=pages(), today=TODAY)[0]["state"], "works")
        self.assertEqual([len(items) for items in seen], [1])

    def test_the_command_for_all_sources_asks_no_source_a_second_time_on_the_same_day(self):
        settings.set("profile.targets.titles", ["Nurse"])
        setup.add(PACK, feed())
        asked = []
        self.assertEqual(self.all_sources(asked), [("works", "")])
        self.assertEqual(self.all_sources(asked), [("works", "tested today: kept")])
        setup.end(PACK, TODAY)
        setup.start(today=TODAY)  # a second run on the same day
        self.assertEqual(self.all_sources(asked), [("works", "tested today: kept")])
        self.assertEqual(asked, [FEED])
        self.assertEqual(sources.problems(self.saved()), [])
        settings.set("profile.targets.titles", ["Cook"])  # the test was for other titles
        items = self.saved()
        items[0]["reached"] = False  # a search gave its ads low scores, for the titles of before
        settings.set(f"sources.{PACK}.sources", items)
        self.assertEqual(self.all_sources(asked)[0][0], "fails")
        self.assertNotIn("reached", self.saved()[0])  # other titles: the test counts again
        setup.add(PACK, {**feed(), "feed": {"kind": "json", "link": "{link}", "title": "title"}})  # another way to read it
        self.assertEqual(self.all_sources(asked)[0][0], "fails")
        self.assertEqual(asked, [FEED] * 3)

    def test_the_test_of_a_source_reads_the_address_with_the_town_as_the_search_does(self):
        settings.set("profile.targets.titles", ["Nurse"])
        settings.set("profile.places", ["Musterstadt", "remote"])
        for field, module, one in (("page", setup.job_employer, entry("http://board-one/s?q={q}", page={"kind": "list", "link": "x"})),
                                   ("feed", setup.job_sources, feed("http://feed-one/s?q={q}"))):
            with mock.patch.object(module, "read") as read:
                setup.READERS[field](PACK, [one])
                self.assertEqual(read.call_args.kwargs["towns"], ["Musterstadt"], field)
        setup.add(PACK, feed())
        setup.read_source(PACK, FEED, reader()[0])
        setup.test_source(PACK, FEED, {1}, {1}, check=pages(), today=TODAY)
        setup.add(PACK, {**feed(), "place_address": FEED + "?where={place}"})  # read in another way: the old test says nothing
        self.assertNotIn("test", self.saved()[0])

    def test_the_links_page_of_a_source_is_saved_and_the_command_for_all_sources_takes_it(self):
        settings.set("profile.targets.titles", ["Nurse"])
        address, start, asked = "http://board-one/jobs/{q}", "http://board-one/start", []
        one = entry(address, name="Board one", page={"kind": "list", "link": "x"})
        setup.add(PACK, one)
        state, why = self.all_sources(asked)[0]  # with no links page the source gets no request
        self.assertEqual((state, asked), ("no test", []))
        self.assertIn('"links_page"', why)
        setup.add(PACK, {**one, "links_page": start})
        self.assertEqual(self.all_sources(asked), [("works", "")])
        self.assertEqual(asked, [address, start])
        setup.add(PACK, one)  # an entry with no links page keeps the saved one, and its test
        self.assertEqual((self.saved()[0]["links_page"], self.saved()[0]["test"]["state"]), (start, "works"))
        self.assertEqual(sources.problems(self.saved()), [])
        setup.read_source(PACK, address, reader()[0])  # the option of the test of one source saves the page too
        setup.test_source(PACK, address, {1}, {1}, "http://board-one/start?all=1", check=pages("http://board-one/jobs/cook"), today=TODAY)
        self.assertEqual(self.saved()[0]["links_page"], "http://board-one/start?all=1")

    def test_the_command_for_all_sources_prints_no_path_of_a_file_that_it_cannot_write(self):
        setup.add(PACK, feed())
        denied = PermissionError(13, "denied", os.path.join(self.my, "secret-name"))
        found = list(setup.test_all(PACK, TODAY, mock.Mock(side_effect=denied)))
        self.assertEqual([(state, why) for _, state, why in found], [("no test", "no permission for a file in the personal folder")])

    def test_a_form_or_no_reader_of_the_system_gives_needs_a_reader(self):
        setup.add(PACK, entry())
        setup.add(PACK, feed())
        check = pages()
        self.assertEqual(setup.test_source(PACK, BOARD, check=check, today=TODAY)[0]["state"], "needs a reader")
        self.assertEqual(setup.test_source(PACK, FEED, form=True, check=check, today=TODAY)[0]["state"], "needs a reader")
        self.assertEqual(check.asked, [])
        setup.add(PACK, entry("http://board-two/jobs", "browser"))
        with self.assertRaises(setup.SetupError):
            setup.test_source(PACK, "http://board-two/jobs", check=check, today=TODAY)
        answer = setup.end(PACK, TODAY)
        self.assertEqual(answer["state"], "by hand only")
        self.assertEqual(answer["sites to read yourself"], [[BOARD, "needs a reader"], [FEED, "needs a reader"]])

    def test_a_block_sets_the_status_and_stops_the_host_for_the_run(self):
        setup.add(PACK, feed())
        status, _ = setup.read_source(PACK, FEED, reader("blocked", [])[0], TODAY)
        self.assertEqual(status["status"], "blocked")
        self.assertEqual(self.saved()[0]["status"]["api"]["state"], "blocked")
        self.assertEqual(sources.problems(self.saved()), [])
        with self.assertRaises(setup.SetupError):
            setup.read_source(PACK, FEED, reader()[0])
        check = pages()
        with self.assertRaises(job_fetch.Blocked):
            setup.fetch(PACK, "http://feed-one/terms", check=check)
        self.assertFalse(setup.may(PACK, "browser", "http://feed-one/x", lambda url: self.fail("a request")))
        self.assertEqual(check.asked, [])
        self.assertEqual(setup.end(PACK, TODAY)["sites to read yourself"], [[FEED, "blocked"]])

    def test_a_failed_read_or_write_of_the_command_names_its_cause_with_no_value_of_the_user(self):
        cases = ((OSError(30, "Read-only", os.path.join(self.my, "logs", "secret-name")), "the personal folder is read-only for this program"),
                 (job_fetch.ReadError("this PDF holds pictures and no text"), "this PDF holds pictures and no text"))
        for error, words in cases:
            out = io.StringIO()
            with mock.patch.object(setup, "fetch", side_effect=error), mock.patch("sys.stderr", out):
                self.assertEqual(setup.main(["fetch", PACK, "http://board-one/terms"]), 1)
            self.assertEqual(out.getvalue(), f"setup_sources: not read or not written: {words}\n")

    def test_a_block_of_a_page_stops_the_host_for_the_next_command(self):
        check = pages(error=job_fetch.Blocked("refused"))
        with self.assertRaises(job_fetch.Blocked):
            setup.fetch(PACK, "http://board-one/terms", check=check)
        with self.assertRaises(job_fetch.Blocked):
            setup.fetch(PACK, "http://www.board-one/other", check=check)
        self.assertEqual(check.asked, ["http://board-one/terms"])
        self.assertEqual(setup.fetch(PACK, "http://board-two/terms", True, pages("the terms")), (200, "the terms"))


class Five(Case):
    """The rule of scripts/sources.py that setup needs: the five sources get no request."""

    def test_a_host_of_the_five_is_closed_with_no_source(self):
        for url in ("http://linkedin/jobs", "http://de.indeed/x", "http://www.glassdoor.board/x", "http://rest.arbeitsagentur/x",
                    "http://xing/jobs"):
            for name in sources.READERS:
                self.assertFalse(sources.may_open([], url, name), url)
        self.assertTrue(sources.may_open([], "http://boxing-jobs/x", "pages"))

    def test_the_switch_of_the_user_opens_exactly_that_host_and_reader(self):
        source = entry("http://xing/jobs", "browser", "forbidden")
        self.assertFalse(sources.may_open([source], "http://xing/jobs", "browser"))
        sources.switch(source, "browser", True)
        self.assertTrue(sources.may_open([source], "http://xing/jobs", "browser"))
        self.assertFalse(sources.may_open([source], "http://xing/jobs", "pages"))
        self.assertFalse(sources.may_open([source], "http://login.xing/jobs", "browser"))


class PackDefaults(Case):
    """The sources of the shared pack with the mark "default": a new run switches them on."""
    SITE = "http://portal-one/jobs"

    def shipped(self, *items):
        patch = mock.patch.object(setup, "_shipped", return_value=list(items))
        patch.start()
        self.addCleanup(patch.stop)

    def site(self, state="unclear", **more):
        one = entry(self.SITE, "browser", state, name="Portal one", default=True, **more)
        one["status"]["pages"] = dict(one["status"]["browser"])
        return one

    def test_a_new_run_adds_a_source_of_the_pack_that_the_file_of_the_user_does_not_hold(self):
        # the second and the third have no mark: a source that a newer pack brings is added too, and it is on
        self.shipped(self.site(), entry("http://board-nine/jobs"), entry("http://board-ten/jobs", state="unclear"),
                     entry("http://jobs.xing/list", "browser", "forbidden"))  # one of the five sites: its entry comes from its reader
        answer = setup.start(today=TODAY)
        self.assertEqual(answer["on by default"], ["Portal one (browser)", "board-nine (pages)", "board-ten (pages)"])
        saved, nine, ten = self.saved()
        self.assertEqual([sources.shown(one["status"]["pages"], TODAY) for one in (nine, ten)], ["allowed", "unclear, on by default"])
        items = self.saved()
        sources.switch(items[2], "pages", False)
        settings.set(f"sources.{PACK}.sources", items)
        setup.end(PACK, TODAY)
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])  # the next run adds nothing, and the "off" of the user stays
        self.assertEqual(self.saved()[2]["status"]["pages"]["switched_on"], False)
        self.assertEqual(sources.shown(self.saved()[2]["status"]["pages"], TODAY), "unclear")
        for reader in ("browser", "pages"):
            self.assertEqual(sources.shown(saved["status"][reader], TODAY), "unclear, on by default")
            self.assertTrue(sources.may_open(self.saved(), self.SITE, reader))
        self.assertEqual(sources.problems(self.saved()), [])
        self.assertEqual(setup.screen(PACK)["on"][0]["status"], "unclear, on by default")

    def test_a_feed_that_was_saved_before_its_service_closed_its_links_gets_the_link_and_the_mark_of_the_pack(self):
        new = feed()
        new["feed"] = {**new["feed"], "link": "{apply_url}", "by_hand": True}
        old = json.loads(json.dumps(new))
        old["feed"] = {**old["feed"], "link": "{url}", "max_pages": 3}
        del old["feed"]["by_hand"]
        setup.start(today=TODAY)
        settings.set(f"sources.{PACK}.sources", [old])
        setup.end(PACK, TODAY)
        self.shipped(new)
        self.assertEqual(setup.start(today=TODAY)["on by default"], ["Feed one (api)"])
        saved = self.saved()[0]["feed"]
        self.assertEqual((saved["link"], saved["by_hand"], saved["max_pages"]), ("{apply_url}", True, 3))
        setup.end(PACK, TODAY)
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])

    def test_a_user_who_wants_remote_work_gets_the_sources_of_the_remote_pack_with_no_research(self):
        remote = feed("http://remote-one/jobs.json", country="ZZ")
        patch = mock.patch.object(setup, "_shipped", lambda pack: [remote] if pack == setup.REMOTE_PACK else [])
        patch.start()
        self.addCleanup(patch.stop)
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])  # no place of the user is remote work
        setup.end(PACK, TODAY)
        settings.set("profile.places", ["Town", "Remote within the region"])
        self.assertEqual(setup.start(today=TODAY)["on by default"], ["Feed one (api)"])
        self.assertEqual([one["address"] for one in self.saved()], [remote["address"]])
        self.assertEqual(sources.problems(self.saved()), [])
        with self.assertRaisesRegex(setup.SetupError, "shared pack"):  # as a source of the pack of the country
            setup.remove(PACK, remote["address"])
        setup.end(PACK, TODAY)
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])  # one time: the next run adds nothing

    def test_a_copy_of_the_pack_gets_the_switch_and_keeps_its_state(self):
        settings.set(f"sources.{PACK}.sources", [self.site("forbidden")])  # the copy: the mark, and no switch
        self.shipped(self.site("forbidden"))
        self.assertFalse(sources.may_open(self.saved(), self.SITE, "browser"))
        self.assertEqual(setup.start(today=TODAY)["on by default"], ["Portal one (browser)"])
        (saved,) = self.saved()
        self.assertEqual(sources.shown(saved["status"]["browser"], TODAY), "forbidden, on by default")
        self.assertFalse(sources.allowed_access(saved["status"]["browser"]))

    def test_an_allowed_source_of_the_pack_gets_no_switch(self):
        self.shipped(self.site("allowed"))
        self.assertEqual(setup.start(today=TODAY)["on by default"], ["Portal one (browser)"])  # added to the file
        (saved,) = self.saved()
        self.assertEqual(saved["status"]["browser"], entry(self.SITE, "browser")["status"]["browser"])
        settings.set(f"sources.{PACK}.run.state", "ended")
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])

    def test_the_off_of_the_user_and_a_block_are_kept_in_the_next_run(self):
        self.shipped(self.site())
        setup.start(today=TODAY)
        self.assertEqual(setup.switch(PACK, self.SITE, False), "unclear")
        settings.set(f"sources.{PACK}.run.state", "ended")
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])
        self.assertFalse(sources.may_open(self.saved(), self.SITE, "browser"))
        blocked = self.site("blocked")
        del blocked["default"]
        settings.set(f"sources.{PACK}.sources", [blocked])
        settings.set(f"sources.{PACK}.run.state", "ended")
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])
        self.assertEqual(self.saved()[0]["status"]["browser"]["state"], "blocked")

    def test_a_saved_source_with_another_reader_type_gets_the_reader_type_of_the_pack(self):
        old = entry(self.SITE, "pages", "unclear", name="Portal one", tested="2030-06-01", ads=0, samples=[],
                    test={"state": "needs a reader", "list_only": False, "dates": [], "own_titles": False})
        settings.set(f"sources.{PACK}.sources", [old])
        self.shipped(self.site(note="An agent in a browser reads this site."))
        self.assertEqual(setup.start(today=TODAY)["on by default"], ["Portal one (browser)"])
        (saved,) = self.saved()
        self.assertEqual((saved["reader"], saved["note"]), ("browser", "An agent in a browser reads this site."))
        self.assertNotIn("test", saved)
        self.assertEqual(setup.group(saved), "on")
        self.assertEqual(sources.problems(self.saved()), [])


class Optional(Case):
    """The switches of the optional part. The folder of each test is a temporary one with
    invented data, so these tests pass when the real folder is deleted."""
    GUEST = "http://guest.linkedin/search"

    def setUp(self):
        super().setUp()
        setup.start(today=TODAY)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.part = os.path.join(folder.name, "part")
        real = settings.path
        patch = mock.patch.object(settings, "path", lambda name, pack=None: self.part if name == "restricted-sources" else real(name, pack))
        patch.start()
        self.addCleanup(patch.stop)

    def make_part(self, state="forbidden", **more):
        os.makedirs(os.path.join(self.part, "entries"))
        texts = {"format": 1, "state": "built, not tested live",
                 "sources": {"linkedin": {"name": "The first site", "text": "Read this text first."}},
                 "no_switch": {"other": {"name": "A site with no reader", "text": "It has no switch."}}}
        reader = entry(self.GUEST, "api", state)
        del reader["country"]
        for name, data in (("texts.json", texts), ("entries/guest.json", {"format": 1, "source": "linkedin", "entry": reader, **more})):
            with open(os.path.join(self.part, name), "w", encoding="utf-8") as f:
                json.dump(data, f)

    def test_with_no_folder_there_is_no_switch_and_the_general_rule_still_works(self):
        self.assertEqual(setup.optional(PACK), {})
        with self.assertRaises(setup.SetupError):
            setup.optional_switch(PACK, "linkedin", "api", True)
        self.assertEqual(self.saved(), [])
        setup.add(PACK, entry(state="forbidden"))  # another forbidden source: the general rule, on by default with a switch
        items = sources.load(PACK)
        self.assertTrue(sources.may_open(items, BOARD, "pages"))
        self.assertEqual(sources.shown(items[0]["status"]["pages"], TODAY), "forbidden, on by default")
        sources.switch(items[0], "pages", False)
        self.assertFalse(sources.may_open(items, BOARD, "pages"))
        sources.switch(items[0], "pages", True)
        self.assertTrue(sources.may_open(items, BOARD, "pages"))
        self.assertEqual(sources.shown(items[0]["status"]["pages"], TODAY), "forbidden, switched on by the user")

    def test_a_reader_with_the_mark_default_is_on_from_the_start_of_a_new_run(self):
        self.make_part(default=True)
        settings.set(f"sources.{PACK}.run.state", "ended")
        answer = setup.start(today=TODAY)
        self.assertEqual(answer["on by default"], ["The first site (api)"])
        (saved,) = self.saved()
        self.assertEqual(saved["status"]["api"], {**entry(self.GUEST, "api", "forbidden")["status"]["api"],
                                                  "switched_on": True, "by_default": True})
        self.assertEqual(sources.shown(saved["status"]["api"], TODAY), "forbidden, on by default")
        self.assertTrue(sources.may_open(self.saved(), self.GUEST, "api"))
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])  # the open run goes on: nothing is written again
        shown = self.run_tool_with_part("optional", PACK).stdout
        self.assertIn("on by default", shown)
        self.assertIn(f"optional {PACK} linkedin api off", shown)

    def default_reader(self):
        """A new run with one reader that is on by default, and a stand-in for the file of that reader."""
        self.make_part(default=True)
        with open(os.path.join(self.part, "linkedin.py"), "w", encoding="utf-8"):
            pass
        settings.set(f"sources.{PACK}.run.state", "ended")
        setup.start(today=TODAY)
        self.addCleanup(os.environ.pop, robots.LOG, None)
        return [{"company": "Clinic", "title": "Nurse", "location": "Town", "url": f"http://guest.linkedin/jobs/view/{n}",
                 "posted": "2030-06-29", "jd": "<p>The full text.</p>"} for n in range(6)]

    def test_a_reader_that_is_on_by_default_is_read_and_tested_and_counts_for_the_state(self):
        leads, asked = self.default_reader(), []
        status, found = setup.read_source(PACK, self.GUEST, today=TODAY,
                                          search=lambda *args, **more: asked.append((*args[1:], more)) or leads)
        self.assertEqual((status["status"], len(found), asked), ("ok", 6, [(PACK, setup.PART_DAYS, {"test": True})]))
        self.assertEqual(setup.job_sources.kept(PACK, self.GUEST, TODAY, setup.PART_DAYS), leads)  # for the first search
        check = pages()
        result, state = setup.test_source(PACK, self.GUEST, set(range(1, 7)), set(range(1, 7)), check=check, today=TODAY)
        self.assertEqual((result["state"], state), ("works", "limited"))
        self.assertEqual(check.asked, [])  # a lead with the full ad text is not opened
        saved = self.saved()[0]
        self.assertEqual((saved["test"]["state"], saved["test"]["own_titles"], setup.group(saved)), ("works", True, "on"))
        self.assertEqual(saved["status"]["api"]["state"], "forbidden")

    def test_one_run_reads_a_default_reader_one_time_also_when_it_gave_no_answer(self):
        self.default_reader()
        asked = []

        def slow(*args, **more):
            asked.append(args)
            raise RuntimeError("failed: the reader gave no answer in 120 seconds and was stopped")
        status, found = setup.read_source(PACK, self.GUEST, search=slow, today=TODAY)
        self.assertEqual((status["status"], status["error"], found),
                         ("failed", "the reader gave no answer in 120 seconds and was stopped", []))
        with self.assertRaisesRegex(RuntimeError, "^failed: .*no second request"):  # the first search asks no second time
            setup.job_sources.kept(PACK, self.GUEST, TODAY, setup.PART_DAYS)
        with self.assertRaisesRegex(setup.SetupError, "one read of this run"):
            setup.read_source(PACK, self.GUEST, search=slow)
        self.assertEqual(len(asked), 1)
        settings.set(f"sources.{PACK}.run.state", "ended")
        setup.start(today=TODAY)  # a new run
        setup.read_source(PACK, self.GUEST, search=slow)
        self.assertEqual(len(asked), 2)

    XING = "http://www.xing/jobs"

    def browser_reader(self, answers):
        """A new run with a browser reader of the five that is on by default, and a stand-in for its file.
        It gives the calls that the stand-in got."""
        os.makedirs(os.path.join(self.part, "entries"))
        reader = {**entry(self.XING, "browser", "forbidden"), "local": True}
        del reader["country"]
        for name, data in (("texts.json", {"format": 1, "state": "built", "sources": {"xing": {"name": "The site", "text": "Read this."}}}),
                           ("entries/xing.json", {"format": 1, "source": "xing", "entry": reader, "default": True})):
            with open(os.path.join(self.part, name), "w", encoding="utf-8") as f:
                json.dump(data, f)
        with open(os.path.join(self.part, setup.BROWSER_FILE), "w", encoding="utf-8"):
            pass
        settings.set(f"sources.{PACK}.run.state", "ended")
        setup.start(today=TODAY)
        self.addCleanup(os.environ.pop, robots.LOG, None)
        calls = []

        def agent(path, *args, lines=None):
            calls.append((os.path.basename(path), args, lines))
            return answers[args[0]]
        return agent, calls

    def test_a_browser_reader_that_is_on_by_default_has_a_test_with_a_task_and_the_lines_of_the_agent(self):
        leads = [{"company": "Clinic", "title": "Nurse", "location": "Town", "url": f"http://www.xing/jobs/nurse-{n}",
                  "posted": "2030-06-29", "jd": None} for n in range(6)]
        printed = "\n".join(json.dumps(line) for line in [{"status": "ok", "error": ""}, *leads])
        agent, calls = self.browser_reader({"task": (0, "Read the job list.\n", ""), "leads": (0, printed, "")})
        with self.assertRaises(setup.SetupError):  # no read with no lines: an agent in a browser reads this source
            setup.read_source(PACK, self.XING, agent=agent)
        task = setup.browser_task(PACK, self.XING, agent=agent)
        self.assertTrue(task.startswith("Read the job list.\n"))
        self.assertIn(f"setup_sources.py read {PACK} {self.XING} --lines", task)
        self.assertLess(task.index("write the lines of each page into one file before you open the next page"),
                        task.index("at the end give that file one time"))  # a stop keeps the pages that were read
        status, found = setup.read_source(PACK, self.XING, lines="the lines of the agent", agent=agent)
        self.assertEqual((status["status"], status["jobs"], len(found)), ("ok", 6, 6))
        self.assertEqual(calls, [(setup.BROWSER_FILE, ("task", "xing", PACK, str(setup.PART_DAYS)), None),
                                 (setup.BROWSER_FILE, ("leads", "xing", PACK), "the lines of the agent")])
        check = pages()
        result, state = setup.test_source(PACK, self.XING, set(range(1, 7)), set(range(1, 7)), check=check, today=TODAY)
        self.assertEqual((result["state"], state), ("works", "limited"))
        self.assertEqual(len(check.asked), 1)  # a lead of an agent has no ad text: the page reader opens the page
        saved = self.saved()[0]
        self.assertEqual((saved["test"]["state"], saved["status"]["browser"]["state"], setup.group(saved)), ("works", "forbidden", "on"))
        self.assertEqual(source_works.count(self.saved()), {"working": 1, "local": 1, "own_titles": 1, "low": 0})

    def test_a_browser_reader_with_no_free_search_gives_no_task_and_a_block_of_the_agent_is_saved(self):
        printed = json.dumps({"status": "blocked", "error": "the site refused the agent"})
        agent, _ = self.browser_reader({"task": (3, "", "browser_agent: the one search of this source was made\n"),
                                        "leads": (0, printed, "")})
        with self.assertRaisesRegex(setup.SetupError, "no task: the one search of this source was made"):
            setup.browser_task(PACK, self.XING, agent=agent)
        status, found = setup.read_source(PACK, self.XING, lines="", agent=agent, today=TODAY)
        self.assertEqual((status["status"], found), ("blocked", []))
        self.assertEqual(self.saved()[0]["status"]["browser"]["state"], "blocked")
        with self.assertRaises(setup.SetupError):  # blocked is off: no task and no call of the reader
            setup.browser_task(PACK, self.XING, agent=lambda *args, **more: self.fail("a call"))

    def test_a_browser_reader_that_gives_no_answer_or_no_status_fails_with_no_trace(self):
        agent, _ = self.browser_reader({"leads": (1, "", "a trace")})
        status, found = setup.read_source(PACK, self.XING, lines="", agent=agent, today=TODAY)
        self.assertEqual((status["status"], status["error"], found), ("failed", "the browser reader gave no status", []))
        with mock.patch.object(setup.subprocess, "run", side_effect=setup.subprocess.TimeoutExpired("x", 1)), \
                self.assertRaisesRegex(setup.SetupError, "no answer in its time"):
            setup._agent("a-file", "task")

    def test_a_browser_source_that_is_not_of_the_five_has_no_task_and_no_test(self):
        self.make_part()
        setup.add(PACK, entry("http://board-two/jobs", "browser"))
        with self.assertRaises(setup.SetupError):
            setup.browser_task(PACK, "http://board-two/jobs", agent=lambda *args, **more: self.fail("a call"))
        with self.assertRaisesRegex(setup.SetupError, "no test in this version"):
            setup.test_source(PACK, "http://board-two/jobs", today=TODAY)

    def test_a_block_of_a_default_reader_is_saved_and_a_reader_that_is_off_has_no_read(self):
        self.default_reader()

        def refused(*args, **more):
            raise RuntimeError("blocked: the site refused the request")
        status, found = setup.read_source(PACK, self.GUEST, search=refused, today=TODAY)
        self.assertEqual((status["status"], status["error"], found), ("blocked", "the site refused the request", []))
        self.assertEqual(self.saved()[0]["status"]["api"]["state"], "blocked")
        settings.set(f"sources.{PACK}.run.state", "ended")
        setup.start(today=TODAY)
        with self.assertRaises(setup.SetupError):
            setup.read_source(PACK, self.GUEST, search=refused)  # blocked is off: no call of the reader

    def test_a_log_line_of_a_host_that_a_default_reader_is_on_for_is_no_fault(self):
        self.default_reader()
        setup._log(PACK)
        robots._log(self.GUEST, "covered: robots.txt is not asked")
        self.assertEqual(setup.log(PACK)[1], 0)
        robots._log("http://de.indeed/jobs", "permitted")  # a host of the five that no reader is on for
        self.assertEqual(setup.log(PACK)[1], 1)
        items = self.saved()
        setup._blocked(items[0], TODAY)  # the site refused the reader later: its lines before the block stay good
        setup._save(PACK, items)
        self.assertEqual(setup.log(PACK)[1], 1)

    def test_a_default_reader_that_the_user_switched_off_stays_off_in_a_new_run(self):
        self.make_part(default=True)
        setup.optional_switch(PACK, "linkedin", "api", False)  # before the first run wrote it: the entry is saved as off
        for _ in range(2):
            settings.set(f"sources.{PACK}.run.state", "ended")
            self.assertEqual(setup.start(today=TODAY)["on by default"], [])
        (saved,) = self.saved()
        self.assertEqual(sources.shown(saved["status"]["api"], TODAY), "forbidden")
        self.assertFalse(sources.may_open(self.saved(), self.GUEST, "api"))

    def test_a_reader_with_no_mark_default_is_not_written_by_a_new_run(self):
        self.make_part()
        settings.set(f"sources.{PACK}.run.state", "ended")
        self.assertEqual(setup.start(today=TODAY)["on by default"], [])
        self.assertEqual(self.saved(), [])

    def test_the_switch_sets_each_status_of_an_entry(self):
        self.make_part(default=True)
        path = os.path.join(self.part, "entries", "guest.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["entry"]["status"]["pages"] = dict(data["entry"]["status"]["api"])
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        settings.set(f"sources.{PACK}.run.state", "ended")
        setup.start(today=TODAY)
        self.assertEqual([sources.on(s) for s in self.saved()[0]["status"].values()], [True, True])
        setup.optional_switch(PACK, "linkedin", "api", False)
        self.assertEqual([sources.on(s) for s in self.saved()[0]["status"].values()], [False, False])

    def test_each_reader_is_off_until_the_user_switches_it_on(self):
        self.make_part()
        part = setup.optional(PACK)
        self.assertEqual([(s["source"], s["reader"], s["on"], s["text"]) for s in part["switches"]],
                         [("linkedin", "api", False, "Read this text first.")])
        self.assertEqual([t["text"] for t in part["texts"]], ["It has no switch."])
        self.assertEqual(self.saved(), [])  # to show the switches links nothing
        self.assertFalse(sources.may_open(sources.load(PACK), self.GUEST, "api"))

    def test_a_text_with_no_switch_for_another_country_is_not_shown(self):
        self.make_part()
        with open(os.path.join(self.part, "texts.json"), encoding="utf-8") as f:
            texts = json.load(f)
        texts["no_switch"]["abroad"] = {"name": "A site of another country", "text": "Not for this pack.", "countries": ["FR"]}
        with open(os.path.join(self.part, "texts.json"), "w", encoding="utf-8") as f:
            json.dump(texts, f)
        self.assertEqual([t["text"] for t in setup.optional(PACK)["texts"]], ["It has no switch."])
        settings.set(f"region.{PACK}.countries", ["DE", "FR"])
        self.assertEqual([t["text"] for t in setup.optional(PACK)["texts"]], ["It has no switch.", "Not for this pack."])

    def test_the_first_switch_records_the_reader_and_the_status_stays_true(self):
        self.make_part()
        self.assertEqual(setup.optional_switch(PACK, "linkedin", "api", True), "Read this text first.")
        items = sources.load(PACK)
        self.assertEqual(sources.shown(items[0]["status"]["api"], TODAY), "forbidden, switched on by the user")
        self.assertFalse(sources.allowed_access(items[0]["status"]["api"]))
        self.assertTrue(setup.optional(PACK)["switches"][0]["on"])
        self.assertTrue(sources.may_open(items, self.GUEST, "api"))
        for other in ("pages", "browser"):  # the switch of one reader opens its host for that reader only
            self.assertFalse(sources.may_open(items, self.GUEST, other))
        self.assertFalse(sources.may_open(items, "http://www.linkedin/jobs", "api"))  # another host of the same site
        setup.optional_switch(PACK, "linkedin", "api", False)
        self.assertFalse(sources.may_open(sources.load(PACK), self.GUEST, "api"))
        self.assertEqual(len(self.saved()), 1)

    def test_a_part_with_no_entry_has_no_switch_and_a_second_on_adds_no_second_entry(self):
        self.make_part()
        setup.optional_switch(PACK, "linkedin", "api", True)
        setup.optional_switch(PACK, "linkedin", "api", True)
        self.assertEqual(len(self.saved()), 1)
        os.remove(os.path.join(self.part, "entries", "guest.json"))
        os.rmdir(os.path.join(self.part, "entries"))  # the folder with the texts only
        part = setup.optional(PACK)
        self.assertEqual((part["switches"], len(part["texts"])), ([], 1))
        with self.assertRaises(setup.SetupError):
            setup.optional_switch(PACK, "linkedin", "api", False)

    RIGHT = (PACK, "linkedin", "api", "off")

    def test_the_switch_reads_big_and_small_letters(self):
        self.make_part(default=True)
        for change in (str.upper, str.title):
            answer = self.run_tool_with_part("optional", *map(change, self.RIGHT))
            self.assertEqual(answer.returncode, 0, answer.stderr)
            self.assertFalse(sources.on(self.saved()[0]["status"]["api"]))
        label = setup.optional(PACK)["switches"][0]["name"]
        self.assertEqual(setup.optional_names(PACK, label.upper(), "api"), self.RIGHT[1:3])

    def test_the_switch_refuses_a_wrong_word_and_tells_the_right_ones(self):
        self.make_part()
        for place, told in enumerate((f"Your packs: {PACK}", "linkedin api", "linkedin api", "on or off")):
            given = [*self.RIGHT]
            given[place] = "xx"
            answer = self.run_tool_with_part("optional", *given)
            self.assertEqual(answer.returncode, 1, given)
            self.assertIn(told, answer.stderr)
        self.assertFalse(self.saved())

    def test_off_before_the_first_on_writes_no_entry(self):
        self.make_part()
        setup.optional_switch(PACK, "linkedin", "api", False)
        self.assertEqual(self.saved(), [])

    def test_the_command_shows_the_text_and_saves_the_switch(self):
        self.make_part()
        shown = self.run_tool_with_part("optional", PACK)
        self.assertIn("Read this text first.", shown.stdout)
        self.assertIn("off, its terms or its robots.txt forbid automated reading", shown.stdout)
        self.assertNotIn("status: forbidden", shown.stdout)  # no saved status word without its plain meaning
        self.assertIn("no switch", shown.stdout)
        done = self.run_tool_with_part("optional", PACK, "linkedin", "api", "on")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Read this text first.", done.stdout)
        self.assertTrue(sources.on(self.saved()[0]["status"]["api"]))
        # a reader that the user switched off is one line: its long text is not shown below "off"
        self.run_tool_with_part("optional", PACK, "linkedin", "api", "off")
        shown = self.run_tool_with_part("optional", PACK).stdout
        self.assertIn("The first site (linkedin), reader type api: off, because you switched it off; its terms or its "
                      "robots.txt forbid automated reading.", shown)
        self.assertNotIn("Read this text first.", shown)

    def test_the_command_says_that_setup_recommends_a_reader_only_for_an_entry_with_that_mark(self):
        self.make_part()
        self.assertFalse(setup.optional(PACK)["switches"][0]["recommended"])
        self.assertNotIn("recommends", self.run_tool_with_part("optional", PACK).stdout)
        os.remove(os.path.join(self.part, "entries", "guest.json"))
        os.rmdir(os.path.join(self.part, "entries"))
        self.make_part(recommended=True)
        shown = self.run_tool_with_part("optional", PACK).stdout
        self.assertIn("Read this text first.\n  " + setup.RECOMMENDED, shown)
        self.assertEqual(self.saved(), [])  # the recommendation sets no switch

    def test_the_command_shows_what_to_try_first_and_names_the_install_step_only_after_the_switch(self):
        self.make_part(first="Try the alert emails first.", install="step.py")
        with self.assertRaises(setup.SetupError):  # the install step must be a file of the folder
            setup.optional(PACK)
        with open(os.path.join(self.part, "step.py"), "w", encoding="utf-8"):
            pass
        shown = self.run_tool_with_part("optional", PACK).stdout
        self.assertIn("  Try the alert emails first.\n  Read this text first.", shown)
        self.assertNotIn("step.py", shown)  # to show the switches names no install
        self.assertNotIn("step.py", self.run_tool_with_part("optional", PACK, "linkedin", "api", "off").stdout)
        done = self.run_tool_with_part("optional", PACK, "linkedin", "api", "on").stdout
        self.assertIn(setup.INSTALL + " python3 ", done)
        self.assertTrue(done.strip().endswith("step.py run"), done)

    def test_an_install_step_outside_the_folder_gives_no_switch(self):
        self.make_part(install="../step.py")
        with self.assertRaises(setup.SetupError):
            setup.optional(PACK)

    def run_tool_with_part(self, *args):
        code = ("import sys, settings; real = settings.path; part = sys.argv.pop(1);"
                "settings.path = lambda name, pack=None: part if name == 'restricted-sources' else real(name, pack);"
                "import setup_sources; sys.exit(setup_sources.main(sys.argv[1:]))")
        return subprocess.run([sys.executable, "-B", "-c", code, self.part, *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, cwd=os.path.join(ROOT, "scripts"),
                              env={**os.environ, settings.VARIABLE: self.my})

    def test_an_entry_that_is_allowed_or_for_another_pack_or_on_another_host_gives_no_switch(self):
        self.make_part(state="allowed")
        with self.assertRaises(setup.SetupError):
            setup.optional(PACK)
        os.remove(os.path.join(self.part, "entries", "guest.json"))
        os.rmdir(os.path.join(self.part, "entries"))
        self.make_part(packs=["south"])
        self.assertEqual(setup.optional(PACK)["switches"], [])
        os.remove(os.path.join(self.part, "entries", "guest.json"))
        os.rmdir(os.path.join(self.part, "entries"))
        self.make_part(source="xing")
        with self.assertRaises(setup.SetupError):
            setup.optional(PACK)

    def test_the_agent_cannot_add_one_of_these_sources_by_itself(self):
        self.make_part()
        with self.assertRaises(setup.SetupError):
            setup.add(PACK, entry(self.GUEST, "api", "forbidden"))

    def test_a_reader_that_was_never_switched_on_is_a_line_of_your_choice(self):
        self.make_part()
        lines = setup.screen(PACK)["your choice"]
        self.assertEqual([(one["name"], one["status"]) for one in lines], [("The first site", "forbidden")])
        setup.optional_switch(PACK, "linkedin", "api", True)
        found = setup.screen(PACK)
        self.assertEqual((found["your choice"], [one["status"] for one in found["on"]]),
                         ([], ["forbidden, switched on by the user"]))
        with self.assertRaises(setup.SetupError):  # the switch of the five is the command optional, with its own text
            setup.switch_text(PACK, self.GUEST)

    def test_the_fixed_text_of_a_reader_comes_only_with_the_full_text_of_the_screen(self):
        self.make_part(default=True)
        settings.set(f"sources.{PACK}.run.state", "ended")
        setup.start(today=TODAY)
        short, full = "\n".join(setup.screen_lines(PACK)), "\n".join(setup.screen_lines(PACK, True))
        self.assertIn(f"{setup.TERMS['forbidden']} {setup.SWITCH_OFF} (1): ", short)
        for text in ("Read this text first.", "It has no switch.", "The deciding sentence."):
            self.assertNotIn(text, short)
            self.assertEqual(full.count(text), 1, text)


class Remove(Case):
    def setUp(self):
        super().setUp()
        setup.start(today=TODAY)
        setup.add(PACK, entry())
        setup.add(PACK, entry("http://board-2/jobs", state="forbidden"))

    def test_the_user_removes_a_source_that_the_user_added(self):
        self.assertEqual(self.run_value("checked"), "2")
        self.assertEqual(setup.remove(PACK, BOARD), 1)
        self.assertEqual(self.run_value("checked"), "1")  # a source that is gone uses no place of the candidates
        self.assertEqual([s["address"] for s in self.saved()], ["http://board-2/jobs"])
        with self.assertRaises(setup.SetupError):
            setup.remove(PACK, BOARD)  # no saved source has this address
        done = self.run_tool("remove", PACK, "http://board-2/jobs")
        self.assertEqual((done.returncode, self.saved()), (0, []), done.stderr)
        self.assertIn("removed: 1 source", done.stdout)

    def test_a_source_of_the_shared_pack_is_not_removed(self):
        with mock.patch.object(setup, "_shared", return_value={BOARD}):
            with self.assertRaises(setup.SetupError) as refused:
                setup.remove(PACK, BOARD)
        self.assertIn("Switch it off with the command switch", str(refused.exception))
        self.assertEqual(len(self.saved()), 2)

    def test_the_addresses_of_the_shared_pack_come_from_the_folder_of_the_repo(self):
        with open(os.path.join(ROOT, "regions", "de", "sources.json"), encoding="utf-8") as f:
            first = json.load(f)["sources"][0]["address"]
        self.assertIn(first, setup._shared("de"))
        self.assertEqual(setup._shared("no-such-pack"), set())

    def test_a_reader_of_the_five_sites_is_not_removed(self):
        guest = "http://guest.linkedin/search"
        items = self.saved() + [entry(guest, "api", "forbidden")]
        settings.set(f"sources.{PACK}.sources", items)
        with self.assertRaises(setup.SetupError) as refused:
            setup.remove(PACK, guest)
        self.assertIn("Switch it off with the command optional", str(refused.exception))
        self.assertEqual(len(self.saved()), 3)
        self.assertEqual(self.run_tool("remove", PACK, guest).returncode, 1)


class Screen(Case):
    """The four groups, the switch of a source and the option of the outside reader."""
    def setUp(self):
        super().setUp()
        setup.start(today=TODAY)
        real = settings.path  # no optional part: these tests pass with the real folder and without it
        patch = mock.patch.object(settings, "path", lambda name, pack=None: os.path.join(self.my, "no-part")
                                  if name == "restricted-sources" else real(name, pack))
        patch.start()
        self.addCleanup(patch.stop)
        for number, state in enumerate(("allowed", "unclear", "forbidden", "blocked")):
            setup.add(PACK, entry("http://board-%d/jobs" % number, state=state))
        setup.add(PACK, entry("http://board-form/jobs"))
        items = self.saved()
        items[-1]["test"] = {"state": "needs a reader"}
        items.append({"reader": "hand", "address": "http://board-hand/jobs", "country": "DE", "status": {}})
        settings.set(f"sources.{PACK}.sources", items)

    def groups(self):
        return {name: [sources._host(one["address"]) for one in lines] for name, lines in setup.screen(PACK).items()}

    def test_each_source_is_in_one_of_the_four_groups(self):
        self.assertEqual(self.groups(), {"on": ["board-0", "board-1", "board-2"], "your choice": [],  # each found source is on
                                         "off": ["board-form", "board-hand"], "blocked": ["board-3"]})
        self.run_tool("switch", PACK, "http://board-2/jobs", "off")  # the user switches one off: it is the choice of the user
        self.assertEqual(self.groups(), {"on": ["board-0", "board-1"], "your choice": ["board-2"],
                                         "off": ["board-form", "board-hand"], "blocked": ["board-3"]})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):  # in this process: a new process reads the real optional part
            self.assertEqual(setup.main(["screen", PACK]), 0)
        # The screen is in plain words: one line for each group, with the names of its sites.
        for text in ("Job sites that the search reads: 2. Passed their test: 0. Did not pass: 0. Not tested: 2.",
                     f"The terms of these sites are not clear about automated reading. {setup.SWITCH_OFF} (1): board-1",
                     f"The terms of these sites permit automated reading. {setup.SWITCH_OFF} (1): board-0",
                     "Off, and you can switch it on (1): board-2", "Off, because the system has no working reader for it (2): board-form, board-hand",
                     "Off, because the site refused my request (1): board-3",
                     "I do not go around a block.", "Type 'show the terms'",
                     f"When the user types 'show the terms', run: python3 scripts/setup_sources.py screen {PACK} quotes"):
            self.assertIn(text, out.getvalue())
        self.assertNotIn("forbid automated reading", out.getvalue())  # a group with no source has no line
        # No saved status word is on the screen, and the quotes stay in the sources file until the user asks for them.
        for word in ("forbidden,", "unclear,", "reader type", "your choice", "The deciding sentence", "http://"):
            self.assertNotIn(word, out.getvalue(), word)
        quotes = io.StringIO()
        with contextlib.redirect_stdout(quotes):
            self.assertEqual(setup.main(["screen", PACK, "quotes"]), 0)
        for text in ('"The deciding sentence."', "http://board-one/terms, read on 2030-06-01", "http://board-1/jobs",
                     "the job pages of the site; its terms are not clear", "its terms were not read"):
            self.assertIn(text, quotes.getvalue())
        self.assertNotIn("on by default", quotes.getvalue())

    def test_the_sources_against_their_terms_come_first_and_then_one_question(self):
        lines = setup.screen_lines(PACK)
        self.assertEqual(lines[0], "Job sites that the search reads: 3. Passed their test: 0. Did not pass: 0. Not tested: 3.")
        self.assertEqual(lines[1:4], [f"{setup.TERMS[state]} {setup.SWITCH_OFF} (1): {name}" for state, name in
                                      (("forbidden", "board-2"), ("unclear", "board-1"), ("allowed", "board-0"))])
        self.assertIn("is on by default, and you switch it off with its name", setup.SWITCH_OFF)
        self.assertEqual(lines[-2], f'Ask the user one question: "{setup.QUESTION}"')

    def test_the_screen_of_the_germany_pack_is_short_and_its_full_text_is_one_command_away(self):
        shutil.copytree(os.path.join(ROOT, "regions", "de"), os.path.join(self.my, "region", "de"))
        setup.start("de", today=TODAY)
        lines, full = setup.screen_lines("de"), "\n".join(setup.screen_lines("de", True))
        self.assertLessEqual(len(lines), 12)
        self.assertLess(len("\n".join(lines)), 2500)
        with open(os.path.join(ROOT, "regions", "de", "sources.json"), encoding="utf-8") as f:
            shipped = [one["status"][one["reader"]]["quote"] for one in json.load(f)["sources"] if one["reader"] in one["status"]]
        self.assertGreater(len(shipped), 10)
        for quote in shipped:  # no quoted sentence is on the short screen, and none is lost
            self.assertNotIn(quote, "\n".join(lines))
            self.assertIn(quote, full)

    def test_one_site_is_one_line_and_a_list_page_of_the_outside_reader_has_its_mark(self):
        items = self.saved()
        # one site with two saved lists: its feed is on, and its job pages have no reader
        works = {"tested": "2030-06-30", "test": {"state": "works", "why": ""}}  # both lists passed: the site counts one time
        items.append({**feed("http://feed-one/a.json"), "name": "Site one", **works})
        items.append({**feed("http://feed-one/b.json"), "name": "Site one", **works})
        items.append({"reader": "pages", "name": "Site one", "address": "http://site-one/jobs", "country": "DE", "status": {}})
        items.append(entry("http://board-list/jobs", name="Board list", page={"kind": "list", "link": "x"}))
        settings.set(f"sources.{PACK}.sources", items)
        lines = setup.screen_lines(PACK)
        self.assertEqual("\n".join(lines).count("Site one"), 1)
        self.assertIn(f"{setup.OUTSIDE_LINE} (1): Board list", lines)
        full = setup.screen_lines(PACK, True)
        self.assertEqual([line for line in full if "Site one" in line],
                         ["  Site one: a job list that the site makes for programs; its terms permit automated reading."])
        self.assertIn("  Board list: the job pages of the site; its terms permit automated reading. "
                      "It is read through the outside reader.", full)
        self.assertEqual(lines[0], "Job sites that the search reads: 5. Passed their test: 1. Did not pass: 0. Not tested: 4.")
        setup.outside(PACK, "http://board-list/jobs", False)  # the user picked the local reader: no mark
        self.assertFalse([line for line in setup.screen_lines(PACK) if "outside reader" in line])

    def test_a_source_that_is_on_and_did_not_pass_its_test_says_so_and_start_shows_only_a_test_of_this_run(self):
        items = self.saved()
        items[0].update(tested="2030-06-30", test={"state": "fails", "why": "it gave no ad"})  # a test of this run
        items[1].update(tested="2029-01-01", test={"state": "fails", "why": "it gave no ad"})  # a test that came with the pack
        settings.set(f"sources.{PACK}.sources", items)
        self.assertIn("  board-0: the job pages of the site; its terms permit automated reading. It stays on, and its test "
                      "did not pass: it gave no ad.", setup.screen_lines(PACK, True))
        self.assertIn(f"{setup.FAILED_LINE} (2): board-1, board-0", setup.screen_lines(PACK))  # one line, and the cause is in the full text
        kept = {one["address"]: one["test"] for one in setup.start(today=TODAY)["kept"]}
        self.assertEqual((kept["http://board-0/jobs"], kept["http://board-1/jobs"]), ("fails", ""))

    def test_the_switch_and_the_screen_say_which_sites_worked_in_the_last_test_of_the_pack(self):
        self.assertEqual(setup._last_test(PACK), "")  # a pack with no shared file
        folder = os.path.join(self.my, "root", "regions", PACK)
        os.makedirs(folder)
        with open(os.path.join(folder, "sources.json"), "w", encoding="utf-8") as f:
            json.dump({"last_test": {"date": "2030-01-01", "titles": "a nurse", "worked": ["Board A", "Board B"]}, "sources": []}, f)
        items = self.saved()
        items[0]["name"], items[1]["name"] = "Board A (script reader)", "Board B"
        settings.set(f"sources.{PACK}.sources", items)
        start = "In the last test of this pack (2030-01-01, with the titles of a nurse) these sites worked: Board A, Board B."
        off = lambda source: self.printed("switch", PACK, source["address"], "off").splitlines()[-1]  # noqa: E731
        with mock.patch.object(settings, "ROOT", os.path.join(self.my, "root")):
            on = [bool(sources.on(one["status"].get(one["reader"]))) for one in items[:2]]
            self.assertEqual(on, [True, True])
            self.assertEqual(setup.screen_lines(PACK)[-3], start)
            self.assertEqual(off(items[0]), start + " Not on now: Board A.")
            self.assertEqual(off(items[1]), start + " None of them is on: a search can find few ads or none.")

    def printed(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(setup.main(list(args)), 0)
        return out.getvalue()

    def test_the_end_names_what_each_count_counts(self):
        answer = setup.end(PACK, TODAY)
        self.assertEqual(answer["count"], setup.screen_lines(PACK)[0])  # the same count as on the screen
        self.assertEqual(answer["for the state, sources on one platform count as one"],
                         {"platforms with a source that passed": 0, "of them local": 0,
                          "of them with an open ad for a title of the user": 0})
        self.assertNotIn("working", answer)

    def test_the_switch_of_an_unclear_source_is_saved_with_its_status_unchanged(self):
        before = {name: value for name, value in self.saved()[1]["status"]["pages"].items() if name not in ("switched_on", "by_default")}
        self.assertEqual(self.run_tool("switch", PACK, "http://board-1/jobs", "off").returncode, 0)
        self.assertEqual(self.saved()[1]["status"]["pages"], {**before, "switched_on": False})  # the mark "by_default" is gone
        self.assertEqual((self.groups()["on"], self.groups()["your choice"]), (["board-0", "board-2"], ["board-1"]))
        done = self.run_tool("switch", PACK, "http://board-1/jobs", "on")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("saved: the source is on. What its terms say stays as it was read: its terms are not clear.", done.stdout)
        self.assertEqual(self.saved()[1]["status"]["pages"], {**before, "switched_on": True})
        self.assertEqual((self.groups()["on"], self.groups()["your choice"]), (["board-0", "board-1", "board-2"], []))
        self.assertFalse(sources.allowed_access(self.saved()[1]["status"]["pages"]))

    def test_the_text_before_the_switch_has_the_sentence_its_link_its_date_and_the_fixed_text(self):
        before = self.saved()
        done = self.run_tool("switch", PACK, "http://board-2/jobs", "show")
        self.assertEqual(done.stdout.splitlines(), ['"The deciding sentence."', "http://board-one/terms, read on 2030-06-01",
                                                    setup.SWITCH_TEXT["forbidden"]])
        self.assertEqual(self.saved(), before)  # to show the text switches nothing
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            command = f.read()
        self.assertIn("> " + setup.SWITCH_TEXT["forbidden"], command)  # one text, in the tool and on the screen
        self.assertIn("> " + setup.NO_SWITCH, command)

    def test_no_text_says_that_a_reader_stops_when_a_site_refuses(self):
        # The code leaves a refused request out and goes on. Each text that the user reads says the same.
        for text in setup.SWITCH_TEXT.values():
            self.assertIn("The reader uses no login. A request that the site refuses is left out, and the search goes on.", text)
        old = re.compile(r"stops? (?:when|after|if) (?:the|a|one) (?:site )?(?:block|refus)|stops? for the day after", re.I)
        names = subprocess.run(["git", "-C", ROOT, "ls-files", "*.md", "*.py", "*.json", "*.txt", "*.js", "*.sh"],
                               capture_output=True, text=True, check=True).stdout.split()
        for name in names:
            if name in ("CHANGELOG.md", "scripts/test_setup_sources.py") or not os.path.isfile(os.path.join(ROOT, name)):
                continue  # the changelog says what an older version did
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                for number, line in enumerate(f, 1):
                    self.assertIsNone(old.search(line), f"{name}:{number}")

    def test_a_blocked_source_and_a_source_that_is_on_or_off_have_no_switch(self):
        items = self.saved()
        items.append({**entry("http://board-later/jobs", state="forbidden"), "test": {"state": "needs a reader"}})
        settings.set(f"sources.{PACK}.sources", items)  # forbidden, and no reader is built for it: nothing to switch on
        for host, text in (("board-3", "I do not go around a block."), ("board-hand", "no switch"), ("board-later", "no switch")):
            before = self.saved()
            done = self.run_tool("switch", PACK, "http://%s/jobs" % host, "on")
            self.assertEqual(done.returncode, 1)
            self.assertIn(text, done.stderr)
            self.assertEqual(self.saved(), before)

    def test_the_user_switches_an_allowed_source_off_and_on_again(self):
        address = "http://board-0/jobs"
        done = self.run_tool("switch", PACK, address, "off")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("saved: the source is off. What its terms say stays as it was read: its terms permit automated reading.", done.stdout)
        self.assertEqual(setup.group(setup._find(self.saved(), address)), "your choice")
        self.assertFalse(sources.may_open(self.saved(), address, "pages"))
        self.assertEqual(self.run_tool("switch", PACK, address, "on").returncode, 0)
        self.assertEqual(setup.group(setup._find(self.saved(), address)), "on")

    def test_the_outside_reader_is_an_option_for_one_list_page_and_the_tool_says_what_it_sees(self):
        address = "http://board-list/jobs"
        setup.add(PACK, entry(address, page={"kind": "list", "link": "/job/"}))
        done = self.run_tool("outside", PACK, address, "on")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("It sees the address of each page that it reads", done.stdout)
        self.assertIn(job_fetch.OUTSIDE["jina"], done.stdout)
        self.assertEqual(self.saved()[-1]["page"]["reader"], "jina")
        self.assertEqual(sources.problems(self.saved()), [])
        self.assertEqual(self.run_tool("outside", PACK, address, "off").returncode, 0)
        self.assertEqual(self.saved()[-1]["page"]["reader"], "crawl4ai")  # the local reader, by name: with no name the list is read outside
        self.assertEqual(self.run_tool("outside", PACK, "http://board-0/jobs", "on").returncode, 1)  # no list page


class End(Case):
    def test_a_run_with_no_source_ends_and_the_step_is_done_after_the_score_check(self):
        import setup_state
        setup.start(today=TODAY)
        self.assertNotEqual(dict((s, state) for s, state, _, _ in setup_state.steps())["sources"], "done")
        self.assertEqual(setup.end(PACK, TODAY)["state"], "by hand only")
        self.assertEqual(self.run_value("ended"), TODAY.isoformat())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            setup_state.main(["status"])
        self.assertIn("sources: started\n", out.getvalue())  # the score check and the job cards are not done
        self.assertIn("what is left: the screen of the sources, the score check and the job cards", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            setup_state.main(["done", "sources"])
        self.assertEqual(dict((s, state) for s, state, _, _ in setup_state.steps())["sources"], "done")
        setup.start(today=TODAY)  # a new run: the step is open again until this run ends
        self.assertEqual(dict((s, state) for s, state, _, _ in setup_state.steps())["sources"], "started")


if __name__ == "__main__":
    unittest.main()
