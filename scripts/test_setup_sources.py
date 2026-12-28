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
        for state in ("allowed", "blocked"):  # allowed is on with no switch, and blocked has none
            setup.add(PACK, entry(state=state))
            self.assertNotIn("switched_on", self.saved()[0]["status"]["pages"])
        self.assertEqual(len(self.saved()), 1)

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
        result, _ = setup.test_source(PACK, FEED, {1, 2}, {1, 2, 3, 4, 5, 6}, check=pages(), today=TODAY)
        self.assertIs(result["clauses"]["region"], False)

    def test_a_test_needs_the_ads_of_this_source(self):
        setup.add(PACK, feed())
        with self.assertRaises(setup.SetupError):
            setup.test_source(PACK, FEED, check=pages(), today=TODAY)

    def test_a_search_by_word_needs_a_link_of_the_site(self):
        address = "http://feed-one/search?q={q}"
        setup.add(PACK, feed(address))
        setup.read_source(PACK, address, reader()[0])
        with self.assertRaises(setup.SetupError):
            setup.test_source(PACK, address, check=pages(), today=TODAY)
        check = pages("See [cooks](http://feed-one/search?q=cook) and http://feed-one/about")
        result, _ = setup.test_source(PACK, address, {1}, {1}, "http://feed-one/start", check=check, today=TODAY)
        self.assertIs(result["clauses"]["address"], True)
        setup.read_source(PACK, address, reader()[0])
        result, _ = setup.test_source(PACK, address, {1}, {1}, "http://feed-one/start", today=TODAY,
                                      check=pages("no link of the search here"))
        self.assertEqual((result["clauses"]["address"], result["state"]), (False, "fails"))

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
        status, found = setup.read_source(PACK, self.GUEST, search=lambda *args: asked.append(args[1:]) or leads)
        self.assertEqual((status["status"], len(found), asked), ("ok", 6, [(PACK, setup.PART_DAYS)]))
        check = pages()
        result, state = setup.test_source(PACK, self.GUEST, set(range(1, 7)), set(range(1, 7)), check=check, today=TODAY)
        self.assertEqual((result["state"], result["clauses"]["address"], state), ("works", None, "limited"))
        self.assertEqual(check.asked, [])  # a lead with the full ad text is not opened
        saved = self.saved()[0]
        self.assertEqual((saved["test"]["state"], saved["test"]["own_titles"], setup.group(saved)), ("works", True, "on"))
        self.assertEqual(saved["status"]["api"]["state"], "forbidden")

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
        status, found = setup.read_source(PACK, self.XING, lines="the lines of the agent", agent=agent)
        self.assertEqual((status["status"], status["jobs"], len(found)), ("ok", 6, 6))
        self.assertEqual(calls, [(setup.BROWSER_FILE, ("task", "xing", PACK, str(setup.PART_DAYS)), None),
                                 (setup.BROWSER_FILE, ("leads", "xing", PACK), "the lines of the agent")])
        check = pages()
        result, state = setup.test_source(PACK, self.XING, set(range(1, 7)), set(range(1, 7)), check=check, today=TODAY)
        self.assertEqual((result["state"], state), ("works", "limited"))
        self.assertEqual(len(check.asked), 3)  # a lead of an agent has no ad text: the page reader opens the pages
        saved = self.saved()[0]
        self.assertEqual((saved["test"]["state"], saved["status"]["browser"]["state"], setup.group(saved)), ("works", "forbidden", "on"))
        self.assertEqual(source_works.count(self.saved()), {"working": 1, "local": 1, "own_titles": 1})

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

        def refused(*args):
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

    def test_off_before_the_first_on_writes_no_entry(self):
        self.make_part()
        setup.optional_switch(PACK, "linkedin", "api", False)
        self.assertEqual(self.saved(), [])

    def test_the_command_shows_the_text_and_saves_the_switch(self):
        self.make_part()
        shown = self.run_tool_with_part("optional", PACK)
        self.assertIn("Read this text first.", shown.stdout)
        self.assertIn("off, status: forbidden", shown.stdout)
        self.assertIn("no switch", shown.stdout)
        done = self.run_tool_with_part("optional", PACK, "linkedin", "api", "on")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Read this text first.", done.stdout)
        self.assertTrue(sources.on(self.saved()[0]["status"]["api"]))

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


class Remove(Case):
    def setUp(self):
        super().setUp()
        setup.start(today=TODAY)
        setup.add(PACK, entry())
        setup.add(PACK, entry("http://board-2/jobs", state="forbidden"))

    def test_the_user_removes_a_source_that_the_user_added(self):
        self.assertEqual(setup.remove(PACK, BOARD), 1)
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
        for text in ("on: 2", "your choice: 1", "off: 2", "blocked: 1", "reader type pages: forbidden", "unclear, on by default",
                     '"The deciding sentence."', "http://board-one/terms, read on 2030-06-01", "the terms were not read",
                     "allowed, it needs a reader that is not built", "I do not go around a block."):
            self.assertIn(text, out.getvalue())

    def test_the_switch_of_an_unclear_source_is_saved_with_its_status_unchanged(self):
        before = {name: value for name, value in self.saved()[1]["status"]["pages"].items() if name not in ("switched_on", "by_default")}
        self.assertEqual(self.run_tool("switch", PACK, "http://board-1/jobs", "off").returncode, 0)
        self.assertEqual(self.saved()[1]["status"]["pages"], {**before, "switched_on": False})  # the mark "by_default" is gone
        self.assertEqual((self.groups()["on"], self.groups()["your choice"]), (["board-0", "board-2"], ["board-1"]))
        done = self.run_tool("switch", PACK, "http://board-1/jobs", "on")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("unclear, switched on by the user", done.stdout)
        self.assertEqual(self.saved()[1]["status"]["pages"], {**before, "switched_on": True})
        self.assertEqual((self.groups()["on"], self.groups()["your choice"]), (["board-0", "board-1", "board-2"], []))
        self.assertFalse(sources.allowed_access(self.saved()[1]["status"]["pages"]))

    def test_the_text_before_the_switch_has_the_sentence_its_link_its_date_and_the_fixed_text(self):
        before = self.saved()
        done = self.run_tool("switch", PACK, "http://board-2/jobs", "show")
        self.assertEqual(done.stdout.splitlines(), ['"The deciding sentence."', "http://board-one/terms, read on 2030-06-01",
                                                    setup.SWITCH_TEXT["forbidden"]])
        self.assertEqual(self.saved(), before)  # to show the text switches nothing
        with open(os.path.join(ROOT, ".claude", "commands", "setup.md"), encoding="utf-8") as f:
            command = f.read()
        self.assertIn("> " + setup.SWITCH_TEXT["forbidden"], command)  # one text, in the tool and on the screen
        self.assertIn("> " + setup.NO_SWITCH, command)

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
        self.assertIn("allowed, switched off by the user", done.stdout)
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
    def test_a_run_with_no_source_ends_and_the_step_is_done(self):
        import setup_state
        setup.start(today=TODAY)
        self.assertNotEqual(dict((s, state) for s, state, _, _ in setup_state.steps())["sources"], "done")
        self.assertEqual(setup.end(PACK, TODAY)["state"], "by hand only")
        self.assertEqual(self.run_value("ended"), TODAY.isoformat())
        self.assertEqual(dict((s, state) for s, state, _, _ in setup_state.steps())["sources"], "done")
        setup.start(today=TODAY)  # a new run: the step is open again until this run ends
        self.assertEqual(dict((s, state) for s, state, _, _ in setup_state.steps())["sources"], "started")


if __name__ == "__main__":
    unittest.main()
