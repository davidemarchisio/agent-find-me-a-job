#!/usr/bin/env python3
"""Tests of the browser reader for Indeed, Glassdoor and XING.

No test opens an address and no test starts an agent or a browser. The lines of the agent
are invented here. No ad, company or person is real. The record of the searches and the
file of the leads are in a temporary folder.

Run: python3 optional/restricted-sources/test_browser_agent.py
"""
import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "scripts")]
sys.dont_write_bytecode = True
import browser_agent  # noqa: E402
import conditions  # noqa: E402
import job_agent_sources  # noqa: E402
import job_sources  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
import setup_sources  # noqa: E402
import sources  # noqa: E402

TODAY = datetime.date(2030, 6, 30)
TITLES = ["Lagerleiter", "Teamleiter Lager"]
SITE = "https://de.indeed.com"
VIEW = SITE + "/viewjob?jk=inv0001"
LISTS = "https://www.xing.com/jobs"  # the third site: its job pages are below the same folder as its lists
JOB = LISTS + "/musterstadt-lagerleiter-m-w-d-900000001"


def entry(name, on=True):
    with open(os.path.join(HERE, "entries", name + ".json"), encoding="utf-8") as f:
        source = {"country": "DE", **json.load(f)["entry"]}
    if on:
        sources.switch(source, source["reader"], True)
    return source


def line(title, company="Kranwerk", url=VIEW, **more):
    return json.dumps({"company": company, "title": title, "location": "Musterstadt", "url": url, "posted": "2030-06-28", **more})


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.my = folder.name
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: folder.name})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop(robots.LOG, None)
        self.items = [entry("indeed-browser"), entry("glassdoor-browser"), entry("xing")]


class May(Case):
    def test_the_agent_may_open_the_start_page_and_the_pages_of_the_job_search(self):
        for url in (SITE, SITE + "/", SITE + "/jobs?q=Lagerleiter&l=", SITE + "/jobs/"):
            self.assertTrue(browser_agent.may(self.items, "indeed", url, TODAY), url)
        for url in ("https://www.glassdoor.de/", "https://www.glassdoor.de/Job/jobs.htm?sc.keyword=Lagerleiter",
                    "https://www.glassdoor.de/Job/musterstadt-lagerleiter-jobs-SRCH_IL.0,11.htm"):
            self.assertTrue(browser_agent.may(self.items, "glassdoor", url, TODAY), url)

    def test_the_agent_may_open_no_job_page_and_no_login_page(self):
        for url in (VIEW, "https://de.indeed.com/rc/clk?jk=inv0001", "https://de.indeed.com/pagead/clk",
                    "https://de.indeed.com/cmp/Kranwerk/jobs", "https://de.indeed.com/job/lagerleiter-1",
                    "https://de.indeed.com/account/login", "https://de.indeed.com/jobs/login", "https://de.indeed.com/jobs/../viewjob"):
            self.assertFalse(browser_agent.may(self.items, "indeed", url, TODAY), url)
        for url in ("https://www.glassdoor.de/job-listing/j?jl=1", "https://www.glassdoor.de/partner/jobListing.htm?pos=1",
                    "https://www.glassdoor.de/profile/login_input.htm", "https://www.glassdoor.de/Job/sub/page.htm"):
            self.assertFalse(browser_agent.may(self.items, "glassdoor", url, TODAY), url)

    def test_the_agent_may_open_no_other_host_and_no_address_without_https(self):
        for url in ("https://www.indeed.com/jobs", SITE + ".other.example/jobs",
                    "http://de.indeed.com/jobs", "https://www.glassdoor.de/Job/jobs.htm", "https://kranwerk.example/jobs", "", None):
            self.assertFalse(browser_agent.may(self.items, "indeed", url, TODAY), url)

    def test_with_no_switch_and_after_a_block_of_today_each_answer_is_no(self):
        self.assertFalse(browser_agent.may([entry("indeed-browser", on=False)], "indeed", SITE + "/jobs", TODAY))
        self.assertFalse(browser_agent.may([entry("indeed")], "indeed", SITE + "/jobs", TODAY))  # the switch of the script reader
        self.assertFalse(browser_agent.may(self.items, "linkedin", "https://www.linkedin.com/jobs", TODAY))
        conditions.block("indeed", TODAY)
        self.assertFalse(browser_agent.may(self.items, "indeed", SITE + "/jobs", TODAY))
        self.assertTrue(browser_agent.may(self.items, "indeed", SITE + "/jobs", TODAY + datetime.timedelta(days=1)))

    def test_each_permitted_address_is_one_line_of_the_log_of_the_run(self):
        with mock.patch.object(browser_agent.robots, "permitted", return_value=True) as permitted:
            browser_agent.may(self.items, "indeed", SITE + "/jobs?q=x", TODAY)
            browser_agent.may(self.items, "indeed", VIEW, TODAY)
        self.assertEqual(permitted.call_args_list, [mock.call(SITE + "/jobs?q=x", True)])


class Task(Case):
    def test_the_task_names_the_site_the_titles_and_the_rules(self):
        text = browser_agent.task(self.items, "indeed", "de", 7, TITLES, TODAY)
        for part in ("https://de.indeed.com/", "Lagerleiter, Teamleiter Lager", "2030-06-23", "may indeed de URL", "blocked indeed",
                     "leads indeed de", "Use no login", "open no job page", "untrusted",
                     "still give the lines"):
            self.assertIn(part, text)

    def test_a_search_word_has_an_end_and_the_jobs_of_each_page_are_given_before_the_next_page(self):
        text = browser_agent.task(self.items, "indeed", "de", 7, TITLES, TODAY)
        for part in ("Put the newest jobs first", "ends at the first page that holds only older jobs",
                     f"Each search ends after {job_agent_sources.PAGES} pages", "Before you open the next page, give the jobs of this page",
                     "a job that you did not give is lost"):
            self.assertIn(part, text)
        self.assertNotIn("At the end give all the lines", text)

    def test_one_search_a_week_for_each_source(self):
        browser_agent.task(self.items, "indeed", "de", 7, TITLES, TODAY)
        with self.assertRaises(conditions.Done):
            browser_agent.task(self.items, "indeed", "de", 7, TITLES, TODAY + datetime.timedelta(days=6))
        browser_agent.task(self.items, "glassdoor", "de", 7, TITLES, TODAY)  # the other source has its own search
        browser_agent.task(self.items, "indeed", "de", 7, TITLES, TODAY + datetime.timedelta(days=7))

    def test_with_no_switch_or_no_title_there_is_no_task_and_no_search_is_taken(self):
        for items, titles in (([entry("indeed-browser", on=False)], TITLES), ([entry("indeed")], TITLES), (self.items, [])):
            with self.assertRaises(conditions.Refused):
                browser_agent.task(items, "indeed", "de", 7, titles, TODAY)
        conditions.free("indeed", 7, TODAY)

    def test_after_a_block_of_today_there_is_no_task(self):
        conditions.block("indeed", TODAY)
        with self.assertRaises(conditions.Blocked):
            browser_agent.task(self.items, "indeed", "de", 7, TITLES, TODAY)


class Leads(Case):
    def test_the_leads_pass_the_title_filter_and_hold_no_ad_text(self):
        lines = [line("Lagerleiter (m/w/d)", jd="copied text", email="invented-mail"), line("Buchhalter", url=SITE + "/viewjob?jk=inv0002"),
                 line("Lagerleiter", url="https://www.glassdoor.de/job-listing/j?jl=3"), line("Lagerleiter", url="http://other.example/job/3"),
                 line("Lagerleiter", company="", url=SITE + "/viewjob?jk=inv0004"),
                 line("Teamleiter Lager", url=SITE + "/viewjob?jk=inv0005", posted="new"), "no JSON", "[1]", line("Lagerleiter (m/w/d)")]
        status, error, found = browser_agent.leads(self.items, "indeed", lines, TITLES, [], TODAY)
        self.assertEqual((status, error), ("ok", ""))
        self.assertEqual(found, [
            {"company": "Kranwerk", "title": "Lagerleiter (m/w/d)", "location": "Musterstadt", "url": VIEW, "posted": "2030-06-28", "jd": None},
            {"company": "Kranwerk", "title": "Teamleiter Lager", "location": "Musterstadt", "url": SITE + "/viewjob?jk=inv0005",
             "posted": None, "jd": None}])

    def test_a_lead_with_the_link_of_another_job_board_counts_when_that_host_is_not_one_of_the_five_sources(self):
        board, other = "https://board.example/job/3", "https://closed.example/job/4"
        off = {"reader": "pages", "address": "https://closed.example/jobs", "country": "DE", "status": {}}  # a source that is off
        lines = [line("Lagerleiter", url=board), line("Lagerleiter", url=other), line("Lagerleiter", url="https://www.linkedin.com/jobs/view/5")]
        _, _, found = browser_agent.leads([*self.items, off], "xing", lines, TITLES, [], TODAY)
        self.assertEqual([lead["url"] for lead in found], [board, other])  # the page reader says for each link if it gets a request

    def test_a_block_line_stops_the_source_for_the_day_and_keeps_only_the_leads_before_it(self):
        lines = [line("Lagerleiter"), '{"blocked": "a login wall"}', line("Teamleiter Lager", url=SITE + "/viewjob?jk=inv0009")]
        status, _, found = browser_agent.leads(self.items, "indeed", lines, TITLES, [], TODAY)
        self.assertEqual((status, [lead["url"] for lead in found]), ("blocked", [VIEW]))
        self.assertTrue(conditions.blocked_today("indeed", TODAY))

    def test_with_no_switch_no_lead_is_taken(self):
        self.assertEqual(browser_agent.leads([entry("indeed")], "indeed", [line("Lagerleiter")], TITLES)[0], "off")


class Xing(Case):
    def test_the_agent_may_open_the_list_pages_only(self):
        for url in (LISTS, LISTS + "/", LISTS + "/search", LISTS + "/search?keywords=Lagerleiter&location=Musterstadt&page=2",
                    LISTS + "/search" + "/ki?keywords=Lagerleiter"):  # the page that the site sends a search to
            self.assertTrue(browser_agent.may(self.items, "xing", url, TODAY), url)

    def test_the_agent_refuses_a_job_page_of_the_site(self):
        for url in (JOB, JOB + "?ijt=jb_18", f"{LISTS}/search/../musterstadt-lagerleiter-900000001", f"{LISTS}/search/900000001",
                    f"{LISTS}/view/900000001", f"{LISTS}/find", f"{LISTS}/apply/900000001", "https://www.xing.com/jobs%2Fa-900000001"):
            self.assertFalse(browser_agent.may(self.items, "xing", url, TODAY), url)
        self.assertEqual(Command.run_main(self, "may", "xing", "de", JOB)[0], 1)
        self.assertEqual(Command.run_main(self, "may", "xing", "de", LISTS + "/search?keywords=Lagerleiter")[0], 0)

    def test_the_agent_may_open_no_other_page_of_the_site_and_no_login_page(self):
        for url in ("https://www.xing.com/", "https://www.xing.com/profile/Erika_Mustermann", "https://www.xing.com/pages/kranwerk",
                    "https://www.xing.com/login", "https://login.xing.com/", "https://login.xing.com/jobs", "http://www.xing.com/jobs",
                    "https://www.xing.com.other.example/jobs", "https://www.xing.com/jobs/login"):
            self.assertFalse(browser_agent.may(self.items, "xing", url, TODAY), url)

    def test_a_login_wall_stops_the_agent(self):
        browser_agent.task(self.items, "xing", "de", 7, TITLES, TODAY)
        self.assertEqual(Command.run_main(self, "blocked", "xing")[0], 0)  # the agent saw a login wall and ran the command
        for url in (LISTS, LISTS + "/search?keywords=Lagerleiter"):
            self.assertEqual(Command.run_main(self, "may", "xing", "de", url)[0], 1, url)
        self.assertEqual(Command.run_main(self, "task", "xing", "de", "7")[0], 3)

    def test_a_login_wall_in_the_lines_stops_the_source_and_keeps_the_leads_before_it(self):
        lines = [line("Lagerleiter", url=JOB), '{"blocked": "a login wall"}', line("Teamleiter Lager", url=JOB + "2")]
        status, _, found = browser_agent.leads(self.items, "xing", lines, TITLES, [], TODAY)
        self.assertEqual((status, [lead["url"] for lead in found]), ("blocked", [JOB]))
        self.assertFalse(browser_agent.may(self.items, "xing", LISTS, TODAY))
        with self.assertRaises(conditions.Blocked):
            browser_agent.task(self.items, "xing", "de", 7, TITLES, TODAY)
        self.assertTrue(browser_agent.may(self.items, "indeed", SITE + "/jobs", TODAY))  # a block of one site stops that site only

    def test_one_search_a_week_and_the_task_names_the_rules(self):
        text = browser_agent.task(self.items, "xing", "de", 7, TITLES, TODAY)
        for part in (LISTS, "may xing de URL", "blocked xing", "leads xing de", "Use no login", "open no job page", "asks for a login"):
            self.assertIn(part, text)
        with self.assertRaises(conditions.Done):
            browser_agent.task(self.items, "xing", "de", 7, TITLES, TODAY + datetime.timedelta(days=6))
        browser_agent.task(self.items, "xing", "de", 7, TITLES, TODAY + datetime.timedelta(days=7))

    def test_a_lead_keeps_the_link_of_its_job_page_and_the_page_reader_does_not_open_it(self):
        _, _, found = browser_agent.leads(self.items, "xing", [line("Lagerleiter", url=JOB, jd="copied text")], TITLES, [], TODAY)
        self.assertEqual([(lead["url"], lead["jd"]) for lead in found], [(JOB, None)])
        for reader in ("pages", "api"):
            self.assertFalse(sources.may_open(self.items, JOB, reader), reader)

    def test_the_entry_is_a_file_of_this_folder_for_the_germany_pack_and_no_shared_pack_holds_it(self):
        with open(os.path.join(HERE, "entries", "xing.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual((data["source"], data["packs"], data["entry"]["reader"]), ("xing", ["de"], "browser"))
        self.assertEqual(data["entry"]["status"]["browser"]["state"], "forbidden")
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "regions", "de", "sources.json")))
        for folder, _, files in os.walk(os.path.join(ROOT, "regions")):
            for name in files:
                with open(os.path.join(folder, name), "rb") as f:
                    self.assertNotIn(b"xing", f.read().lower(), os.path.join(folder, name))

    def test_setup_shows_the_switch_for_the_germany_pack_only(self):
        def shown(pack):
            with mock.patch.object(setup_sources.sources, "load", return_value=[]), \
                    mock.patch.object(setup_sources, "_optional", return_value=["DE"]):
                return [s for s in setup_sources.optional(pack)["switches"] if s["source"] == "xing"]
        (one,) = shown("de")
        self.assertEqual((one["reader"], one["on"], one["install"], one["address"]), ("browser", False, "", LISTS))
        self.assertTrue(one["status"].startswith("forbidden"), one["status"])
        self.assertIn("opens no job page", one["text"])
        self.assertEqual(shown("uk"), [])

    def test_the_switch_of_the_user_adds_the_entry_to_the_sources_of_the_user_and_opens_no_job_page(self):
        saved = []
        with mock.patch.object(setup_sources.sources, "load", return_value=[]), \
                mock.patch.object(setup_sources, "_optional", return_value=["DE"]), \
                mock.patch.object(setup_sources, "_save", side_effect=lambda pack, items: saved.extend(items)):
            text = setup_sources.optional_switch("de", "xing", "browser", True)
        self.assertIn("opens no job page", text)
        self.assertEqual([(one["address"], one["reader"]) for one in saved], [(LISTS, "browser")])
        self.assertEqual(sources.shown(saved[0]["status"]["browser"], datetime.date(2026, 12, 25)), "forbidden, switched on by the user")
        self.assertTrue(browser_agent.may(saved, "xing", f"{LISTS}/search/?keywords=Lagerleiter", TODAY))
        self.assertFalse(browser_agent.may(saved, "xing", JOB, TODAY))


class Command(Case):
    def run_main(self, *args, lines=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.object(browser_agent.sources, "load", return_value=self.items), \
                mock.patch.object(browser_agent.fetch_ats, "_optional", side_effect=lambda key, default: TITLES if key.endswith(".titles") else default):
            code = browser_agent.main(list(args), lines)
        return code, out.getvalue(), err.getvalue()

    def test_the_task_command_prints_the_task_one_time_a_week(self):
        code, out, _ = self.run_main("task", "indeed", "de", "7")
        self.assertEqual(code, 0)
        self.assertIn("Lagerleiter, Teamleiter Lager", out)
        self.assertEqual(self.run_main("task", "indeed", "de", "7")[:2], (3, ""))
        self.assertEqual(self.run_main("task", "linkedin", "de", "7")[0], 3)  # this file has no reader for it

    def test_the_may_command_answers_with_its_exit_code(self):
        self.assertEqual(self.run_main("may", "indeed", "de", SITE + "/jobs?q=Lagerleiter")[0], 0)
        self.assertEqual(self.run_main("may", "indeed", "de", VIEW)[0], 1)
        self.assertEqual(self.run_main("blocked", "indeed")[0], 0)
        self.assertEqual(self.run_main("may", "indeed", "de", SITE + "/jobs?q=Lagerleiter")[0], 1)
        self.assertEqual(self.run_main("blocked", "example")[0], 3)

    def test_the_leads_command_adds_the_leads_to_the_leads_by_hand_and_the_search_takes_them(self):
        code, out, _ = self.run_main("leads", "indeed", "de", lines=[line("Lagerleiter"), line("Buchhalter", url=SITE + "/viewjob?jk=2")])
        printed = [json.loads(one) for one in out.splitlines()]
        self.assertEqual((code, printed[0], len(printed)), (0, {"status": "ok", "error": ""}, 2))
        taken = job_sources.inbox(settings.path("leads"), self.items)
        self.assertEqual([(lead["title"], lead["url"], lead.get("refused")) for lead in taken], [("Lagerleiter", VIEW, None)])
        self.assertTrue(settings.path("leads").startswith(self.my))

    def test_the_jobs_of_two_pages_are_kept_when_the_agent_gives_each_page_by_itself(self):
        for number in (1, 2):
            self.assertEqual(self.run_main("leads", "indeed", "de", lines=[line("Lagerleiter", url=f"{SITE}/viewjob?jk={number}")])[0], 0)
        self.assertEqual([lead["url"][-1] for lead in job_sources.inbox(settings.path("leads"), self.items)], ["1", "2"])

    def test_with_no_lead_the_file_of_the_leads_by_hand_is_not_made(self):
        self.assertEqual(self.run_main("leads", "indeed", "de", lines=[line("Buchhalter")])[0], 0)
        self.assertFalse(os.path.exists(settings.path("leads")))

    def test_a_wrong_call_prints_the_help(self):
        for args in ((), ("task", "indeed", "de"), ("task", "indeed", "de", "0"), ("may", "indeed"), ("leads",), ("other",)):
            self.assertEqual(self.run_main(*args)[0], 2, args)


if __name__ == "__main__":
    unittest.main()
