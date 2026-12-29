#!/usr/bin/env python3
"""Tests of scripts/sources.py: the status of a source and the one list of hosts that are not read.

No test opens an address. Each host name is invented and has no ending of a real domain.

Run: python3 scripts/test_sources.py
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import sources  # noqa: E402

TODAY = datetime.date(2030, 6, 30)
READ = "2030-06-01"


def status(state, read=READ, **more):
    return {"state": state, "quote": "The deciding sentence.", "link": "http://board-one/terms", "read": read, **more}


def source(address="http://board-one/jobs", **statuses):
    return {"reader": "pages", "address": address, "tested": READ, "country": "DE", "ads": 7,
            "samples": [address + "/1"], "status": statuses}


class States(unittest.TestCase):
    def test_an_allowed_source_is_on(self):
        self.assertTrue(sources.on(status("allowed")))

    def test_an_unclear_source_is_off(self):
        one = source(pages=status("unclear"))
        self.assertFalse(sources.on(one["status"]["pages"]))
        self.assertIn(("board-one", "pages"), sources.not_read([one]))
        self.assertFalse(sources.may_open([one], "http://board-one/jobs", "pages"))

    def test_a_forbidden_source_is_off_and_keeps_its_status_when_it_is_switched_on(self):
        one = source(pages=status("forbidden"))
        self.assertFalse(sources.on(one["status"]["pages"]))
        sources.switch(one, "pages", True)
        self.assertTrue(sources.on(one["status"]["pages"]))
        self.assertEqual(one["status"]["pages"]["state"], "forbidden")
        self.assertEqual(one["status"]["pages"]["quote"], "The deciding sentence.")
        self.assertFalse(sources.allowed_access(one["status"]["pages"]))
        sources.switch(one, "pages", False)
        self.assertFalse(sources.on(one["status"]["pages"]))

    def test_an_unclear_source_that_is_switched_on_has_no_allowed_access(self):
        one = source(pages=status("unclear"))
        sources.switch(one, "pages", True)
        self.assertTrue(sources.on(one["status"]["pages"]))
        self.assertFalse(sources.allowed_access(one["status"]["pages"]))
        self.assertTrue(sources.allowed_access(status("allowed")))

    def test_a_blocked_source_has_no_switch(self):
        one = source(pages=status("blocked"))
        with self.assertRaises(sources.SourcesError):
            sources.switch(one, "pages", True)
        self.assertNotIn("switched_on", one["status"]["pages"])
        written_by_hand = status("blocked", switched_on=True)
        self.assertFalse(sources.on(written_by_hand))
        self.assertFalse(sources.may_open([source(pages=written_by_hand)], "http://board-one/jobs", "pages"))

    def test_a_reader_type_with_no_status_has_no_switch(self):
        with self.assertRaises(sources.SourcesError):
            sources.switch(source(pages=status("forbidden")), "browser", True)

    def test_only_true_switches_a_source_on(self):
        self.assertFalse(sources.on(status("forbidden", switched_on="no")))
        self.assertFalse(sources.on(status("no state")))
        self.assertFalse(sources.on(None))


class Expiry(unittest.TestCase):
    def test_a_status_older_than_90_days_is_shown_as_expired(self):
        old = status("allowed", read="2030-03-31")  # 91 days before TODAY
        self.assertTrue(sources.expired(old, TODAY))
        self.assertEqual(sources.shown(old, TODAY), "allowed, expired")

    def test_a_status_of_90_days_is_valid(self):
        last_day = status("forbidden", read="2030-04-01")  # 90 days before TODAY
        self.assertFalse(sources.expired(last_day, TODAY))
        self.assertEqual(sources.shown(last_day, TODAY), "forbidden")

    def test_a_status_with_no_date_that_can_be_read_is_expired(self):
        for read in ("", "01.06.2030", None, 20300601):
            self.assertTrue(sources.expired(status("allowed", read=read), TODAY))

    def test_the_shown_status_names_the_switch_and_never_changes_the_state(self):
        self.assertEqual(sources.shown(status("forbidden", switched_on=True), TODAY),
                         "forbidden, switched on by the user")
        self.assertEqual(sources.shown(status("unclear", read="2029-01-01", switched_on=True), TODAY),
                         "unclear, switched on by the user, expired")


class AllowedOff(unittest.TestCase):
    def test_the_user_switches_an_allowed_source_off_and_on_again(self):
        one = source(pages=status("allowed"))
        sources.switch(one, "pages", False)
        self.assertFalse(sources.on(one["status"]["pages"]))
        self.assertEqual(sources.shown(one["status"]["pages"], TODAY), "allowed, switched off by the user")
        self.assertFalse(sources.may_open([one], "http://board-one/jobs", "pages"))
        self.assertEqual(sources.problems([one]), [])
        sources.switch(one, "pages", True)
        self.assertEqual(one["status"]["pages"], status("allowed"))
        self.assertTrue(sources.may_open([one], "http://board-one/jobs", "pages"))
        self.assertIn("invalid: sources[0].status.pages.switched_on", sources.problems([source(pages=status("allowed", switched_on=True))]))


class WholeSite(unittest.TestCase):
    """One switch of the user switches each reader type of a source."""

    def test_the_switch_off_closes_each_reader_type_and_the_switch_on_opens_the_same_ones_again(self):
        on = {"switched_on": True, "by_default": True}
        one = {**source(browser=status("unclear", **on), pages=status("unclear", **on), api=status("forbidden")), "reader": "browser"}
        sources.switch(one, "browser", False)
        self.assertTrue(sources.off([one], "http://board-one/jobs"))
        self.assertEqual([one["status"][r].get("switched_on") for r in ("browser", "pages", "api")], [False, False, None])
        self.assertEqual(sources.problems([one]), [])
        sources.switch(one, "browser", True)
        self.assertEqual([sources.on(one["status"][r]) for r in ("browser", "pages", "api")], [True, True, False])

    def test_a_saved_file_where_only_one_status_is_off_counts_as_off_for_the_whole_site(self):
        on = {"switched_on": True, "by_default": True}
        old = {**source(browser=status("unclear", switched_on=False), pages=status("unclear", **on), api=status("allowed")), "reader": "browser"}
        other = source("http://board-two/jobs", pages=status("unclear", **on))
        with mock.patch.object(settings, "get", return_value=[old, other]):
            items = sources.load("north")
        self.assertTrue(sources.off(items, "http://board-one/jobs"))
        self.assertFalse(sources.page_open(items, "http://board-one/job/1"))
        self.assertFalse(sources.covered(items, "http://board-one/job/1", "pages"))
        self.assertEqual(sources.problems(items), [])
        self.assertTrue(sources.may_open(items, "http://board-two/jobs", "pages"))


class Default(unittest.TestCase):
    def test_a_reader_that_is_on_by_default_keeps_its_state_and_says_so(self):
        one = status("forbidden", switched_on=True, by_default=True)
        self.assertTrue(sources.on(one))
        self.assertFalse(sources.allowed_access(one))
        self.assertEqual(sources.shown(one, TODAY), "forbidden, on by default")
        self.assertEqual(sources.problems([source(pages=one)]), [])

    def test_the_first_switch_of_the_user_removes_the_mark(self):
        one = source(pages=status("forbidden", switched_on=True, by_default=True))
        sources.switch(one, "pages", False)
        self.assertEqual(one["status"]["pages"].get("by_default"), None)
        self.assertEqual(sources.shown(one["status"]["pages"], TODAY), "forbidden")
        sources.switch(one, "pages", True)
        self.assertEqual(sources.shown(one["status"]["pages"], TODAY), "forbidden, switched on by the user")

    def test_the_mark_is_valid_only_with_the_switch_on(self):
        for bad in (status("forbidden", by_default=True), status("forbidden", switched_on=False, by_default=True),
                    status("forbidden", switched_on=True, by_default="yes"), status("allowed", by_default=True)):
            self.assertIn("invalid: sources[0].status.pages.by_default", sources.problems([source(pages=bad)]))


class HostList(unittest.TestCase):
    def test_the_list_has_one_entry_for_each_host_and_each_reader_type(self):
        listed = sources.not_read([source(pages=status("forbidden")),
                                   source("http://board-two/feed", api=status("allowed"))])
        self.assertEqual(listed, sorted(set(listed)))
        self.assertEqual([r for h, r in listed if h == "board-one"], sorted(sources.READERS))
        self.assertEqual([r for h, r in listed if h == "board-two"],
                         sorted(r for r in sources.READERS if r != "api"))

    def test_a_switched_on_reader_does_not_open_its_host_for_another_reader_type(self):
        one = source(pages=status("forbidden"), browser=status("forbidden"), api=status("unclear"))
        sources.switch(one, "pages", True)
        self.assertTrue(sources.may_open([one], "http://board-one/jobs?q=nurse", "pages"))
        for reader in sources.READERS:
            if reader != "pages":
                self.assertFalse(sources.may_open([one], "http://board-one/jobs", reader), reader)
        self.assertNotIn(("board-one", "pages"), sources.not_read([one]))
        self.assertIn(("board-one", "browser"), sources.not_read([one]))

    def test_the_switch_of_one_host_does_not_open_another_host(self):
        one = source(pages=status("forbidden"))
        two = source("http://board-two/jobs", pages=status("forbidden"))
        sources.switch(one, "pages", True)
        self.assertTrue(sources.may_open([one, two], "http://board-one/x", "pages"))
        self.assertFalse(sources.may_open([one, two], "http://board-two/x", "pages"))

    def test_a_host_is_off_when_no_reader_type_may_open_it(self):
        one = source(pages=status("forbidden"), api=status("unclear"))
        two = source("http://board-two/feed", api=status("allowed"))
        five = f"https://www.{sources.RESTRICTED[0]}.de/jobs/1"
        self.assertTrue(sources.off([one, two], "http://board-one/job/1"))
        self.assertTrue(sources.off([one, two], "http://de.board-one/job/1"))  # a name below the host
        self.assertFalse(sources.off([one, two], "http://board-two/job/1"))  # one reader type is on
        self.assertFalse(sources.off([one, two], "http://employer-one/jobs"))  # a host of no source
        self.assertTrue(sources.off([one, two], five))
        self.assertTrue(sources.off([], "no address"))
        sources.switch(one, "api", True)
        self.assertFalse(sources.off([one, two], "http://board-one/job/1"))

    def test_a_host_of_no_source_is_not_on_the_list(self):
        self.assertTrue(sources.may_open([source(pages=status("forbidden"))], "http://employer-one/jobs", "pages"))
        self.assertTrue(sources.may_open([], "http://employer-one/jobs", "browser"))

    def test_each_form_of_the_host_name_is_the_same_host(self):
        closed = [source("http://www.Board-One/jobs", pages=status("forbidden"))]
        for url in ("http://board-one/a", "HTTP://WWW.BOARD-ONE/a", "http://de.board-one/a", "http://board-one:8080/a",
                    "http://board-one./a", "http://user@board-one/a"):
            self.assertFalse(sources.may_open(closed, url, "pages"), url)
        self.assertTrue(sources.may_open(closed, "http://not-board-one/a", "pages"))

    def test_an_address_with_no_host_is_not_opened(self):
        for url in ("", "board-one/jobs", "file:///etc/hosts", "http:///jobs"):
            self.assertFalse(sources.may_open([], url, "pages"), url)

    def test_a_block_closes_the_host_for_that_reader_type(self):
        on = source(pages=status("allowed"))
        blocked = source("http://board-one/other", pages=status("blocked"))
        self.assertTrue(sources.may_open([on], "http://board-one/jobs", "pages"))
        self.assertFalse(sources.may_open([on, blocked], "http://board-one/jobs", "pages"))

    def test_a_source_on_a_name_below_a_listed_host_decides_for_its_own_host(self):
        by_hand = {"reader": "hand", "address": "http://board-one/jobs", "country": "DE", "status": {}}
        below = source("http://api.board-one/search", api=status("forbidden"))
        self.assertFalse(sources.may_open([by_hand, below], "http://api.board-one/search", "api"))
        sources.switch(below, "api", True)
        self.assertTrue(sources.may_open([by_hand, below], "http://api.board-one/search?q=1", "api"))
        self.assertTrue(sources.covered([by_hand, below], "http://api.board-one/search", "api"))
        self.assertFalse(sources.may_open([by_hand, below], "http://board-one/jobs", "api"))  # the host above stays closed
        self.assertFalse(sources.may_open([by_hand, below], "http://other.board-one/jobs", "api"))
        blocked = source("http://board-one/feed", api=status("blocked"))
        self.assertFalse(sources.may_open([blocked, below], "http://api.board-one/search", "api"))  # a block above closes it

    def test_the_page_of_one_job_is_open_on_the_host_of_a_source_that_is_off_or_of_another_reader_type(self):
        """The list is for what a search reads as a list. The ad page of a lead and the page of a role in the
        weekly check are read on each host: robots.txt decides after that."""
        api = {**source("http://ats-one/v1/boards/one/jobs", api=status("unclear", switched_on=True, by_default=True)), "reader": "api"}
        browser = {**source("http://board-two/", browser=status("forbidden", switched_on=True, by_default=True)), "reader": "browser"}
        off = source("http://board-three/jobs", pages=status("unclear"))
        items = [api, browser, off]
        for url in ("http://ats-one/one/job/1", "http://board-two/job/2", "http://de.board-two/job/2", "http://board-three/job/3",
                    "http://employer-nine/job/9"):
            self.assertTrue(sources.page_open(items, url), url)
        self.assertFalse(sources.may_open(items, "http://board-three/job/3", "pages"))  # the list itself stays as it is

    def test_a_site_that_the_user_switched_off_opens_no_page_of_a_job_that_is_only_a_link(self):
        """The page is open when the user asked for it: a link that the user gave, or the ad of an application."""
        for state in ("allowed", "unclear", "forbidden"):
            one = {**source("http://board-four/", browser=status(state), pages=status(state)), "reader": "browser"}
            for reader in one["status"]:
                sources.switch(one, reader, True)
            self.assertTrue(sources.page_open([one], "http://board-four/job/4"))
            sources.switch(one, "browser", False)
            for url in ("http://board-four/job/4", "http://www.board-four/job/4", "http://de.board-four/job/4"):
                self.assertFalse(sources.page_open([one], url), url)
                self.assertTrue(sources.page_open([one], url, asked=True), url)
                self.assertFalse(sources.covered([one], url, "pages"), url)  # robots.txt is asked for it
        below = source("http://jobs.board-four/list", pages=status("allowed"))
        self.assertTrue(sources.page_open([one, below], "http://jobs.board-four/job/1"))  # a source of its own decides for its host
        same = source("http://board-four/employer-two", pages=status("allowed"))  # two employers on one host: one of them is on
        self.assertTrue(sources.page_open([one, same], "http://board-four/job/4"))

    def test_the_page_of_one_job_is_closed_on_a_blocked_host_on_one_of_the_five_sources_and_for_no_host(self):
        blocked = source("http://board-one/jobs", pages=status("blocked"))
        api_blocked = {**source("http://board-two/api", api=status("blocked")), "reader": "api"}
        five = {**source("http://lists.xing/jobs", browser=status("forbidden", switched_on=True)), "reader": "browser"}
        items = [blocked, api_blocked, five]
        for url in ("http://board-one/job/1", "http://de.board-one/job/1", "http://lists.xing/jobs/1", "http://www.linkedin/jobs/view/1",
                    "no address", "ftp://board-nine/x"):
            self.assertFalse(sources.page_open(items, url), url)
        self.assertTrue(sources.page_open(items, "http://board-two/job/2"))  # the block is for the API, not for the pages
        five["status"]["pages"] = status("forbidden", switched_on=True)
        self.assertTrue(sources.page_open(items, "http://lists.xing/jobs/1"))  # the entry of the reader holds a status for pages

    def test_a_name_that_is_no_reader_type_is_refused(self):
        with self.assertRaises(sources.SourcesError):
            sources.may_open([], "http://board-one/jobs", "page")

    def test_the_switch_covers_the_robots_txt_of_its_host_for_its_reader_only(self):
        one = source(pages=status("forbidden"), api=status("allowed"))
        sources.switch(one, "pages", True)
        self.assertTrue(sources.covered([one], "http://board-one/jobs", "pages"))
        self.assertFalse(sources.covered([one], "http://board-one/jobs", "api"))  # allowed: robots.txt is read
        self.assertFalse(sources.covered([one], "http://board-one/jobs", "browser"))
        self.assertFalse(sources.covered([one], "http://de.board-one/jobs", "pages"))
        self.assertFalse(sources.covered([one], "http://board-two/jobs", "pages"))


class Form(unittest.TestCase):
    def test_a_complete_source_has_no_problem(self):
        self.assertEqual(sources.problems([source(pages=status("allowed"), hand=status("allowed"))]), [])
        self.assertEqual(sources.problems([]), [])

    def test_each_problem_names_the_field_and_holds_no_value(self):
        bad = source(pages=status("allowed"))
        bad["status"]["pages"]["quote"] = ""
        bad["status"]["pages"]["state"] = "permitted-word"
        bad["status"]["page"] = status("allowed")
        bad["reader"] = "secret-reader"
        del bad["country"]
        found = sources.problems([source(pages=status("allowed")), bad])
        self.assertEqual(sorted(found), [
            "invalid: sources[1].reader", "invalid: sources[1].status.pages.state",
            "missing: sources[1].country", "missing: sources[1].status.pages.quote",
            "unknown reader type: sources[1].status"])
        self.assertNotIn("permitted-word", " ".join(found))
        self.assertNotIn("secret-reader", " ".join(found))

    def test_the_address_with_a_place_is_on_the_host_of_the_source_and_holds_the_place(self):
        one = source(pages=status("allowed"))
        good = one["address"].rstrip("/") + "/?where={place}"
        self.assertEqual(sources.problems([{**one, "place_address": good}]), [])
        for bad in (one["address"], "http://another-host/?where={place}", "", 1):
            self.assertEqual(sources.problems([{**one, "place_address": bad}]), ["invalid: sources[0].place_address"], bad)

    def test_a_status_needs_its_quote_its_link_and_its_date(self):
        for field in ("quote", "link", "read"):
            bad = source(pages=status("unclear"))
            del bad["status"]["pages"][field]
            self.assertEqual(sources.problems([bad]), ["missing: sources[0].status.pages." + field])
        bad = source(pages=status("unclear", read="yesterday"))
        self.assertEqual(sources.problems([bad]), ["invalid: sources[0].status.pages.read"])

    def test_a_blocked_status_with_a_switch_is_a_problem(self):
        bad = source(pages=status("blocked", switched_on=True))
        self.assertEqual(sources.problems([bad]), ["invalid: sources[0].status.pages.switched_on"])

    def test_a_file_that_is_no_list_of_sources_is_a_problem(self):
        self.assertEqual(sources.problems({"a": 1}), ["invalid: sources"])
        self.assertEqual(sources.problems(["text"]), ["invalid: sources[0]"])

    def test_the_file_of_the_example_person_has_no_problem(self):
        with open(os.path.join(ROOT, "examples", "person-de", "region", "de", "sources.json"), encoding="utf-8") as f:
            self.assertEqual(sources.problems(json.load(f)["sources"]), [])


class ShippedPacks(unittest.TestCase):
    def test_the_feed_that_gives_no_address_of_the_employer_has_the_mark_by_hand_in_each_pack(self):
        found = []
        for name in sorted(os.listdir(os.path.join(ROOT, "regions"))):
            place = os.path.join(ROOT, "regions", name, "sources.json")
            if os.path.exists(place):
                with open(place, encoding="utf-8") as f:
                    found += [(name, item["feed"]) for item in json.load(f)["sources"] if item.get("name") == "freehire.me"]
        self.assertEqual([name for name, _ in found], ["de", "it"])
        for name, feed in found:  # the field url of its answer is empty
            self.assertEqual((feed["link"], feed["by_hand"]), ("{apply_url}", True), name)
        bad = [{"reader": "api", "address": "https://a.example/x", "country": "IT", "name": "A", "status": {},
                "feed": {"kind": "json", "link": "{u}", "title": "t", "by_hand": "yes"}}]
        self.assertEqual(sources.problems(bad), ["invalid: sources[0].feed"])

    def test_each_source_pack_has_a_state_no_problem_and_no_reader_of_the_five_sources(self):
        folder = os.path.join(ROOT, "regions")
        packs = sorted(name for name in os.listdir(folder) if os.path.exists(os.path.join(folder, name, "sources.json")))
        self.assertEqual(packs, ["de", "global-remote", "it", "uk"])
        for name in packs:
            with open(os.path.join(folder, name, "sources.json"), encoding="utf-8") as f:
                pack = json.load(f)
            self.assertEqual(sources.problems(pack["sources"]), [], name)
            self.assertEqual(sorted(pack["state"]), ["country", "date", "state", "working"], name)
            self.assertFalse([item["name"] for item in pack["sources"] if sources.restricted(item["address"])
                              and (item["reader"], item["status"]) != ("hand", {})], name)
            with open(os.path.join(folder, name, "region.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["pack_date"], pack["state"]["date"], name)

    def test_each_source_of_the_pack_for_remote_work_is_a_job_api_with_its_status_and_no_filter_for_a_country(self):
        with open(os.path.join(ROOT, "regions", "global-remote", "sources.json"), encoding="utf-8") as f:
            pack = json.load(f)
        self.assertEqual([item["name"] for item in pack["sources"]], ["Remote OK", "Jobicy", "Himalayas"])
        for item in pack["sources"]:
            status = item["status"]["api"]
            self.assertEqual((item["reader"], item["country"], status["state"]), ("api", "ZZ", "allowed"), item["name"])
            self.assertTrue(status["quote"] and status["link"] and status["read"], item["name"])
            self.assertNotRegex(item["address"], r"(?i)geo=|country=|seniority=")
            self.assertEqual(item.get("samples", []), [], item["name"])  # a sample link can name a title of a user
        self.assertEqual([(item["tested"], item["test"]["state"]) for item in pack["sources"] if "test" in item],
                         [("2026-12-28", "fails")])  # the one test that was made with an address of this file

    def test_the_pack_for_italy_holds_no_value_of_a_person_and_the_checks_accept_it_in_a_personal_folder(self):
        with open(os.path.join(ROOT, "regions", "it", "sources.json"), encoding="utf-8") as f:
            pack = json.load(f)
        with open(os.path.join(ROOT, "regions", "it", "region.json"), encoding="utf-8") as f:
            region = json.load(f)
        for item in pack["sources"]:
            self.assertEqual((item["country"], item.get("samples", [])), ("IT", []), item["name"])
            self.assertNotIn("ats", item, item["name"])  # no career board of one employer: setup looks for those
            self.assertFalse({"for", "by_hand"} & set(item.get("test", {})), item["name"])  # the sign of one user
            for status in item["status"].values():
                self.assertIn(status["state"], ("allowed", "unclear", "forbidden"), item["name"])
                self.assertTrue(status["quote"] and status["link"] and status["read"], item["name"])
        self.assertEqual((region["countries"], region["page_limits"]["cv"]), (["IT"], "2"))
        self.assertNotIn("user decided", json.dumps(region))
        self.assertNotIn("latex_language", region)  # the copy of setup gets it from the language of the CV of the user
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        my = os.path.join(folder.name, "my")
        shutil.copytree(os.path.join(ROOT, "examples", "person-de"), my)
        shutil.copytree(os.path.join(ROOT, "regions", "it"), os.path.join(my, "region", "it"))
        with open(os.path.join(my, "profile.json"), encoding="utf-8") as f:
            profile = json.load(f)
        with open(os.path.join(my, "profile.json"), "w", encoding="utf-8") as f:
            json.dump({**profile, "regions": [*profile["regions"], "it"]}, f)
        for script, args in (("settings.py", ["check"]), ("sources.py", ["check", "it"])):
            result = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", script), *args],
                                    env={**os.environ, settings.VARIABLE: my}, capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)

    def test_the_pack_for_italy_has_the_sources_of_the_country_and_the_result_of_each_test(self):
        with open(os.path.join(ROOT, "regions", "it", "sources.json"), encoding="utf-8") as f:
            pack = json.load(f)
        items = pack["sources"]
        self.assertGreaterEqual(len([item for item in items if item.get("local")]), 12)
        sites = [item for item in items if item["reader"] == "browser"]
        self.assertTrue(sites)
        for item in sites:  # an agent in a browser reads the list, and the page reader the page of a job
            self.assertTrue(item["default"] and item["local"], item["name"])
            self.assertEqual(sorted(item["status"]), ["browser", "pages"], item["name"])
        tested = [item for item in items if item.get("tested")]
        for item in items:  # no test: a site of an agent, a site by hand, a site whose terms forbid it, a reader with a key
            status = item["status"].get(item["reader"], {})
            open_to_a_script = item["reader"] in ("api", "pages") and status["state"] != "forbidden"
            self.assertEqual(item in tested, open_to_a_script and item["name"] != "Adzuna", item["name"])
        self.assertTrue({item["test"]["state"] for item in tested} <= {"works", "fails"})
        works = [item for item in tested if item["test"]["state"] == "works"]
        self.assertEqual(pack["state"]["working"], str(len(works)))
        self.assertGreaterEqual(len([item for item in works if item.get("local")]), 2)


class LastTest(unittest.TestCase):
    def test_each_pack_with_a_working_source_names_the_sites_that_worked_in_its_last_test(self):
        """The switch of a source shows these names (scripts/setup_sources.py)."""
        for name in ("de", "uk", "it"):
            with open(os.path.join(ROOT, "regions", name, "sources.json"), encoding="utf-8") as f:
                pack = json.load(f)
            worked = pack["last_test"]["worked"]
            self.assertEqual(str(len(worked)), pack["state"]["working"], name)
            self.assertLessEqual({one["name"] for one in pack["sources"] if one.get("test", {}).get("state") == "works"}, set(worked), name)
            self.assertEqual((bool(pack["last_test"]["titles"]), pack["last_test"]["date"]), (True, pack["state"]["date"]), name)
            for one in pack["sources"]:  # setup compares what an employer does with the direction of the user
                self.assertEqual(bool(one.get("field")), bool(one.get("ats") or (one.get("page") or {}).get("company")), one["name"])


class ShippedPack(unittest.TestCase):
    """The source pack for Germany: regions/de/sources.json."""

    def setUp(self):
        with open(os.path.join(ROOT, "regions", "de", "sources.json"), encoding="utf-8") as f:
            self.pack = json.load(f)
        self.items = self.pack["sources"]

    def test_the_settings_check_accepts_the_pack_in_a_personal_folder(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        my = os.path.join(folder.name, "my")
        shutil.copytree(os.path.join(ROOT, "examples", "person-de"), my)
        shutil.copy(os.path.join(ROOT, "regions", "de", "sources.json"), os.path.join(my, "region", "de"))
        for script in ("settings.py", "sources.py"):
            args = ["check"] if script == "settings.py" else ["check", "de"]
            result = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", script), *args],
                                    env={**os.environ, settings.VARIABLE: my}, capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)

    def test_the_sources_of_each_pack_of_the_user_are_one_list(self):
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: os.path.join(ROOT, "examples", "person-de")})
        patch.start()
        self.addCleanup(patch.stop)
        self.assertEqual(sources.load_all(), sources.load("de"))
        with mock.patch.dict(os.environ, {settings.VARIABLE: os.path.join(ROOT, "no-such-folder")}):
            self.assertRaises(sources.SourcesError, sources.load_all)

    def test_the_pack_has_no_entry_for_a_reader_of_the_five_sources(self):
        for item in self.items:
            if sources.restricted(item["address"]):
                self.assertEqual((item["reader"], item["status"]), ("hand", {}))
        for name in sources.RESTRICTED:
            for reader in ("api", "pages", "browser", "alert", "connector"):
                self.assertFalse(sources.may_open(self.items, f"https://www.{name}.de/jobs", reader))
        self.assertNotIn("switched_on", json.dumps(self.pack))

    def test_the_job_sites_for_an_agent_have_the_mark_default_and_no_switch_in_the_pack(self):
        marked = {item["name"]: item for item in self.items if item.get("default")}
        self.assertEqual(sorted(marked), ["Experteer", "Interamt", "JOIN", "StepStone", "Welcome to the Jungle", "Wellfound",
                                          "academics.de", "t3n"])
        for name, item in marked.items():
            self.assertEqual((item["reader"], sorted(item["status"])), ("browser", ["browser", "pages"]), name)
            self.assertNotIn("test", item, name)  # an agent in a browser reads it: the test of a script is not for it
            for status in item["status"].values():  # the pack names the state; setup writes the switch
                self.assertEqual(status["state"], item["status"]["browser"]["state"], name)
                self.assertFalse(sources.on(status) and status["state"] != "allowed", name)
        self.assertFalse(any(sources.allowed_access(item["status"]["browser"]) for item in marked.values()))
        for bad in (False, "yes", 1):
            self.assertEqual(sources.problems([{**marked["t3n"], "default": bad}]), ["invalid: sources[0].default"])

    def test_one_of_the_five_sources_is_never_in_the_leakage_sample(self):
        self.assertEqual(set(sources.NEVER_SAMPLED) - set(sources.RESTRICTED), set())
        name = sources.NEVER_SAMPLED[0]
        self.assertTrue(sources.never_sampled(f"https://www.{name}.example/jobs"))
        for other in set(sources.RESTRICTED) - set(sources.NEVER_SAMPLED):
            self.assertFalse(sources.never_sampled(f"https://www.{other}.example/jobs"))
        self.assertFalse(sources.never_sampled(f"https://not{name}.example/jobs"))

    def test_the_pack_carries_its_last_test_and_no_run_of_a_user(self):
        self.assertEqual(set(self.pack["state"]), {"state", "date", "country", "working"})
        self.assertNotIn("run", self.pack)
        tested = [item for item in self.items if "test" in item]
        self.assertTrue(tested)
        for item in tested:
            self.assertEqual((item["tested"], item["country"]), (self.pack["state"]["date"], self.pack["state"]["country"]))
            self.assertIsInstance(item["ads"], int)

    def test_each_source_that_a_reader_reads_has_a_status_for_that_reader(self):
        for item in self.items:
            if item["reader"] != "hand":
                self.assertIn(item["reader"], item["status"])


class Command(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.env = {**os.environ, settings.VARIABLE: self.folder.name}
        os.makedirs(os.path.join(self.folder.name, "region", "de"))
        self.save([source(pages=status("forbidden"), browser=status("blocked"))])

    def save(self, items):
        with open(os.path.join(self.folder.name, "region", "de", "sources.json"), "w", encoding="utf-8") as f:
            json.dump({"format": 1, "sources": items}, f)

    def run_command(self, *args):
        return subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "sources.py"), *args],
                              env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def test_may_answers_with_the_exit_code(self):
        self.assertEqual(self.run_command("may", "de", "pages", "http://board-one/jobs").returncode, 1)
        self.assertEqual(self.run_command("may", "de", "pages", "http://employer-one/jobs").returncode, 0)

    def test_the_switch_is_saved_and_opens_the_one_reader(self):
        done = self.run_command("switch", "de", "http://board-one/jobs", "pages", "on")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.run_command("may", "de", "pages", "http://board-one/jobs").returncode, 0)
        self.assertEqual(self.run_command("may", "de", "browser", "http://board-one/jobs").returncode, 1)
        with open(os.path.join(self.folder.name, "region", "de", "sources.json"), encoding="utf-8") as f:
            saved = json.load(f)["sources"][0]["status"]["pages"]
        self.assertEqual((saved["state"], saved["switched_on"]), ("forbidden", True))

    def test_the_switch_of_a_blocked_source_is_refused_and_no_message_holds_a_value(self):
        refused = self.run_command("switch", "de", "http://board-one/jobs", "browser", "on")
        self.assertEqual(refused.returncode, 1)
        self.assertNotIn("board-one", refused.stdout + refused.stderr)
        self.assertEqual(self.run_command("may", "de", "browser", "http://board-one/jobs").returncode, 1)

    def test_list_prints_one_line_for_each_host_and_reader_type(self):
        lines = self.run_command("list", "de").stdout.splitlines()
        self.assertEqual(lines, ["board-one\t" + reader for reader in sorted(sources.READERS)])

    def test_a_file_with_a_problem_opens_no_host(self):
        self.save([{"address": "http://board-one/jobs", "status": {"pages": {"state": "allowed"}}}])
        self.assertEqual(self.run_command("may", "de", "pages", "http://board-one/jobs").returncode, 1)
        self.assertEqual(self.run_command("may", "de", "pages", "http://employer-one/jobs").returncode, 1)
        check = self.run_command("check", "de")
        self.assertEqual(check.returncode, 1)
        self.assertIn("missing: sources[0].status.pages.quote", check.stdout)

    def test_status_shows_an_expired_status(self):
        self.save([source(pages=status("allowed", read="2001-01-01"))])
        self.assertEqual(self.run_command("status", "de").stdout.splitlines(),
                         ["http://board-one/jobs\tpages\tallowed, expired"])


if __name__ == "__main__":
    unittest.main()
