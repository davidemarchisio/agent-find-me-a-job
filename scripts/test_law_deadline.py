#!/usr/bin/env python3
"""Tests of scripts/law_deadline.py, and of the three cases of the German labour-law skill.

Each date of a case is counted by hand in the case file. The last test runs the command
of each date and compares: a case with a wrong date fails here.

Run: python3 scripts/test_law_deadline.py
"""
import contextlib
import datetime as dt
import io
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import law_deadline  # noqa: E402

D = dt.date
SKILL = os.path.join(ROOT, ".claude", "skills", "german-labour-law")
CASES = os.path.join(SKILL, "cases")


def run(*argv):
    """(exit code, output) of one command."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = law_deadline.main(list(argv))
    return code, out.getvalue()


class Holidays(unittest.TestCase):
    def test_easter(self):
        self.assertEqual(law_deadline.easter(2030), D(2030, 4, 21))
        self.assertEqual(law_deadline.easter(2031), D(2031, 4, 13))

    def test_holidays_of_one_state(self):
        self.assertIn(D(2031, 3, 8), law_deadline.holidays(2031, "Berlin"))
        self.assertNotIn(D(2031, 3, 8), law_deadline.holidays(2031, "Bayern"))
        self.assertIn(D(2031, 6, 12), law_deadline.holidays(2031, "Nordrhein-Westfalen"))   # Fronleichnam
        self.assertIn(D(2031, 11, 19), law_deadline.holidays(2031, "Sachsen"))  # Buß- und Bettag
        self.assertIn(D(2031, 10, 31), law_deadline.holidays(2031, "Niedersachsen"))


class Periods(unittest.TestCase):
    def test_three_weeks_end_on_a_working_day(self):
        # Thursday 13 March 2031 -> Thursday 3 April 2031.
        self.assertEqual(law_deadline.period_end(D(2031, 3, 13), "3w"), D(2031, 4, 3))
        self.assertEqual(law_deadline.move(D(2031, 4, 3), "Hessen"), (D(2031, 4, 3), []))

    def test_the_end_moves_over_easter(self):
        # Friday 21 March 2031 -> Karfreitag 11 April, Saturday, Sunday, Ostermontag -> Tuesday 15 April.
        raw = law_deadline.period_end(D(2031, 3, 21), "3w")
        self.assertEqual(raw, D(2031, 4, 11))
        end, reasons = law_deadline.move(raw, "Hessen")
        self.assertEqual(end, D(2031, 4, 15))
        self.assertEqual(len(reasons), 4)

    def test_a_month_with_fewer_days(self):
        # § 188 Abs. 3 BGB: 31 December + 2 months -> 28 February.
        self.assertEqual(law_deadline.period_end(D(2030, 12, 31), "2m"), D(2031, 2, 28))

    def test_a_bad_length_is_refused(self):
        with self.assertRaises(ValueError):
            law_deadline.period_end(D(2031, 3, 13), "3 weeks")
        self.assertEqual(run("deadline", "--event", "2031-03-13", "--length", "x", "--state", "Hessen")[0], 2)


class Notice(unittest.TestCase):
    def test_the_basic_period(self):
        # Zugang 3 March 2031 + 4 weeks = 31 March -> 31 March 2031.
        self.assertEqual(law_deadline.notice_end(D(2031, 3, 3), "employee")[0], D(2031, 3, 31))
        # Zugang 10 March + 4 weeks = 7 April -> 15 April 2031.
        self.assertEqual(law_deadline.notice_end(D(2031, 3, 10), "employee")[0], D(2031, 4, 15))

    def test_the_period_of_the_employer_grows_with_the_years(self):
        # 8 full years -> 3 months to the end of a month. Zugang 31 March 2031 -> 30 June 2031.
        end, norm, _ = law_deadline.notice_end(D(2031, 3, 31), "employer", D(2022, 9, 1))
        self.assertEqual(end, D(2031, 6, 30))
        self.assertIn("Abs. 2", norm)
        # Zugang 1 April 2031 -> 31 July 2031.
        self.assertEqual(law_deadline.notice_end(D(2031, 4, 1), "employer", D(2022, 9, 1))[0], D(2031, 7, 31))
        # Under 2 full years: the basic period.
        self.assertIn("Abs. 1", law_deadline.notice_end(D(2031, 3, 3), "employer", D(2030, 1, 1))[1])

    def test_each_step_starts_on_the_day_of_the_full_years(self):
        # § 622 Abs. 2 Satz 1 BGB: 2, 5, 8, 10, 12, 15 and 20 years give 1 to 7 months to the end of a month.
        received = D(2031, 3, 10)
        for years, months in ((2, 1), (5, 2), (8, 3), (10, 4), (12, 5), (15, 6), (20, 7)):
            with self.subTest(years=years):
                on_the_day = law_deadline.notice_end(received, "employer", D(2031 - years, 3, 10))[0]
                self.assertEqual(on_the_day, law_deadline.month_end(law_deadline.add_months(received, months)))
                one_day_short = law_deadline.notice_end(received, "employer", D(2031 - years, 3, 11))[0]
                self.assertLess(one_day_short, on_the_day)
        # one day short of 2 years: the basic period, 4 weeks to the 15th -> 15 April 2031
        self.assertEqual(law_deadline.notice_end(received, "employer", D(2029, 3, 11))[0], D(2031, 4, 15))

    def test_the_employer_needs_the_start(self):
        code, text = run("notice", "--received", "2031-03-31")
        self.assertEqual(code, 2)
        self.assertIn("--start", text)

    def test_the_trial_period(self):
        self.assertEqual(law_deadline.notice_end(D(2031, 3, 13), "employer", trial=True)[0], D(2031, 3, 27))


class Command(unittest.TestCase):
    def test_the_output_names_the_end_and_the_days_left(self):
        code, text = run("deadline", "--event", "2031-03-21", "--type", "kschg4", "--state", "Hessen",
                         "--today", "2031-04-01")
        self.assertEqual(code, 0)
        self.assertIn("END:       2031-04-15 (Tuesday)", text)
        self.assertIn("14 day(s) left", text)
        self.assertIn("§ 4 Satz 1 KSchG", text)
        self.assertIn("ENDED 1 day(s) ago", run("deadline", "--event", "2031-03-21", "--type", "kschg4",
                                                 "--state", "Hessen", "--today", "2031-04-16")[1])

    def test_a_period_that_is_not_settled_gives_both_dates(self):
        # 2 weeks from Saturday 15 March 2031 end on Saturday 29 March.
        code, text = run("deadline", "--event", "2031-03-15", "--type", "bgb626", "--state", "Hessen",
                         "--today", "2031-03-16")
        self.assertEqual(code, 0)
        self.assertIn("NOT SETTLED", text)
        self.assertIn("Without: 2031-03-29; with: 2031-03-31", text)
        self.assertIn("END:       2031-03-29", text)

    def test_a_state_is_found_by_its_name_in_each_written_form(self):
        self.assertEqual(law_deadline.state("thueringen"), "Thüringen")
        self.assertEqual(law_deadline.state(" BADEN-WÜRTTEMBERG "), "Baden-Württemberg")
        self.assertEqual(law_deadline.state("Sachsen"), "Sachsen")  # not Sachsen-Anhalt
        for name in law_deadline.STATES:
            self.assertEqual(law_deadline.state(name.lower()), name)
            self.assertTrue(law_deadline.holidays(2031, name))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            law_deadline.main(["deadline", "--event", "2031-03-13", "--length", "3w", "--state", "Atlantis"])
        self.assertEqual(run("states")[1].split("\n")[:-1], list(law_deadline.STATES))

    def test_each_preset_has_a_length_and_a_norm(self):
        code, text = run("types")
        self.assertEqual(code, 0)
        for name, (length, norm, _, note) in law_deadline.PRESETS.items():
            law_deadline.parse_length(length)
            self.assertTrue(norm.startswith("§ ") and note, name)
            self.assertIn(name, text)


class Cases(unittest.TestCase):
    """The three cases of the skill: invented people, and dates that the script confirms."""

    def cases(self):
        return sorted(name for name in os.listdir(CASES) if os.path.isdir(os.path.join(CASES, name)))

    def load(self, name):
        with open(os.path.join(CASES, name, "expected.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_there_are_three_cases_with_a_request_and_an_expected_result(self):
        self.assertEqual(len(self.cases()), 3)
        for name in self.cases():
            with self.subTest(case=name):
                with open(os.path.join(CASES, name, "prompt.md"), encoding="utf-8") as f:
                    self.assertTrue(f.read().strip())
                case = self.load(name)
                self.assertEqual(sorted(case), ["dates", "expected_outcome", "name", "points"])
                self.assertEqual(case["name"], name)
                self.assertGreaterEqual(len(case["points"]), 4)
                self.assertTrue(case["dates"])

    def test_each_date_of_a_case_is_the_date_of_the_script(self):
        for name in self.cases():
            case = self.load(name)
            with open(os.path.join(CASES, name, "prompt.md"), encoding="utf-8") as f:
                prompt = f.read()
            for entry in case["dates"]:
                with self.subTest(case=name, what=entry["what"]):
                    code, text = run(*entry["command"])
                    self.assertEqual(code, 0, text)
                    found = re.search(r"^(?:END|Earliest end):\s+(\d{4}-\d{2}-\d{2})", text, re.M)
                    self.assertEqual(found.group(1), entry["end"])
                    # the date is a point of the grading, in the written form of the case
                    self.assertIn(entry["written"], " ".join(case["points"]))
                    day = law_deadline.date(entry["end"])
                    self.assertIn(entry["written"], (day.isoformat(), day.strftime("%d.%m.%Y")))
                    # the request gives the date of the event, and never the answer
                    self.assertNotIn(entry["written"], prompt)


if __name__ == "__main__":
    unittest.main(verbosity=1)
