#!/usr/bin/env python3
"""Tests of the applied roles (scripts/job_applied.py) and of the company limit (scripts/job_spacing.py).

The tracker and the board are stand-ins here: a list of rows and a list of cards. The
words of the country come from the pack of the example person. Each employer and each
title is invented.

Run: python3 scripts/test_job_applied.py
"""
import collections
import contextlib
import datetime as dt
import io
import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_applied  # noqa: E402
import job_cards  # noqa: E402,F401 - loaded with the real board, before a test puts a stand-in in its place
import job_spacing  # noqa: E402
import settings  # noqa: E402
from test_job_flags import PERSON, make_person  # noqa: E402

Card = collections.namedtuple("Card", "company role fit")
TAIL = re.compile(r"\s*\((english|german|deutsch|englisch|cv\b[^()]*)\)\s*(\d+\s*%)?\s*$", re.I)


def parse_title(title):
    """The stand-in of board.parse_title: the title "<Company> application: <Role> (<language>) <fit>%"."""
    m = re.match(r"(.+?) application: (.+)", title or "", re.I)
    if not m:
        return None
    fit = re.search(r"(\d+)\s*%\s*$", title)
    return Card(m[1], TAIL.sub("", m[2]), int(fit[1]) if fit else None)


def stand_ins(case, cards=(), rows=(), board_error=None):
    """Put a board and a tracker in the place of the two modules, until the end of the test."""
    def cli(*args):
        if board_error:
            raise board_error
        return list(cards)
    modules = {"board": types.SimpleNamespace(parse_title=parse_title, cli=cli),
               "tracker": types.SimpleNamespace(rows=lambda: None if rows is None else list(rows))}
    patch = mock.patch.dict(sys.modules, modules)
    patch.start()
    case.addCleanup(patch.stop)


def row(date, company, role, stage="sent"):
    return {"date": date, "company": company, "role": role, "stage": stage}


class Person(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: PERSON})
        patch.start()
        self.addCleanup(patch.stop)
        stand_ins(self)


class Applied(Person):
    def test_keys_from_the_rows_of_the_tracker_and_from_the_cards(self):
        rows = [row("2026-10-01", "Beispiel Logistik AG, Musterstraße 1 (Tor 3)", "Leiter Lagerlogistik (m/w/d)"),
                row("2026-10-02", "", "No company"), row("2026-10-03", "No role", ""), "no row"]
        cards = [{"title": "Musterlager application: Teamleiter Lager (German) 72%", "status": "todo"},
                 {"title": "Probe Spedition application: Schichtleiter (Nacht) (CV + cover letter, German)", "status": "done"},
                 {"title": "Musterlager Application: Fachkraft (Englisch-Kenntnisse)", "status": "todo"},
                 {"title": "Repair the printer", "status": "doing"}]
        self.assertEqual(job_applied.keys(rows, cards), {
            "beispiel logistik|leiter lagerlogistik", "musterlager|teamleiter lager",
            "probe spedition|schichtleiter nacht", "musterlager|fachkraft englisch kenntnisse"})

    def test_a_role_keeps_its_newest_date(self):
        rows = [row("03.11.2026", "Musterlager GmbH (Musterstadt)", "Lagerleiter"), row("46302", "Probe Spedition", "Disponent"),
                row("soon", "Beispiel Logistik", "Fachkraft"), row("2026-11-01", "Musterlager", "Teamleiter Lager")]
        cards = [{"title": "Musterlager application: Lagerleiter (German) 80%", "created_at": "2026-11-05T10:00:00.000Z"},
                 {"title": "Musterlager application: Teamleiter Lager (German) 70%", "created_at": "2026-11-06T10:00:00.000Z"},
                 {"title": "Probe Spedition application: Disponent (German) 60%"}]
        self.assertEqual(job_applied.dated(rows, cards), {
            "musterlager|lagerleiter": dt.date(2026, 11, 5), "probe spedition|disponent": dt.date(2026, 10, 7),
            "beispiel logistik|fachkraft": None, "musterlager|teamleiter lager": dt.date(2026, 11, 6)})

    def test_a_row_that_was_prepared_and_not_sent_is_no_applied_role(self):
        rows = [row("2026-11-01", "Musterlager", "Lagerleiter", job_applied.NOT_SENT), row("2026-11-01", "Musterlager", "Disponent")]
        self.assertEqual(job_applied.keys(rows, []), {"musterlager|disponent"})

    def test_a_title_with_one_more_bracket_is_the_applied_title(self):
        applied = job_applied.matcher({job_applied.title_key("Beispiel Logistik AG", "Fachkraft Lagerlogistik (m/w/d)")})
        self.assertTrue(applied("Beispiel Logistik AG Standort Nord", "Fachkraft Lagerlogistik (m/w/d) (Fachlagerist/in)"))
        self.assertFalse(applied("Beispiel Logistik AG", "Fachkraft Lagerlogistik Senior"))

    def test_a_company_in_one_word_is_the_company_in_two_words(self):
        sent = job_applied.matcher({job_applied.title_key("Beispiel Logistik AG", "Leiter Lagerlogistik (m/w/d)")})
        self.assertTrue(sent("BeispielLogistik1", "Leiter Lagerlogistik (m/w/d)"))
        self.assertFalse(sent("BeispielLogistik1", "Disponent"))
        self.assertNotEqual(job_applied.joined("123"), job_applied.joined("456"))
        self.assertEqual(job_applied.joined("123"), job_applied.joined("123"))

    def test_a_first_word_that_many_employers_share_does_not_name_the_employer(self):
        applied = job_applied.matcher({job_applied.title_key("Deutsche Musterbahn", "Lagerleiter")})
        self.assertTrue(applied("DeutscheMusterbahn", "Lagerleiter"))
        self.assertFalse(applied("Deutsche Musterbank", "Lagerleiter"))
        self.assertEqual(job_applied.company_group("stadt musterstadt"), ("stadt", "musterstadt"))
        self.assertEqual(job_applied.company_group("musterlager nord"), ("musterlager",))

    def test_a_pack_gives_the_shared_first_words_of_its_country(self):
        make_person(self, pack={"shared_first_words": ["grupo"]})
        self.assertEqual(job_applied.company_group("grupo exemplo"), ("grupo", "exemplo"))
        self.assertEqual(job_applied.company_group("deutsche musterbahn"), ("deutsche",))

    def test_a_role_applied_in_one_city_blocks_the_role_in_another_city(self):
        places = {"musterstadt", "stuttgart"}
        applied = job_applied.matcher({job_applied.title_key("Musterlager", "Lagerleiter in Musterstadt")}, places)
        self.assertTrue(applied("Musterlager GmbH", "Lagerleiter in Stuttgart"))
        self.assertTrue(applied("Musterlager GmbH", "Lagerleiter (m/w/d) - Stuttgart"))
        self.assertFalse(applied("Musterlager GmbH", "Lagerleiter Kühlhaus"))
        # the other way: the applied role has the place after a dash, and the new role has no place
        stored = job_applied.matcher({job_applied.title_key("Musterlager", "Lagerleiter - Stuttgart")}, places)
        self.assertTrue(stored("Musterlager GmbH", "Lagerleiter"))
        self.assertFalse(stored("Musterlager GmbH", "Disponent"))

    def test_fetch_reads_the_tracker_and_the_board(self):
        stand_ins(self, cards=[{"title": "Probe Spedition application: Disponent (German) 80%", "status": "todo"}],
                  rows=[row("2026-11-01", "Musterlager GmbH", "Lagerleiter")])
        self.assertEqual(set(job_applied.fetch()), {"musterlager|lagerleiter", "probe spedition|disponent"})

    def test_fetch_stops_when_the_board_or_the_tracker_cannot_be_read(self):
        stand_ins(self, board_error=RuntimeError("no identity"))
        with self.assertRaisesRegex(RuntimeError, "no identity"):
            job_applied.fetch()
        stand_ins(self, rows=None)  # the tracker gives no list
        with self.assertRaises(RuntimeError):
            job_applied.fetch()
        with mock.patch.dict(sys.modules, {"tracker": None}):  # the module is not there
            with self.assertRaises(ImportError):
                job_applied.fetch()


class Check(Person):
    """The command check: the tracker has the names of the ad, the card has the names of the search."""

    CARD = {"id": 7, "title": "Musterlager application: Pflegekraft (German) 70%", "status": "todo"}
    AD = ("Klinik Musterstadt", "Pflegefachkraft Station 3")

    def check(self, *args, rows=()):
        stand_ins(self, cards=[self.CARD], rows=rows)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = job_applied.check(list(args))
        return code, out.getvalue()

    def test_a_check_with_the_card_alone_finds_the_row_that_has_the_names_of_the_ad(self):
        make_person(self)
        ad = ("--company", self.AD[0], "--role", self.AD[1])
        code, text = self.check("--card", "7", *ad, rows=[row("2026-11-01", *self.AD, job_applied.NOT_SENT)])
        self.assertEqual(code, 0)
        self.assertIn(f"2026-11-01 | {self.AD[0]} | {self.AD[1]} | {job_applied.NOT_SENT}", text)
        self.assertIn("not sent before. The row above is the row of this application", text)
        sent = [row("2026-11-02", *self.AD)]
        self.assertEqual(self.check("--card", "7", rows=sent)[0], job_applied.SENT)  # the names of the ad were saved for the card
        self.assertEqual(self.check("--card", "8", rows=sent)[0], 0)  # another card
        self.assertEqual(self.check(*ad, rows=sent)[0], job_applied.SENT)  # the file of an ad, with no card

    def test_a_row_under_the_names_of_the_card_counts_too_and_a_row_of_another_role_does_not(self):
        make_person(self)
        code, text = self.check("--card", "7", "--company", self.AD[0], "--role", self.AD[1],
                                rows=[row("2026-11-02", "Musterlager GmbH", "Pflegekraft"), row("2026-11-02", self.AD[0], "Koch")])
        self.assertEqual((code, text.count(" | sent")), (job_applied.SENT, 1))
        code, text = self.check("--card", "7", rows=[row("2026-11-02", self.AD[0], "Koch")])
        self.assertEqual(code, 0)
        self.assertIn("The tracker has no row for this application.", text)

    def test_a_call_with_no_card_and_no_names_is_refused(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            job_applied.check(["--company", self.AD[0]])


class Spacing(Person):
    TODAY = dt.date(2026, 11, 8)

    def test_a_fixed_limit_blocks_until_its_time_has_passed(self):
        history = [("musterlager nord|disponent", dt.date(2026, 11, 1)), ("deutsche musterbank|disponent", dt.date(2026, 11, 1))]
        self.assertEqual(job_spacing.check("musterlager|lagerleiter", history, {"musterlager nord": (1, 14)}, self.TODAY),
                         (dt.date(2026, 11, 14), None))
        self.assertEqual(job_spacing.check("musterlager|lagerleiter", history, {"musterlager": (1, 7)}, self.TODAY), (None, None))
        self.assertEqual(job_spacing.check("deutsche musterbahn|lagerleiter", history, {"deutsche musterbank": (1, 14)}, self.TODAY),
                         (None, None))

    def test_the_role_itself_does_not_count(self):
        history = [("musterlager|lagerleiter", dt.date(2026, 11, 1))]
        self.assertEqual(job_spacing.check("musterlager|lagerleiter", history, {"musterlager": (1, 14)}, self.TODAY), (None, None))

    def test_application_number_4_in_two_weeks_gets_a_question_and_no_block(self):
        history = [("musterlager|a", dt.date(2026, 11, 1)), ("musterlager|b", dt.date(2026, 11, 5)),
                   ("musterlager|c", dt.date(2026, 10, 1))]
        self.assertEqual(job_spacing.check("musterlager|d", history, {}, self.TODAY), (None, None))
        history.append(("musterlager|e", dt.date(2026, 11, 7)))
        self.assertEqual(job_spacing.check("musterlager|d", history, {}, self.TODAY),
                         (None, "Application 4 to this company in 2 weeks: keep it?"))

    def test_the_limits_are_a_table_in_the_file_of_the_open_processes(self):
        self.assertEqual(job_spacing.load_limits(), {})  # the file of the example person is empty
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "open-processes.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("| Process | Company | Since |\n|---|---|---|\n| x | 1 | 2 |\n\n## Application limits\n\n"
                        "| Company | Applications | Days | Added |\n|---|---|---|---|\n"
                        "| Musterlager GmbH | 2 | 30 | 2026-11-09 |\n\n## Notes\n\n| Probe Spedition | 1 | 9 |\n")
            self.assertEqual(job_spacing.load_limits(path), {"musterlager": (2, 30)})
            with open(path, "w", encoding="utf-8") as f:
                f.write("| Musterlager GmbH | 2 | 30 |\n")
            with self.assertRaises(ValueError):  # a heading with another name must stop the search, not drop each limit
                job_spacing.load_limits(path)
            with self.assertRaises(OSError):
                job_spacing.load_limits(os.path.join(folder, "none.md"))


if __name__ == "__main__":
    unittest.main()
