#!/usr/bin/env python3
"""Tests of the script reader for Indeed, Glassdoor and LinkedIn, and of its install step.

No test opens an address and no test needs the library: a stand-in takes its place, with
answers in the form of the answers of the library. No ad, company or person is real. The
record of the searches is in a temporary folder.

Run: python3 optional/restricted-sources/test_script_reader.py
"""
import ast
import contextlib
import datetime
import inspect
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "scripts")]
sys.dont_write_bytecode = True
import conditions  # noqa: E402
import glassdoor  # noqa: E402
import indeed  # noqa: E402
import install_script_reader  # noqa: E402
import robots  # noqa: E402
import script_reader  # noqa: E402
import settings  # noqa: E402
import setup_sources  # noqa: E402
import sources  # noqa: E402

TODAY = datetime.date(2030, 6, 30)
TITLES = ["Lagerleiter", "Teamleiter Lager"]
VIEW = "https://de.indeed.com/viewjob?jk=inv0001"
LIBRARY = "job" + "spy"  # the import name of the library


def job(key, title, company, **more):
    """One job in the form of a record of the library, with fields that the reader must drop."""
    return {"id": "in-" + key, "site": "indeed", "job_url": "https://de.indeed.com/viewjob?jk=" + key, "title": title,
            "company": company, "location": "Musterstadt, Germany", "date_posted": datetime.date(2030, 6, 28),
            "description": "<p>Sie leiten das Lager.</p>", "emails": ["invented-mail"], "company_url": "https://kranwerk.example",
            "job_url_direct": "https://kranwerk.example/jobs/1", **more}


class Answer:
    """An answer in the form of the table of the library."""

    def __init__(self, *jobs, error=None, source="indeed", warnings=()):
        self.jobs = list(jobs)
        self.attrs = {"errors": {source: error} if error else {}, "warnings": {source: list(warnings)} if warnings else {}}

    def to_dict(self, form):
        assert form == "records"
        return self.jobs


FIRST = Answer(job("inv0001", "Lagerleiter (m/w/d)", "Kranwerk"), job("inv0002", "Buchhalter", "Nordhafen Umschlag Betrieb"),
               job("inv0003", "Lagerleiter", float("nan")), job("inv0004", "Lagerleiter", "Kranwerk", job_url="https://other.example/1"),
               "no job")
SECOND = Answer(job("inv0001", "Lagerleiter (m/w/d)", "Kranwerk"),
                job("inv0005", "Teamleiter Lager", "Nordhafen Umschlag Betrieb", date_posted=None, description=None, location=None))


def library(*answers):
    """A stand-in for the library: fixed answers, one for each call. It keeps the options of each call."""
    left, calls = list(answers), []

    def scrape(**options):
        calls.append(options)
        return left.pop(0) if left else Answer()

    load = lambda: (scrape, {"germany", "usa"})  # noqa: E731
    load.calls = calls
    return load


def entry(name, on=True):
    with open(os.path.join(HERE, "entries", name + ".json"), encoding="utf-8") as f:
        source = {"country": "DE", **json.load(f)["entry"]}
    if on:
        sources.switch(source, source["reader"], True)
    return source


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: folder.name})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop(robots.LOG, None)
        self.items, self.waits, self.environ = [entry("indeed"), entry("glassdoor")], [], {}

    def search(self, load, source="indeed", titles=TITLES, **values):
        more = {"library": load, "today": TODAY, "sleep": self.waits.append, "environ": self.environ, "names": ["Deutschland", "Germany"]}
        return script_reader.search(source, self.items, titles, 3, **{**more, **values})


class Search(Case):
    def test_the_search_gives_the_jobs_that_pass_the_title_filter_with_six_fields(self):
        status, error, leads = self.search(library(FIRST, SECOND))
        self.assertEqual((status, error), ("ok", ""))
        self.assertEqual(leads, [
            {"company": "Kranwerk", "title": "Lagerleiter (m/w/d)", "location": "Musterstadt, Germany", "url": VIEW,
             "posted": "2030-06-28", "jd": "<p>Sie leiten das Lager.</p>"},
            {"company": "Nordhafen Umschlag Betrieb", "title": "Teamleiter Lager", "location": "",
             "url": "https://de.indeed.com/viewjob?jk=inv0005", "posted": None, "jd": None}])
        self.assertNotIn("invented-mail", json.dumps(leads))  # no contact data of an ad

    def test_a_pack_with_no_country_name_of_the_library_is_searched_by_its_country_code(self):
        self.assertEqual(self.search(library(), names=["Vereinigtes Land"], codes=["XX"])[:2],
                         ("failed", "the library knows no country of this pack"))  # it takes no search of the day
        load = library(FIRST)
        self.assertEqual(self.search(load, titles=TITLES[:1], names=[], codes=["XX", "us", "DE"])[0], "ok")
        self.assertEqual([call["country_indeed"] for call in load.calls], ["usa"])  # one country: the first that the library knows

    def test_one_call_for_each_title_and_one_call_is_one_page_of_the_library(self):
        load = library(FIRST, SECOND)
        self.search(load)
        self.assertEqual([call["search_term"] for call in load.calls], TITLES)
        for call in load.calls:
            self.assertEqual((call["site_name"], call["country_indeed"], call["results_wanted"], call["hours_old"]),
                             ("indeed", "germany", script_reader.ROWS, 72))
            self.assertIs(call["fetch_description"], True)  # the ad texts of a list: Glassdoor gives them in no other way
            self.assertNotIn("location", call)  # this site is asked with the country only
        self.assertEqual(self.waits, [conditions.WAIT])  # between the two calls

    def test_the_search_of_the_second_site_carries_the_place_of_the_pack(self):
        load = library(FIRST)
        self.search(load, source="glassdoor", titles=TITLES[:1])  # the library asks the site for the place in each case
        self.assertEqual([(call["site_name"], call["location"], call["results_wanted"]) for call in load.calls],
                         [("glassdoor", "Germany", script_reader.ROWS)])
        self.assertNotIn("offset", load.calls[0])
        self.assertIs(load.calls[0]["fetch_description"], True)
        conditions.check_options(load.calls[0])

    def test_no_proxy_option_and_no_login_option_is_passed(self):
        load = library(FIRST, SECOND)
        self.search(load)
        passed = {name for call in load.calls for name in call}
        self.assertEqual(passed, {"site_name", "search_term", "country_indeed", "results_wanted", "hours_old",
                                  "description_format", "fetch_description", "verbose"})
        for name in ("proxies", "ca_cert", "user_agent"):
            self.assertNotIn(name, passed)
        with self.assertRaises(conditions.Refused):
            conditions.check_options(["proxies"])
        with open(os.path.join(HERE, "script_reader.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        words = {word.arg for node in ast.walk(tree) if isinstance(node, ast.Call) for word in node.keywords}
        keys = {key.value for node in ast.walk(tree) if isinstance(node, ast.Dict) for key in node.keys if isinstance(key, ast.Constant)}
        self.assertFalse({"proxies", "proxy"} & (words | keys))

    def test_a_proxy_of_the_environment_is_removed_before_the_library_loads(self):
        self.environ["ALL_PROXY"] = "http://other.example:1"

        def load():
            self.assertEqual(self.environ, {})
            return library(FIRST)()
        self.assertEqual(self.search(load)[0], "ok")

    def test_a_proxy_of_the_environment_does_not_reach_the_library(self):
        for name in ("HTTPS_PROXY", "http_proxy", "ALL_PROXY", "KEPT"):
            self.environ[name] = "http://other.example:1"
        self.search(library(FIRST))
        self.assertEqual(list(self.environ), ["KEPT"])

    def test_a_refusal_of_the_site_stops_the_source_for_the_day(self):
        for code in (401, 403, 429):
            with self.subTest(code=code):
                self.setUp()
                load = library(Answer(job("inv0001", "Lagerleiter", "Kranwerk"),
                                      error=f"response status code {code} (blocked: use a proxy)"))
                status, error, leads = self.search(load)
                self.assertEqual((status, len(leads), len(load.calls)), ("blocked", 1, 1))  # no call for the second title
                self.assertNotIn("proxy", error)
                self.assertTrue(conditions.blocked_today("indeed", TODAY))
                again = library(FIRST)
                self.assertEqual(self.search(again)[0], "blocked")
                self.assertEqual(again.calls, [])

    def test_each_other_error_of_the_library_ends_the_search_and_its_text_is_not_passed_on(self):
        load = library(Answer(error="API error: a part of a page"), SECOND)
        self.assertEqual(self.search(load), ("failed", "the library reported an error", []))
        self.assertEqual(len(load.calls), 1)
        self.assertFalse(conditions.blocked_today("indeed", TODAY))
        self.assertEqual(self.search(library(FIRST))[0], "done")  # the search of the day is taken: no new try

    def test_an_error_inside_the_library_fails_the_search(self):
        def broken():
            def scrape(**options):
                raise RuntimeError("inside the library")
            return scrape, {"germany"}
        self.assertEqual(self.search(broken), ("failed", "RuntimeError", []))

    def test_one_search_a_day_for_each_source_and_the_second_loads_no_library(self):
        self.assertEqual(self.search(library(FIRST, SECOND))[0], "ok")
        again = mock.Mock(side_effect=AssertionError("the library is not loaded"))
        self.assertEqual(self.search(again)[0], "done")
        other = library(Answer(job("x", "Lagerleiter", "Kranwerk", job_url="https://www.glassdoor.de/job-listing/j?jl=1"), source="glassdoor"))
        status, _, leads = self.search(other, source="glassdoor")  # the other source has its own search
        self.assertEqual((status, [lead["url"] for lead in leads]), ("ok", ["https://www.glassdoor.de/job-listing/j?jl=1"]))
        self.assertEqual(other.calls[0]["site_name"], "glassdoor")

    def test_with_no_switch_there_is_no_call_and_no_search_is_taken(self):
        self.items = [entry("indeed", on=False), entry("indeed-browser"), entry("glassdoor")]
        load = library(FIRST)
        self.assertEqual(self.search(load)[0], "off")  # the switch of the browser reader or of the other source is not this switch
        self.assertEqual(load.calls, [])
        conditions.free("indeed", 1, TODAY)  # no search was taken

    def test_a_source_of_another_reader_is_refused(self):
        self.assertEqual(self.search(library(FIRST), source="xing")[0], "off")
        self.assertEqual(self.search(library(FIRST), source="linkedin")[0], "off")  # its entry is not in the pack here

    def test_a_pack_with_no_country_of_the_library_and_a_profile_with_no_title_take_no_search(self):
        load = library(FIRST)
        self.assertEqual(self.search(load, names=["Atlantis"])[0], "failed")
        self.assertEqual(self.search(load, titles=[])[0], "failed")
        self.assertEqual(load.calls, [])
        conditions.free("indeed", 1, TODAY)

    def test_a_library_that_is_not_installed_fails_with_the_install_step_and_takes_no_search(self):
        with mock.patch.object(script_reader.importlib.metadata, "version", side_effect=script_reader.importlib.metadata.PackageNotFoundError):
            status, error, _ = self.search(script_reader._library)
        self.assertEqual(status, "failed")
        self.assertIn("install_script_reader.py run", error)  # the command that installs, not the one that only says the state
        conditions.free("indeed", 1, TODAY)

    def test_another_version_of_the_library_is_refused_before_its_import(self):
        with mock.patch.object(script_reader.importlib.metadata, "version", return_value="0.0.1"), \
                mock.patch.dict(sys.modules, {LIBRARY: None}):  # an import would raise here
            status, error, _ = self.search(script_reader._library)
        self.assertEqual(status, "failed")
        self.assertIn("another version", error)


class Paged(Case):
    """LinkedIn: the library makes one request for each ad text, so one call is one small page."""

    def setUp(self):
        super().setUp()
        self.items.append(entry("linkedin"))

    def page(self, first, count, **more):
        jobs = [job(str(number), "Lagerleiter", "Kranwerk", job_url="https://www.linkedin.com/jobs/view/%d" % number)
                for number in range(first, first + count)]
        return Answer(*jobs, source="linkedin", **more)

    def test_one_call_is_one_page_with_the_place_and_the_ad_texts_and_the_last_page_ends_a_title(self):
        load = library(self.page(1, script_reader.PAGE), self.page(11, 3), self.page(21, 0))
        status, error, leads, left = script_reader.reach("linkedin", self.items, TITLES, 3, library=load, today=TODAY,
                                                         sleep=self.waits.append, environ=self.environ, names=["Deutschland", "Germany"])
        self.assertEqual((status, error, len(leads), left), ("ok", "", 13, []))
        self.assertEqual([(call["search_term"], call["offset"]) for call in load.calls],
                         [(TITLES[0], 0), (TITLES[0], script_reader.PAGE), (TITLES[1], 0)])
        for call in load.calls:
            self.assertEqual((call["site_name"], call["location"], call["results_wanted"], call["hours_old"]),
                             ("linkedin", "Germany", script_reader.PAGE, 72))
            self.assertIs(call["fetch_description"], True)
            conditions.check_options(call)
        self.assertEqual(self.waits, [conditions.SLOW] * 2)

    def test_with_the_ad_texts_off_the_library_reads_the_lists_only(self):
        load = library(self.page(1, 2))
        self.search(load, source="linkedin", titles=TITLES[:1], texts=False)
        self.assertEqual([call["fetch_description"] for call in load.calls], [False])
        conditions.check_options(load.calls[0])

    def test_a_title_has_a_limit_of_jobs(self):
        load = library(*(self.page(1 + 10 * number, script_reader.PAGE) for number in range(9)))
        self.search(load, source="linkedin", titles=TITLES[:1])
        self.assertEqual(len(load.calls), script_reader.PAGED_ROWS // script_reader.PAGE)

    def test_a_refusal_for_one_ad_text_stops_the_source_and_names_the_status(self):
        load = library(self.page(1, script_reader.PAGE, warnings=["job 3: response status code 429 (blocked: use a proxy)"]))
        status, error, leads = self.search(load, source="linkedin")
        self.assertEqual((status, len(leads), len(load.calls)), ("blocked", script_reader.PAGE, 1))  # no next page, no next title
        self.assertIn("status 429", error)
        self.assertNotIn("proxy", error)
        self.assertTrue(conditions.blocked_today("linkedin", TODAY))

    def test_too_many_requests_for_a_list_gets_one_wait_and_one_new_try_and_the_second_is_a_block(self):
        many = Answer(error="response status code 429 (blocked: use a proxy)", source="linkedin")
        load = library(many, self.page(1, 2), many)
        status, error, leads = self.search(load, source="linkedin")
        self.assertEqual((status, len(leads), len(load.calls)), ("blocked", 2, 3))  # the second 429 of the search: no new try
        self.assertEqual(load.calls[0], load.calls[1])  # the same call one more time
        self.assertEqual(self.waits, [conditions.RATE_WAIT, conditions.SLOW])
        self.assertIn("status 429", error)
        self.setUp()
        load = library(Answer(error="response status code 403 (blocked: use a proxy)", source="linkedin"))
        self.assertEqual((self.search(load, source="linkedin")[0], len(load.calls)), ("blocked", 1))  # 403: no new try

    def test_an_error_that_is_no_refusal_leaves_the_titles_that_were_not_reached(self):
        load = library(self.page(1, 2), Answer(error="unexpected page with no jobs (blocked?)", source="linkedin"))
        status, _, leads, left = script_reader.reach("linkedin", self.items, [*TITLES, "Leiter Lagerlogistik"], 3, library=load,
                                                     today=TODAY, sleep=self.waits.append, environ=self.environ, names=["Germany"])
        self.assertEqual((status, len(leads), left), ("failed", 2, [TITLES[1], "Leiter Lagerlogistik"]))
        self.assertFalse(conditions.blocked_today("linkedin", TODAY))

    def test_a_library_that_is_not_installed_leaves_each_title_and_takes_no_search(self):
        def load():
            raise ImportError(script_reader.INSTALL)
        self.assertEqual(script_reader.reach("linkedin", self.items, TITLES, 3, library=load, today=TODAY, environ=self.environ)[::3],
                         ("failed", TITLES))
        conditions.free("linkedin", 1, TODAY)


class Command(Case):
    def run_main(self, module, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = script_reader.main(module.SOURCE, list(args))
        return code, out.getvalue(), err.getvalue()

    def test_the_search_prints_one_status_line_and_one_line_for_each_job_and_waits(self):
        lead = {"company": "Kranwerk", "title": "Lagerleiter", "location": "", "url": VIEW, "posted": None, "jd": None}
        for module in (indeed, glassdoor):
            with mock.patch.object(script_reader.sources, "load", return_value=self.items), \
                    mock.patch.object(script_reader.time, "sleep") as sleep, \
                    mock.patch.object(script_reader, "search", return_value=("ok", "", [lead])) as search:
                code, out, _ = self.run_main(module, "search", "de", "3")
            self.assertEqual((code, [json.loads(line) for line in out.splitlines()]), (0, [{"status": "ok", "error": ""}, lead]))
            self.assertEqual((search.call_args.args[0], search.call_args.args[3]), (module.SOURCE, 3))
            self.assertEqual(sleep.call_args_list, [mock.call(conditions.WAIT)])

    def test_the_read_of_one_page_is_always_refused_with_no_request(self):
        with mock.patch.object(script_reader, "search", side_effect=AssertionError):
            self.assertEqual(self.run_main(indeed, "page", VIEW)[0], 3)  # exit 3: the search of the system reads "refused"

    def test_a_wrong_call_prints_the_help(self):
        for args in ((), ("search", "de"), ("search", "de", "0"), ("page",), ("other", "x")):
            self.assertEqual(self.run_main(indeed, *args)[0], 2, args)

    def test_the_search_of_the_system_finds_the_file_of_each_source_by_its_name(self):
        for name in script_reader.SOURCES:
            self.assertTrue(os.path.isfile(os.path.join(HERE, name + ".py")))
            self.assertIn(name, sources.RESTRICTED)


class Install(Case):
    def test_the_dependency_list_names_the_library_one_time_with_a_fixed_version(self):
        with open(script_reader.REQUIREMENTS, encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip() and not line.startswith("#")]
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r"^python-%s==\d+\.\d+\.\d+$" % LIBRARY)
        self.assertEqual(script_reader.pinned(), lines[0].split("==")[1])
        with open(os.path.join(HERE, "THIRD-PARTY.md"), encoding="utf-8") as f:
            notice = f.read()
        self.assertIn("version " + script_reader.pinned(), notice)
        self.assertIn("MIT License", notice)

    def test_the_library_is_installed_only_with_the_switch_of_a_script_reader(self):
        run = mock.Mock(return_value=mock.Mock(returncode=0))
        cases = (([], 3), ([entry("indeed", on=False), entry("glassdoor", on=False), entry("linkedin", on=False)], 3),
                 ([entry("indeed-browser"), entry("glassdoor-browser")], 3),  # a browser reader needs no library
                 ([entry("glassdoor")], 0), ([entry("indeed")], 0), ([entry("linkedin")], 0))
        for items, code in cases:
            run.reset_mock()
            self.assertEqual(install_script_reader.install(items, run, lambda: False)[0], code)
            self.assertEqual(run.call_count, 1 if code == 0 else 0)
        command = run.call_args.args[0]
        self.assertEqual(command[1:5], ["-m", "pip", "install", "--requirement"])
        self.assertEqual(command[5], script_reader.REQUIREMENTS)
        self.assertEqual(run.call_args.kwargs, {"stdin": subprocess.DEVNULL})

    def test_an_installed_library_is_not_installed_again_and_a_failed_install_is_reported(self):
        run = mock.Mock(return_value=mock.Mock(returncode=1))
        self.assertEqual(install_script_reader.install([entry("indeed")], run, lambda: True)[0], 0)
        run.assert_not_called()
        self.assertEqual(install_script_reader.install([entry("indeed")], run, lambda: False)[0], 1)

    def test_the_state_command_installs_nothing(self):
        self.assertEqual(install_script_reader.state([], lambda: False), "no switch")
        self.assertEqual(install_script_reader.state([entry("indeed")], lambda: False), "needed")
        self.assertEqual(install_script_reader.state([entry("indeed")], lambda: True), "installed")

    def test_the_command_says_the_state_and_installs_only_with_the_word_run(self):
        def main(*args, items=()):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
                    mock.patch.object(install_script_reader.sources, "load_all", return_value=list(items)), \
                    mock.patch.object(install_script_reader, "_installed", return_value=False), \
                    mock.patch.object(install_script_reader.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
                code = install_script_reader.main(list(args))
            return code, out.getvalue().strip(), run.call_count
        self.assertEqual(main(), (0, "no switch", 0))
        self.assertEqual(main(items=[entry("indeed")]), (0, "needed", 0))
        self.assertEqual(main("run")[::2], (3, 0))
        self.assertEqual(main("run", items=[entry("indeed")]), (0, "the library is installed", 1))
        self.assertEqual(main("other")[::2], (2, 0))
        self.assertTrue(callable(sources.load_all))

    def test_the_options_of_a_search_are_options_of_the_installed_library(self):
        try:
            scrape, countries = script_reader._library()
        except ImportError:
            self.skipTest("the library is not installed: it is installed only with the switch")
        load = library(FIRST)
        self.search(load)
        self.assertLessEqual(set(load.calls[0]), set(inspect.signature(scrape).parameters))
        self.assertIn("germany", countries)

    def test_the_germany_pack_names_its_country_in_the_way_of_the_library(self):
        with open(os.path.join(ROOT, "regions", "de", "region.json"), encoding="utf-8") as f:
            names = [name.lower() for name in json.load(f)["country_names"]]
        self.assertIn("germany", names)  # the value of the library for this country, read in its version 1.5.0

    def test_the_base_install_has_no_import_of_the_library_and_does_not_name_it(self):
        listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, capture_output=True,
                                check=True).stdout.decode().split("\0")
        base = [path for path in listed if path and not path.startswith("optional/") and os.path.isfile(os.path.join(ROOT, path))]
        self.assertGreater(len(base), 100)
        for path in base:
            with open(os.path.join(ROOT, path), "rb") as f:
                text = f.read().decode("utf-8", "replace")
            if path == "scripts/scan-exceptions.json":  # the list of the strings that the base install must not hold
                continue
            self.assertNotIn(LIBRARY, text.lower(), path)

    def test_in_this_folder_only_the_script_reader_imports_the_library_and_only_inside_a_function(self):
        for name in sorted(n for n in os.listdir(HERE) if n.endswith(".py")):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            at_top = {alias.name.split(".")[0] for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
                      for alias in ([ast.alias(node.module or "")] if isinstance(node, ast.ImportFrom) else node.names)}
            anywhere = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
            self.assertNotIn(LIBRARY, at_top, name)
            self.assertEqual(LIBRARY in anywhere, name == "script_reader.py", name)


class Entries(Case):
    def switches(self, pack):
        with mock.patch.object(setup_sources.sources, "load", return_value=[]), \
                mock.patch.object(setup_sources, "_optional", return_value=["DE"]):
            return {(s["source"], s["reader"]): s for s in setup_sources.optional(pack)["switches"] if s["source"] in script_reader.SOURCES}

    def test_setup_shows_each_reader_off_and_forbidden_and_names_the_install_step_for_a_script_reader_only(self):
        shown = self.switches("de")
        self.assertEqual(sorted(shown), [("glassdoor", "api"), ("glassdoor", "browser"), ("indeed", "api"), ("indeed", "browser"),
                                         ("linkedin", "api")])
        for (source, reader), one in shown.items():
            self.assertFalse(one["on"])
            self.assertTrue(one["status"].startswith("forbidden"), one["status"])
            self.assertEqual(one["install"], "install_script_reader.py" if reader == "api" else "")

    def test_before_the_switch_of_the_first_script_reader_setup_names_the_connector_and_the_alert_emails(self):
        shown = self.switches("de")
        first = shown[("indeed", "api")]["first"]
        self.assertIn("own connector", first)
        self.assertIn("alert emails", first)
        self.assertIn("by hand", first)
        self.assertEqual([one["first"] for key, one in shown.items() if key != ("indeed", "api")], ["", "", "", ""])

    def test_a_pack_of_another_country_gets_only_the_reader_that_has_one_address_for_each_country(self):
        self.assertEqual(sorted(self.switches("uk")), [("indeed", "api"), ("linkedin", "api")])

    def test_no_shared_pack_holds_an_entry_of_these_readers(self):
        for folder, _, files in os.walk(os.path.join(ROOT, "regions")):
            for name in files:
                if name == "sources.json":
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        for source in json.load(f).get("sources", []):
                            host = (sources._host(source.get("address")) or "").split(".")
                            if set(host) & set(script_reader.SOURCES):
                                self.assertEqual(source["reader"], "hand", folder)


if __name__ == "__main__":
    unittest.main()
