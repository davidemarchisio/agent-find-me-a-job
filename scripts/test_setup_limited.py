#!/usr/bin/env python3
"""Tests of scripts/setup_limited.py: setup in a region with too few job sources.

No test opens an address. Each host name is invented and has no ending of a real domain.
Each test points the personal folder at a temporary folder with a profile written by hand.

Run: python3 scripts/test_setup_limited.py
"""
import datetime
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
import job_sources  # noqa: E402
import settings  # noqa: E402
import setup_limited as limited  # noqa: E402
import source_works  # noqa: E402
import sources  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "setup_limited.py")
TODAY = datetime.date(2030, 6, 30)
PACK = "north"
PROFILE = {"format": 1, "person": {"country": "DE"}, "targets": {"titles": ["Nurse"]}, "regions": [PACK]}
EMPLOYER = "http://clinic-one/jobs/7"  # a host of no source


def source(host, state="allowed", works=True, reader="pages", **more):
    status = {"state": state, "quote": "The deciding sentence.", "link": f"http://{host}/terms", "read": "2030-06-01"}
    entry = {"reader": reader, "address": f"http://{host}/jobs", "country": "DE", "status": {reader: status}, **more}
    if works is not None:
        entry["test"] = {"state": works if isinstance(works, str) else "works" if works else "fails", "list_only": False,
                         "dates": [], "own_titles": False}
    return entry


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

    def save(self, *items):
        settings.set(f"sources.{PACK}.sources", list(items))
        return source_works.save_state(PACK, TODAY, "DE")

    def run_tool(self, *args):
        return subprocess.run([sys.executable, "-B", SCRIPT, *args], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, env={**os.environ, settings.VARIABLE: self.my})

    def add(self, number, **more):
        return limited.add_lead(f"Clinic {number}", "Nurse", **more)

    def rows(self):
        with open(settings.path("leads"), encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]


class Missing(Case):
    def test_a_limited_region_with_enough_working_sources_names_the_open_clause(self):
        works = {"state": "works", "list_only": False, "dates": [], "own_titles": True}
        self.assertEqual(self.save(*(source(host, works=None, test=works, local=host == "board-one")
                                     for host in ("board-one", "world-one", "world-two"))), "limited")
        first = limited.fixed_text(PACK).splitlines()[0]
        self.assertIn("Passed their test: 3. Did not pass: 0. Not tested: 0. The search for DE counts as complete when 3 sites passed. It also needs 2 sources of the "
                      "country itself that permit the reading or that are on by default: I found 1. You can go on now", first)
        self.assertNotIn("live ad for your titles", first)
        self.save(source("board-one"))
        self.assertNotIn("It also needs", limited.fixed_text(PACK))  # with too few sources the first sentence says it


class Acceptance(Case):
    def test_all_sources_but_one_off_records_limited_and_the_trial_ends_with_one_lead_by_hand(self):
        state = self.save(source("board-one"), source("board-two", "forbidden"), source("board-three", "unclear"),
                          source("board-four", "blocked"))
        self.assertEqual((state, settings.get(f"sources.{PACK}.state.state")), ("limited", "limited"))
        text = limited.fixed_text(PACK)
        self.assertTrue(text.startswith("Job sites that the search reads: 1. Passed their test: 1. Did not pass: 0. Not tested: 0. The search for DE counts as "
                                        "complete when 3 sites passed. You can go on now: the search uses each site that it reads and the "
                                        "jobs that you add yourself."), text)
        self.assertTrue(limited.search_runs(PACK))
        self.assertEqual(limited.trial(PACK), {"search": True, "works": True, "lead": None})  # no lead yet: the trial waits for one
        self.add(1, url=EMPLOYER)
        trial = limited.trial(PACK)
        self.assertEqual((trial["search"], trial["lead"]["company"], trial["lead"]["url"]), (True, "Clinic 1", EMPLOYER))
        self.assertIn("one application that stops before submission", limited.trial_line(PACK))

    def test_no_source_records_by_hand_only_and_the_score_check_stays_open_until_the_third_lead(self):
        state = self.save()
        self.assertEqual((state, settings.get(f"sources.{PACK}.state.state")), ("by hand only", "by hand only"))
        self.assertFalse(limited.search_runs(PACK))
        self.assertEqual(limited.score_check(PACK), ("open", 0))
        for number in (1, 2):
            self.add(number)
            self.assertEqual(limited.score_check(PACK), ("open", number))
            self.assertIn(f"({number} of 3)", limited.score_point(PACK))
        self.add(3)
        self.assertEqual(limited.score_check(PACK), ("by hand", 3))
        self.assertIsNone(limited.score_point(PACK))
        trial = limited.trial(PACK)
        self.assertEqual((trial["search"], trial["lead"]["company"]), (False, "Clinic 1"))
        self.assertTrue(limited.trial_line(PACK).startswith("no search"))


class FixedText(Case):
    def test_limited_names_each_site_to_read_with_its_reason(self):
        self.save(source("board-one"), source("board-two", "forbidden"), source("board-four", "blocked"),
                  source("board-five", "unclear"), source("board-six", works="needs a reader"), source("board-seven", works=False))
        lines = limited.fixed_text(PACK).splitlines()
        self.assertEqual(len(lines), 6)
        self.assertEqual(lines.pop(2), f"These sites did not pass their test: board-seven ({source_works.NO_CAUSE}). A search still "
                                       "reads them, but you can miss the jobs that only these sites have.")
        self.assertEqual(lines[1], "Sites to read yourself: board-two (the terms or the robots.txt forbid it); board-four (the site refused my "
                                   "request); board-five (the terms are unclear); board-six (the system has no working reader for it).")
        self.assertIn("switch its reader on with `/setup sources`", lines[2])
        self.assertEqual(lines[3], "To add a job, give me the employer and the title, the employer's link, or the text of the ad.")
        self.assertEqual(lines[4], "Try again later with `/setup sources`.")

    def test_by_hand_only_has_its_own_first_lines_and_the_same_rest(self):
        self.save(source("board-two", "forbidden"))
        settings.set(f"region.{PACK}.country_names", ["Germany"])
        lines = limited.fixed_text(PACK).splitlines()
        self.assertEqual(lines[0], "I found no job source for Germany that I am permitted to read and that works from this "
                                   "computer. The automatic search is off. Everything else works.")
        self.assertEqual(lines[1], "Sites to read yourself: board-two (the terms or the robots.txt forbid it).")
        self.assertEqual(len(lines), 5)

    def test_with_no_working_source_the_text_and_the_status_name_the_sources_that_a_search_still_reads(self):
        page = {"kind": "list", "link": "x"}
        self.save(source("board-one", works=False, page=page), source("board-two", works=False, page=page, name="Two"),
                  source("board-three", "forbidden", page=page))
        self.assertEqual((limited.state(PACK), limited.sources_on(PACK)), ("by hand only", 2))
        first = limited.fixed_text(PACK).splitlines()[0]
        self.assertNotIn("search is off", first)
        self.assertIn("A search still reads each source that is on, and it can find few ads. Everything else works.", first)
        self.assertEqual(self.run_tool("status").stdout.splitlines()[1],
                         "search: no source passed its test. A search still reads each source that is on, and it can find few ads.")
        # one rule: the score check and the trial run the same search
        self.assertTrue(limited.search_runs(PACK))
        self.assertEqual(limited.score_check(PACK), ("search", 0))
        self.assertEqual(limited.trial(PACK), {"search": True, "works": False, "lead": None})
        self.assertTrue(limited.trial_line(PACK).startswith("one search"))

    def test_two_sites_on_one_platform_say_why_they_count_as_one(self):
        items = [source("board-one"), source("board-two")]
        self.save(*items)
        self.assertNotIn("one platform", limited.fixed_text(PACK))
        self.save(*({**item, "platform": "One network"} for item in items))
        first = limited.fixed_text(PACK).splitlines()[0]
        self.assertTrue(first.startswith(source_works.count_line(sources.load(PACK))), first)
        self.assertIn("complete when 3 sites passed (sites on one platform count as one here, so you have 1).", first)

    def test_the_text_says_that_sites_with_low_scores_only_do_not_count(self):
        self.save(source("board-one", reached=False), source("board-two", reached=True), source("board-three"))
        self.assertEqual(limited.state(PACK), "limited")
        first = limited.fixed_text(PACK).splitlines()[0]
        self.assertIn("Sites that passed and gave only ads below the limit of a job card until now: 1. They do not count here.", first)
        self.assertNotIn("one platform", first)
        self.save(source("board-one", reached=False))
        self.assertEqual((limited.state(PACK), limited.works(PACK), limited.search_runs(PACK)), ("limited", True, True))

    def test_a_source_that_the_user_switched_on_is_no_site_to_read(self):
        on = source("board-two", "forbidden")
        on["status"]["pages"]["switched_on"] = True
        self.save(on)
        self.assertEqual(limited.fixed_text(PACK).splitlines()[1], "Sites to read yourself: none.")
        self.assertTrue(limited.search_runs(PACK))

    def test_a_ready_region_has_no_text(self):
        self.save(*(source(f"board-{n}", local=True, works=True) for n in range(3)))
        items = settings.get(f"sources.{PACK}.sources")
        for item in items:
            item["test"]["own_titles"] = True
        self.assertEqual(self.save(*items), "ready")
        self.assertEqual(limited.fixed_text(PACK), "")
        self.assertIsNone(limited.source_point(PACK))
        done = self.run_tool("text")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "the region is ready: this state has no text"))


class Leads(Case):
    def test_a_lead_is_one_line_that_the_search_reads(self):
        self.save()
        self.assertEqual(self.add(1, url=EMPLOYER, location="Town"), 1)
        self.assertEqual(self.add(2, text="Night shifts.\nApply by post."), 2)
        found = job_sources.inbox(settings.path("leads"), sources.load_all())
        self.assertEqual([(lead["company"], lead["title"], lead["url"], lead["jd"], lead["jd_format"]) for lead in found],
                         [("Clinic 1", "Nurse", EMPLOYER, None, "html"),
                          ("Clinic 2", "Nurse", None, "Night shifts.\nApply by post.", "text")])
        self.assertFalse(any("refused" in lead for lead in found))

    def test_a_link_to_a_source_that_is_off_is_saved(self):
        self.save(source("board-two", "forbidden"), source("board-one"))
        for number, url in enumerate(("http://board-two/ad/1", "http://de.board-two/ad/1", "http://board-one/ad/1"), 1):
            self.assertEqual(self.add(number, url=url), number)  # a person chose the job: each link is kept
        self.assertEqual([row["url"] for row in self.rows()], ["http://board-two/ad/1", "http://de.board-two/ad/1", "http://board-one/ad/1"])

    def test_the_page_of_a_link_is_read_by_the_page_reader_and_gives_its_visible_text(self):
        self.save(source("board-two", "unclear"))
        page = "<html><head><title>Nurse at Clinic 1</title></head><body><h1>Nurse</h1><p>Clinic 1, Town.</p></body></html>"
        asked = []

        def check(url):
            asked.append(url)
            return 200, page

        text = limited.read_link("http://board-two/ad/1", check)  # a board with the status unclear: the page reader decides
        self.assertEqual(asked, ["http://board-two/ad/1"])
        self.assertIn("Nurse", text)
        self.assertIn("Clinic 1, Town.", text)
        self.assertNotIn("<h1>", text)

    def test_a_page_that_the_page_reader_did_not_read_says_so_and_names_no_host(self):
        self.save()

        def refuses(url):
            raise PermissionError("robots.txt does not permit http://board-two/ad/1")

        for check in (refuses, lambda url: (404, "")):
            with self.assertRaises(limited.Unread) as caught:
                limited.read_link("http://board-two/ad/1", check)
            self.assertNotIn("board-two", str(caught.exception))
            self.assertIn("The link can still be saved", str(caught.exception))
        self.assertRaises(limited.LeadError, limited.read_link, "clinic-one/jobs", refuses)

    def test_a_link_that_is_no_web_address_is_not_saved(self):
        self.save()
        for url in ("clinic-one/jobs", "file:///etc/hosts", "javascript:alert(1)"):
            with self.assertRaises(limited.LeadError):
                self.add(1, url=url)
        self.assertFalse(os.path.exists(settings.path("leads")))

    def test_a_lead_needs_the_employer_and_the_title(self):
        self.save()
        for company, title in (("", "Nurse"), ("Clinic", " "), (None, None)):
            with self.assertRaises(limited.LeadError):
                limited.add_lead(company, title, url=EMPLOYER)

    def test_the_same_job_is_one_lead(self):
        self.save()
        self.add(1, url=EMPLOYER)
        self.assertEqual(limited.add_lead("clinic 1", "NURSE"), 1)
        self.assertEqual(limited.add_lead("Other", "Carer", url=EMPLOYER), 1)
        self.assertEqual(len(self.rows()), 1)

    def test_a_broken_line_of_the_file_does_not_count_and_a_line_with_a_link_to_a_source_that_is_off_counts(self):
        self.save(source("board-two", "forbidden"))
        os.makedirs(os.path.dirname(settings.path("leads")))
        with open(settings.path("leads"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"company": "A", "title": "Nurse", "url": "http://board-two/ad/1"}) + "\n")
            f.write(json.dumps(["no lead"]) + "\n" + json.dumps({"company": "B", "title": ""}) + "\n")
            f.write(json.dumps({"company": "C", "title": "Nurse"}) + "\n")
        self.assertEqual([lead["company"] for lead in limited.leads()], ["A", "C"])
        self.assertEqual(limited.score_check(PACK), ("open", 2))

    def test_the_score_check_takes_10_leads_at_most(self):
        self.save()
        for number in range(12):
            self.add(number)
        self.assertEqual(limited.score_check(PACK), ("by hand", 10))

    def test_with_a_search_the_score_check_uses_its_ads(self):
        self.save(source("board-one"))
        self.assertEqual(limited.score_check(PACK), ("search", 0))
        self.assertIsNone(limited.score_point(PACK))
        self.assertIn("(1 of 3)", limited.source_point(PACK))

    def test_the_two_empty_files_are_made_and_a_file_of_the_user_is_kept(self):
        self.save()
        self.add(1)
        self.assertEqual(limited.files(), ["processes"])
        self.assertEqual(os.path.getsize(settings.path("processes")), 0)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(limited.files(), [])


class Commands(Case):
    def test_the_lead_command_saves_and_says_the_count_against_3(self):
        self.save()
        note = os.path.join(self.my, "ad.txt")
        with open(note, "w", encoding="utf-8") as f:
            f.write("The text of the ad.")
        done = self.run_tool("lead", "--company", "Clinic 1", "--title", "Nurse", "--text-file", note)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "saved: 1 job added by hand. The score check is open (1 of 3)."))
        self.run_tool("lead", "--company", "Clinic 2", "--title", "Nurse")
        done = self.run_tool("lead", "--company", "Clinic 3", "--title", "Nurse", "--url", EMPLOYER)
        self.assertEqual(done.stdout.strip(), "saved: 3 jobs added by hand. The score check can run now, with 3 ads.")
        self.assertEqual(self.rows()[0]["jd"], "The text of the ad.")
        done = self.run_tool("lead", "--company", "clinic 3", "--title", "nurse")
        self.assertEqual(done.stdout.strip(), "not saved again, this job is there already: 3 jobs added by hand. "
                                              "The score check can run now, with 3 ads.")
        self.assertEqual(len(self.rows()), 3)

    def test_a_link_to_a_source_that_is_off_is_saved_by_the_command_and_a_text_that_is_no_link_gives_exit_1(self):
        self.save(source("board-two", "forbidden"))
        done = self.run_tool("lead", "--company", "Clinic", "--title", "Nurse", "--url", "http://board-two/ad/1")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "saved: 1 job added by hand. The score check is open (1 of 3)."))
        done = self.run_tool("link", "clinic-one/jobs")  # no request: the text is no web address
        self.assertEqual((done.returncode, done.stderr.strip()), (1, "setup_limited: the link is no web address"))

    def test_the_form_command_refuses_an_apply_page_on_a_site_of_a_source_that_is_off_and_asks_no_page(self):
        self.save(source("board-two", "forbidden"), source("board-one"))
        for url, code in (("http://board-two/apply/1", 1), ("http://de.board-two/apply/1", 1),
                          ("http://board-one/apply/1", 0), (EMPLOYER, 0), ("clinic-one/jobs", 1)):
            done = self.run_tool("form", url)  # no host of these names exists: a request would fail
            self.assertEqual(done.returncode, code, (url, done.stderr))
        self.assertEqual(done.stderr.strip(), "setup_limited: the link is no web address")
        done = self.run_tool("form", "http://board-two/apply/1")
        self.assertEqual(done.stderr.strip(), "setup_limited: " + limited.FORM_OFF)
        self.assertNotIn("board-two", done.stderr)

    def test_the_status_shows_each_open_point_with_the_count_against_3_and_no_value(self):
        self.save()
        self.run_tool("lead", "--company", "Clinic Secret", "--title", "Hidden Title", "--url", EMPLOYER)
        done = self.run_tool("status")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), [
            f"pack {PACK}: by hand only",
            "search: off",
            "jobs added by hand: 1",
            "trial: no search; one job added by hand and one application that stops before submission",
            "open points: 2",
            f"  - not enough job sources yet (0 of 3), pack {PACK}: run /setup sources",
            f"  - the score check is open (1 of 3), pack {PACK}: add a job by hand; it runs when the third arrives",
        ])
        for value in ("Secret", "Hidden", "clinic-one"):
            self.assertNotIn(value, done.stdout)

    def test_the_trial_command_gives_the_lead_or_exit_1(self):
        self.save()
        done = self.run_tool("trial")
        self.assertEqual(done.returncode, 1)
        self.assertIn("add one job by hand first", done.stderr)
        self.add(1, url=EMPLOYER)
        done = self.run_tool("trial")
        self.assertEqual(done.returncode, 0, done.stderr)
        answer = json.loads(done.stdout)
        self.assertEqual((answer["search"], answer["lead"]["company"], answer["stops"]), (False, "Clinic 1", "before submission"))

    def test_the_text_and_files_commands(self):
        self.save(source("board-one"))
        done = self.run_tool("text", PACK)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("Job sites that the search reads: 1."))
        done = self.run_tool("files")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "made: leads, processes"))
        self.assertEqual(self.run_tool("files").stdout.strip(), "made: nothing, each file is there")

    def test_a_wrong_command_and_a_missing_profile(self):
        self.assertEqual(self.run_tool("lead", "--company", "Clinic").returncode, 2)
        self.assertEqual(self.run_tool("other").returncode, 2)
        os.remove(os.path.join(self.my, "profile.json"))
        done = self.run_tool("status")
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main()
