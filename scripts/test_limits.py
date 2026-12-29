#!/usr/bin/env python3
"""Tests of the limits (scripts/limits.py), in a personal folder that each test makes new.

Each employer is one of the invented values and each role is invented.

Run: python3 scripts/test_limits.py
"""
import contextlib
import csv
import datetime as dt
import io
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import limits  # noqa: E402
import settings  # noqa: E402
import tracker  # noqa: E402
from test_job_flags import make_person  # noqa: E402

WEDNESDAY = dt.date(2026, 11, 11)  # its week from Monday: 2026-11-09 to 2026-11-15
M = 1_000_000
DAY = "region.{}.week_start".format("de")  # the key of the first weekday of the pack


class Case(unittest.TestCase):
    def person(self, **more):
        self.my = Path(make_person(self, **more))

    def applied(self, *dates):
        """The tracker file with one application on each date."""
        rows = [[date, "Musterlager GmbH", f"Lagerleiter {n}", "", "", tracker.NO_REPLY, "", ""] for n, date in enumerate(dates)]
        with open(settings.path("tracker"), "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([list(tracker.COLUMNS), *rows])

    def agent_log(self, name, tokens):
        folder = Path(settings.path("runs")) / name
        folder.mkdir(parents=True)
        (folder / limits.AGENT_LOG).write_text(json.dumps({"source": "agent:x", "input_tokens": tokens}) + "\n{cut", encoding="utf-8")

    def command(self, *args):
        """The exit code of one command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = limits.main(list(args), WEDNESDAY)
        self.out = out.getvalue()
        return code


class Applications(Case):
    def test_with_no_limit_in_the_profile_no_application_is_refused(self):
        self.person()
        self.assertIsNone(limits.applications_limit())  # the example person set none, and there is no default
        self.assertEqual(self.command("application"), 0)  # no tracker file: no application
        self.applied(*["09.11.2026", "10.11.2026", "2026-11-10", "11.11.2026"] * 10)
        self.assertEqual(limits.applications(WEDNESDAY), 40)
        self.assertEqual((self.command("application"), self.out), (0, "ok\n"))  # the 41st one may start
        self.assertEqual(limits.application_stop(WEDNESDAY), "")

    def test_the_sixth_application_of_a_week_is_refused_when_the_user_set_five(self):
        self.person(profile={"limits.applications_week": 5})
        self.assertEqual(self.command("application"), 0)  # no tracker file: no application
        self.applied("09.11.2026", "10.11.2026", "2026-11-10", "11.11.2026")
        self.assertEqual((self.command("application"), self.out), (0, "ok\n"))  # the fifth one may start
        self.applied("09.11.2026", "10.11.2026", "2026-11-10", "11.11.2026", "11.11.2026")
        self.assertEqual(self.command("application"), limits.STOP)
        self.assertIn("5 of 5 in the week from 2026-11-09. This limit stops work", self.out)
        self.assertIn("before 2026-11-16", self.out)
        settings.clear("profile.limits.applications_week")  # the user removes the limit
        self.assertEqual((self.command("application"), self.out), (0, "ok\n"))

    def test_a_row_of_another_week_and_a_row_with_no_date_do_not_count(self):
        self.person()
        self.applied("08.11.2026", "09.11.2026", "15.11.2026", "16.11.2026", "", "soon")
        self.assertEqual(limits.applications(WEDNESDAY), 2)

    def test_a_row_that_is_prepared_and_not_sent_counts(self):
        self.person()
        tracker.storage().add([["11.11.2026", "Kranwerk", "Lagerleiter", "", "", tracker.NOT_SENT, "", ""]])
        self.assertEqual(limits.applications(WEDNESDAY), 1)

    def test_a_pack_whose_week_starts_on_another_day_counts_the_rows_of_its_week(self):
        dates = ("07.11.2026", "08.11.2026", "08.11.2026", "09.11.2026", "15.11.2026")  # Saturday, Sunday, Sunday, Monday, Sunday
        self.person()
        self.applied(*dates)
        self.assertEqual((limits.week(WEDNESDAY)[0], limits.applications(WEDNESDAY)), (dt.date(2026, 11, 9), 2))
        self.person(add={"week_start": "sunday"})
        self.applied(*dates)
        self.assertEqual((limits.week(WEDNESDAY)[0], limits.applications(WEDNESDAY)), (dt.date(2026, 11, 8), 3))
        self.assertEqual(limits.week(dt.date(2026, 11, 8))[0], dt.date(2026, 11, 8))  # the first day is in its own week
        self.person(add={"week_start": "saturday"})
        self.applied(*dates)
        self.assertEqual((limits.week(WEDNESDAY)[0], limits.applications(WEDNESDAY)), (dt.date(2026, 11, 7), 4))
        self.person(add={"week_start": "thursday"})
        self.applied(*dates)
        self.assertEqual((limits.week(WEDNESDAY)[0], limits.applications(WEDNESDAY)), (dt.date(2026, 11, 5), 4))
        self.assertEqual(limits.applications(dt.date(2026, 11, 12)), 1)  # Thursday: a new week

    def test_a_pack_with_no_day_starts_the_week_on_monday_and_a_wrong_day_is_not_saved(self):
        self.person(pack={})
        self.assertEqual(limits.week(WEDNESDAY), (dt.date(2026, 11, 9), dt.date(2026, 11, 16)))
        with self.assertRaises(settings.SettingsError):
            settings.set(DAY, "Monday")
        settings.set(DAY, "friday")
        self.assertEqual(limits.week(WEDNESDAY)[0], dt.date(2026, 11, 6))
        self.assertEqual(settings.check(), [])

    def test_the_limit_comes_from_the_profile_and_zero_permits_nothing(self):
        self.person(profile={"limits.applications_week": 2})
        self.applied("09.11.2026")
        self.assertEqual(limits.application_stop(WEDNESDAY), "")
        self.applied("09.11.2026", "10.11.2026")
        self.assertIn("2 of 2", limits.application_stop(WEDNESDAY))
        settings.set("profile.limits.applications_week", "0")
        self.applied()
        self.assertEqual(self.command("application"), limits.STOP)

    def test_a_tracker_that_cannot_be_read_permits_no_application_when_a_limit_is_set(self):
        self.person(profile={"limits.applications_week": 5})
        Path(settings.path("tracker")).write_text("when,who\n09.11.2026,Kranwerk\n", encoding="utf-8")
        self.assertEqual(self.command("application"), 1)
        self.assertNotIn("Kranwerk", self.out)
        settings.clear("profile.limits.applications_week")  # no limit: no count is needed, so no tracker is read
        self.assertEqual((self.command("application"), self.out), (0, "ok\n"))


class Tokens(Case):
    def test_the_agents_search_stops_at_its_value(self):
        self.person(profile={"limits.agents_week_tokens": 15 * M})
        self.assertEqual(self.command("agents"), 0)  # no run folder yet
        self.agent_log("2026-11-09-weekly", 10 * M)
        self.agent_log("2026-11-08-weekly", 9 * M)  # the week before
        self.agent_log("not-a-run", 9 * M)
        self.assertEqual((limits.agents_tokens(WEDNESDAY), self.command("agents")), (10 * M, 0))
        self.agent_log("2026-11-11-weekly", 5 * M)
        self.assertEqual(self.command("agents"), limits.STOP)
        self.assertIn("15.0M of 15.0M in this week. This limit stops work: save and stop", self.out)
        self.assertEqual(limits.agents_stop(dt.date(2026, 11, 16)), "")  # a new week

    def test_the_tokens_that_setup_reported_in_the_week_count_and_the_status_shows_them(self):
        self.person(profile={"limits.agents_week_tokens": 15 * M})
        for step, day, tokens in (("region", "2026-11-09", 40_000), ("sources", "2026-11-10", 165_000)):
            for name, value in (("started", day), ("tokens", tokens), ("state", "ended")):
                settings.set(".".join((step, "de", "run", name)), str(value))
        self.assertEqual(limits.agents_tokens(WEDNESDAY), 205_000)
        self.assertEqual(self.command("status"), 0)
        self.assertIn("agents search: 0.2M of 15.0M tokens in this week (205000 tokens, 205000 of them reported by setup). "
                      "This limit stops work.", self.out)
        self.assertEqual(limits.agents_tokens(dt.date(2026, 11, 16)), 0)  # a new week
        settings.set(".".join(("sources", "de", "run", "tokens")), str(15 * M))
        self.assertEqual(self.command("agents"), limits.STOP)

    def test_the_status_before_the_region_step_ends_with_exit_0_and_the_week_starts_on_monday(self):
        self.person()
        data = json.loads((self.my / "profile.json").read_text(encoding="utf-8"))
        data.pop("regions")
        (self.my / "profile.json").write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.command("status"), 0, self.out)
        self.assertIn("The week started on 2026-11-09.", self.out)

    def test_one_search_gets_no_warning_by_default(self):
        self.person(profile={"limits.daily_search_tokens": None})
        self.assertEqual(limits.daily_warning(400 * M), "")

    def test_the_daily_value_warns_and_the_first_search_is_not_held_to_it(self):
        self.person(profile={"limits.daily_search_tokens": 4 * M})
        self.assertEqual(limits.daily_warning(4 * M), "")
        self.assertIn("This value only warns: the search was not stopped", limits.daily_warning(4 * M + 1))
        self.assertEqual(limits.daily_warning(40 * M, first=True), "")
        settings.set("profile.limits.daily_search_tokens", "0")
        self.assertEqual(limits.daily_warning(40 * M), "")

    def test_the_status_names_the_limits_that_stop_work_and_the_values_that_warn(self):
        self.person()
        self.applied("09.11.2026")
        self.assertEqual(self.command("status"), 0)
        self.assertIn("applications: 1 in this week. No limit is set: no application is stopped.", self.out)
        self.assertIn("agents search: 0.0M of 60.0M tokens in this week. This limit stops work.", self.out)
        self.assertIn("one search by scripts: no value: no warning.", self.out)
        self.assertIn("all searches of one week, the aim: no value: no warning.", self.out)
        self.assertIn("all searches of one week, the most: no value: no warning.", self.out)
        settings.set("profile.limits.applications_week", "3")
        settings.set("profile.limits.daily_search_tokens", str(4 * M))
        self.assertEqual(self.command("status"), 0)
        self.assertIn("applications: 1 in this week. The limit that you set is 3. This limit stops work.", self.out)
        self.assertIn("one search by scripts: 4.0M tokens. This value only warns.", self.out)
        settings.set("profile.limits.week_tokens", str(90 * M))
        settings.set("profile.limits.week_max_tokens", str(120 * M))
        self.assertEqual(self.command("status"), 0)
        self.assertIn("all searches of one week, the aim: 90.0M tokens. This value only warns.", self.out)
        self.assertIn("all searches of one week, the most: 120.0M tokens. This value only warns.", self.out)
        self.assertEqual(self.command("something"), 2)


if __name__ == "__main__":
    unittest.main()
