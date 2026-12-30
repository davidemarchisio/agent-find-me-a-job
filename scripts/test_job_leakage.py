#!/usr/bin/env python3
"""Tests of the leakage sample (scripts/job_leakage.py), in a personal folder that each test makes new.

No test opens an address and no test starts an agent. Each host is under the reserved domain .example,
each employer is one of the invented values and each role is invented.

Run: python3 scripts/test_job_leakage.py
"""
import datetime as dt
import json
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_leakage  # noqa: E402
import job_state  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402
from test_job_flags import make_person  # noqa: E402

MONDAY = dt.date(2030, 6, 3)
ON = {"search.leakage_sample": 3}


def status(state, **more):
    return {"state": state, "quote": "The deciding sentence.", "link": "https://terms.example/", "read": "2030-06-01", **more}


def source(name, reader="pages", browser="allowed", host=None, **more):
    """One source that the search reads with reader. browser: the state of its status for an agent in a browser."""
    statuses = {reader: status("allowed")}
    if browser:
        statuses["browser"] = browser if isinstance(browser, dict) else status(browser)
    return {"reader": reader, "name": name, "address": f"https://{host or name.lower() + '.example'}/jobs",
            "country": "DE", "status": statuses, **more}


class Case(unittest.TestCase):
    def person(self, items, profile=ON, text=None):
        folder = Path(make_person(self, profile=profile))
        text = json.dumps({"format": settings.FORMAT, "sources": items}) if text is None else text
        (folder / "region" / "de" / "sources.json").write_text(text, encoding="utf-8")

    def names(self, today=MONDAY):
        return [entry[0] for entry in job_leakage.sample(today)]


class Candidates(Case):
    def test_each_source_lands_in_the_group_of_its_reader_type_one_time(self):
        items = [source("Brett", "pages"), source("Feed", "api"), source("Portal", "browser"),
                 source("brett", "pages", host="other.example"),  # the same name again
                 source("Zweites", "pages", host="brett.example")]  # the same address again
        self.assertEqual(job_leakage.candidates([("de", items)]),
                         [("pages", "Brett", "https://brett.example/jobs", "de"),
                          ("api", "Feed", "https://feed.example/jobs", "de"),
                          ("browser", "Portal", "https://portal.example/jobs", "de")])

    def test_a_source_with_no_name_has_its_address_as_its_name(self):
        one = source("Brett")
        del one["name"]
        self.assertEqual(job_leakage.candidates([("de", [one])])[0][1], "https://brett.example/jobs")


class Switch(Case):
    def test_the_sample_is_on_with_3_sources_until_the_user_turns_it_off(self):
        self.person([source(name) for name in "ABCDE"], profile=None)
        self.assertEqual(settings.DEFAULTS[job_leakage.SETTING], 3)
        self.assertEqual(len(job_leakage.sample(MONDAY)), 3)
        settings.set(job_leakage.SETTING, "0")
        self.assertEqual(job_leakage.sample(MONDAY), [])
        settings.set(job_leakage.SETTING, "1")
        self.assertEqual(len(job_leakage.sample(MONDAY)), 1)

    def test_the_start_value_of_the_agents_limit_is_for_the_agents_and_the_sample(self):
        with open(os.path.join(ROOT, "regions", "de", "sources.json"), encoding="utf-8") as f:
            agents = sum(item["reader"] == job_leakage.READER for item in json.load(f)["sources"]) + 1  # and XING
        limit, ceiling = (settings.DEFAULTS[key] for key in ("profile.limits.agents_week_tokens",
                                                             "computer.loops.agent_ceiling_tokens"))
        self.assertEqual(agents, 9)
        # each agent of the search and of the sample can go up to its ceiling before the limit stops the search
        self.assertGreaterEqual(limit, (agents + settings.DEFAULTS[job_leakage.SETTING]) * ceiling)
        # the values of one search and of one week only warn, and they have no start value: no warning
        for name in ("daily_search_tokens", "week_tokens", "week_max_tokens"):
            self.assertEqual(settings.DEFAULTS[f"profile.limits.{name}"], 0)

    def test_the_setting_is_the_number_of_sources_of_one_agents_search(self):
        self.person([source(name) for name in "ABCDE"], profile={"search.leakage_sample": 2})
        self.assertEqual(len(job_leakage.sample(MONDAY)), 2)

    def test_the_command_says_what_the_sample_costs_and_how_to_turn_it_on(self):
        self.person([source("Brett")], profile={"search.leakage_sample": 0})
        with mock.patch("builtins.print") as printed:
            self.assertEqual(job_leakage.main(MONDAY), 0)
        text = " ".join(str(call.args[0]) for call in printed.call_args_list)
        for part in ("off", job_leakage.SETTING, "each agents search", "profile.limits.agents_week_tokens",
                     "the agents and the sample together"):
            self.assertIn(part, text)
        self.assertNotIn("too low", text)

    def test_the_command_prints_the_sample_and_fails_when_the_sample_is_on_and_empty(self):
        self.person([source("Brett")])
        with mock.patch("builtins.print") as printed:
            self.assertEqual(job_leakage.main(MONDAY), 0)
        self.assertEqual(json.loads(printed.call_args.args[0]),
                         {"source": "leak:pages:Brett", "url": "https://brett.example/jobs", "pack": "de"})
        self.person([], text="{not json")
        with mock.patch("builtins.print") as printed:
            self.assertEqual(job_leakage.main(MONDAY), 1)
        self.assertIn("has no source", printed.call_args.args[0])


class Status(Case):
    def test_the_sample_takes_each_source_that_is_on_for_an_agent_in_a_browser_and_no_other(self):
        self.person([source("Erlaubt"),
                     source("Unklar", browser="unclear"),
                     source("Verboten", browser="forbidden"),
                     source("Gesperrt", browser="blocked"),
                     source("Geschaltet", browser=status("unclear", switched_on=True)),  # the user switched it on
                     source("Vorgabe", "browser", status("forbidden", switched_on=True, by_default=True)),  # setup did
                     source("Abgeschaltet", browser=status("allowed", switched_on=False)),
                     source("Ohne", browser=None)],  # the terms were not read for an agent in a browser
                    profile={"search.leakage_sample": 9})
        self.assertEqual(sorted(self.names()), ["leak:browser:Vorgabe", "leak:pages:Erlaubt", "leak:pages:Geschaltet"])

    def test_the_sample_skips_a_host_of_the_list_of_hosts_that_are_not_read(self):
        # two sources on one host: one is blocked for an agent in a browser, so the host is on the list
        self.person([source("Erlaubt", host="portal.example"), source("Gesperrt", "api", "blocked", host="portal.example"),
                     source("Frei")])
        self.assertEqual(self.names(), ["leak:pages:Frei"])

    def test_the_sample_never_reads_the_one_site_and_it_reads_another_of_the_five_that_is_on(self):
        never = sources.NEVER_SAMPLED[0]
        other = next(name for name in sources.RESTRICTED if name not in sources.NEVER_SAMPLED)
        on = status("forbidden", switched_on=True, by_default=True)
        self.person([source("Netz", "browser", on, host=f"jobs.{never}.example"),
                     source("Markt", "browser", on, host=f"jobs.{other}.example"),
                     source("Aus", "browser", "forbidden", host=f"www.{sources.RESTRICTED[-1]}.example"),
                     source("Frei")])
        self.assertEqual(sorted(self.names()), ["leak:browser:Markt", "leak:pages:Frei"])

    def test_a_status_file_with_a_problem_gives_no_sample(self):
        self.person([], text="{not json")
        self.assertEqual(job_leakage.sample(MONDAY), [])
        self.person([{"reader": "pages"}])
        self.assertEqual(job_leakage.sample(MONDAY), [])


class Rotation(unittest.TestCase):
    def test_the_rotation_mixes_the_groups_and_reaches_each_source(self):
        cands = ([("pages", f"P{n}", f"https://p{n}.example/", "de") for n in range(4)]
                 + [("api", f"A{n}", f"https://a{n}.example/", "de") for n in range(2)]
                 + [("browser", "B0", "https://b0.example/", "de")])
        first = job_leakage.pick(cands, MONDAY, 3)
        self.assertEqual([c[1] for c in job_leakage.pick(cands, dt.date(1, 1, 1), 7)],
                         ["A0", "B0", "P0", "A1", "P1", "P2", "P3"])  # one source of each group in turn
        self.assertEqual(job_leakage.pick(cands, MONDAY + dt.timedelta(days=6), 3), first)  # one sample for a week
        seen = {c[1] for week in range(3) for c in job_leakage.pick(cands, MONDAY + dt.timedelta(weeks=week), 3)}
        self.assertEqual(seen, {c[1] for c in cands})
        self.assertEqual(job_leakage.pick([], MONDAY, 3), [])
        self.assertEqual(len(job_leakage.pick(cands[:2], MONDAY, 3)), 2)  # never one source two times


class Prompt(Case):
    def test_the_sample_gives_entries_for_the_agents_search_with_the_full_search_prompt(self):
        self.person([source("Brett")])
        (key, name, url, make, pack), = job_leakage.sample(MONDAY)
        self.assertEqual((key, name, url, pack), ("leak:pages:Brett", "Brett", "https://brett.example/jobs", "de"))
        base = types.ModuleType("job_agent_sources")  # the prompt of the agents search, as a stand-in
        base.prompt = lambda *args: "BASE " + " ".join(map(str, args))
        with mock.patch.dict(sys.modules, {"job_agent_sources": base}):
            text = make(name, url, 8, MONDAY, 9333, ["Lagerleiter"], ["Germany"])
        self.assertTrue(text.startswith("BASE Brett https://brett.example/jobs 8 2030-06-03 9333 ['Lagerleiter'] ['Germany']"))
        self.assertIn("full search", text)
        self.assertIn("in the same form, page by page", text)
        self.assertIn("2030-05-26", text)  # the first day of the full search


class Report(Case):
    def setUp(self):
        self.person([])
        self.con = job_state.connect(":memory:")
        self.addCleanup(self.con.close)

    def job(self, key, title, fit=70, status="open", card=None, source="Brett"):
        self.con.execute("insert into jobs (key, company, title, location, status, fit, card_id, source) values (?,?,?,?,?,?,?,?)",
                         (key, "Musterlager GmbH", title, "Musterstadt", status, fit, card, source))

    def found(self, run, source, *keys, ok=1):
        self.con.execute("insert into source_runs values (?,?,?,?,?)", (run, source, ok, len(keys), None))
        self.con.executemany("insert or ignore into found values (?,?,?)", [(run, source, key) for key in keys])

    def test_the_report_counts_for_each_group_the_roles_that_only_the_sample_found(self):
        self.job("a", "Lagerleiter", source="Brett")
        self.job("b", "Schichtleiter Wareneingang", fit=80, card="41", source="leak:pages:Brett")
        self.job("c", "Staplerfahrer", fit=20, source="leak:pages:Brett")  # missed, and no role for a card
        self.job("d", "Teamleiter Versand", status="expired", source="leak:pages:Brett")
        self.found("old", "Brett", "a")
        self.found("now", "leak:pages:Brett", "a", "b", "c", "d")
        self.found("now", "leak:api:Feed")
        self.found("now", "leak:api:Kaputt", ok=0)  # a failed agent is no sample
        self.found("now", "Brett")
        got = job_leakage.report(self.con, "now")["groups"]
        self.assertEqual(sorted(got), ["api", "pages"])
        self.assertEqual(got["api"], {"sampled": ["Feed"], "found": 0, "missed": 0, "important": 0, "roles": []})
        pages = got["pages"]
        self.assertEqual((pages["sampled"], pages["found"], pages["missed"], pages["important"]), (["Brett"], 4, 3, 1))
        self.assertEqual(pages["roles"], [{"source": "Brett", "company": "Musterlager GmbH",
                                           "title": "Schichtleiter Wareneingang", "fit": 80, "card_id": "41"}])
        self.assertIn("Brett", pages["fix"])

    def test_a_search_with_no_sample_has_no_report(self):
        self.job("a", "Lagerleiter")
        self.found("now", "Brett", "a")
        self.assertIsNone(job_leakage.report(self.con, "now"))


if __name__ == "__main__":
    unittest.main()
