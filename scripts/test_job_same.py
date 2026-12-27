#!/usr/bin/env python3
"""Tests of the duplicate check (scripts/job_same.py): one job across cities, spellings, titles and sources.

Each test puts rows into a database in a temporary folder and reads the groups. The model
is a stand-in that records each question. The board and the tracker are stand-ins too
(test_job_applied.py). The title levels and the words of the country come from the example
person. Each employer, title, ad and reference number of a job is invented.

Run: python3 scripts/test_job_same.py
"""
import datetime as dt
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_applied  # noqa: E402
import job_same  # noqa: E402
import job_state  # noqa: E402
import settings  # noqa: E402
from test_job_applied import row, stand_ins  # noqa: E402
from test_job_flags import PERSON, make_person  # noqa: E402

NOW = dt.datetime(2026, 11, 8, 9, 0)
JD = ("Musterlager runs three warehouses for retailers in Germany. As Lagerleiter you plan the shifts, lead twelve "
      "people, work with purchasing and transport, set the stock rules and report to the plant manager in Stuttgart. "
      + " ".join(f"Duty {i} of the role is written out here." for i in range(20)))
NEAR = JD.replace("in Stuttgart", "in Dresden")
YES = {"same": True, "quote": "you plan the shifts", "why": "one role"}
NO = {"same": False, "quote": "", "why": "two roles"}


def same(answer):
    """A stand-in of same_role: it records each pair and gives the answer, or raises when the answer is an error."""
    def ask(pair):
        ask.asked.append(pair)
        if isinstance(answer, Exception):
            raise answer
        return answer(pair) if callable(answer) else answer
    ask.asked = []
    return ask


def own_ad(number):
    """An ad that shares no word triple with any other."""
    return " ".join(f"w{number}x{n}" for n in range(40))


class DupeBoard:
    """A stand-in of the board command: list gives the cards, note and done change them and are recorded."""
    def __init__(self, tasks):
        self.tasks, self.calls = tasks, []

    def __call__(self, *args):
        if args[0] == "list":
            return self.tasks
        self.calls.append(args)
        task = next(t for t in self.tasks if str(t["id"]) == str(args[1]))
        if args[0] == "note":
            task.setdefault("history", []).append({"type": "note", "text": args[2]})
        if args[0] == "done":
            task["status"] = "done"
        return None


class Rows(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: PERSON})
        patch.start()
        self.addCleanup(patch.stop)
        stand_ins(self)
        self.new_db()

    def new_db(self):
        """A new empty database in a new folder."""
        if hasattr(self, "con"):
            self.con.close()
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.db, self.ads = self.tmp / "jobs.db", 0
        self.con = job_state.connect(self.db)
        self.addCleanup(lambda con=self.con: con.close())

    def add(self, company="Musterlager GmbH", title="Lagerleiter", location="Stuttgart", jd=None, status="open", card=None):
        path = None
        if jd:
            self.ads += 1
            path = self.tmp / f"ad{self.ads}.txt"
            path.write_text(jd, encoding="utf-8")
        key = job_state.dedup_key(company, title, location)
        with self.con:
            self.con.execute("insert into jobs(key, company, title, location, status, jd_path, card_id, urls) values(?,?,?,?,?,?,?,?)",
                             (key, company, title, location, status, path and str(path), card, "[]"))
        return key

    def unnamed(self, address, text, title="Lagerleiter"):
        """A row of a source that names no employer: its company is the name of the source."""
        key = self.add("Amt", title, "Stuttgart", text)
        new = job_state.stand_in_key(key, address)
        with self.con:
            self.con.execute("update jobs set key=? where key=?", (new, key))
        return new

    def jobs(self, ask=None):
        return job_same.jobs(self.con, ask)

    def count(self, ask=None):
        return len(set(self.jobs(ask).values()))

    def count_of(self, leads, ask=None):
        """The number of jobs of these (company, title, place, ad) rows in a new database; no ad: an ad of its own."""
        self.new_db()
        for number, lead in enumerate(leads):
            company, title, location, jd = (*lead, None, None, None)[:4]
            self.add(company, title or "Lagerleiter", location or "Stuttgart", jd or own_ad(number))
        return self.count(ask)

    def rows(self):
        return self.con.execute("select * from jobs order by rowid").fetchall()

    def applications(self, title="Lagerleiter (m/w/d)"):
        """An applications folder with one ad, one empty ad and one ad that cannot be read."""
        root = self.tmp / "applications"
        folder = root / "2026-11-09-beispiel-lagerleiter"
        folder.mkdir(parents=True)
        (root / "a-blank").mkdir()
        (root / "a-blank" / job_same.AD).write_text("  \n", encoding="utf-8")
        (root / "a-folder" / job_same.AD).mkdir(parents=True)
        (folder / job_same.AD).write_text(f"# {title}\n\n- Arbeitgeber: Beispiel Logistik AG\n\n{JD}\n", encoding="utf-8")
        return job_same.application_jds(root)

    def cached(self):
        return self.con.execute("select count(*) from same_role").fetchone()[0]


class NoEmployer(Rows):
    """The ads of a source that names no employer: the company of each row is the name of the source."""

    def test_two_ads_with_one_title_and_one_place_are_two_jobs_and_the_same_ad_text_is_one_job(self):
        first = self.unnamed("https://amt.example/1", "Betrieb eins sucht eine Leitung für das Lager in Stuttgart.")
        second = self.unnamed("https://amt.example/2", "Betrieb zwei braucht eine Lagerleitung mit Staplerschein.")
        self.assertNotEqual(first, second)
        job = self.jobs()
        self.assertNotEqual(job[first], job[second])
        again = self.unnamed("https://amt.example/3", "Betrieb eins sucht eine Leitung für das Lager in Stuttgart.")
        job = self.jobs()
        self.assertEqual(job[again], job[first])  # the same ad at another link is the same job
        self.assertEqual(len(set(job.values())), 2)

    def test_the_name_of_a_source_is_no_employer_for_the_rule_of_related_names(self):
        first = self.unnamed("https://amt.example/1", "Betrieb eins sucht eine Leitung für das Lager in Stuttgart.")
        second = self.unnamed("https://amt.example/2", "Betrieb zwei braucht eine Lagerleitung mit Staplerschein.")
        named = self.add("Amt Musterstadt", "Lagerleiter", "Stuttgart", "Die Stadt sucht eine Person für das Archiv und das Lager.")
        job = self.jobs()
        self.assertEqual(len({job[first], job[second], job[named]}), 3)


class Title(Rows):
    def test_the_title_of_a_job_has_no_noise_and_keeps_its_real_words(self):
        pl = {"frankfurt am main", "musterstadt", "stuttgart"}
        t = job_same.job_title
        self.assertEqual(t("Disponent in Frankfurt am Main", pl), "disponent")
        self.assertEqual(t("Disponent in Musterstadt", pl), "disponent")
        self.assertEqual(t("Lagerleiter LGR4410275", pl), "lagerleiter")
        self.assertEqual(t("Lagerleiter (Remote)", pl), "lagerleiter")
        self.assertNotEqual(t("Disponent (Nord)", pl), t("Disponent (Süd)", pl))  # the text of a bracket may name another role
        self.assertEqual(t("Lagerleiter - Remote", pl), "lagerleiter")
        self.assertEqual(t("Lagerleiter (m/w/d) Home Office", pl), "lagerleiter")
        self.assertEqual(t("Leiter​ Lager", pl), "leiter lager")
        self.assertNotEqual(t("Auditor ISO27001", pl), t("Auditor ISO9001", pl))  # a standard at the end is no reference number
        self.assertNotEqual(t("ISO27001 Auditor", pl), t("ISO9001 Auditor", pl))
        self.assertEqual(t("Lagerleiter LGR4410275 - Remote", pl), "lagerleiter")
        self.assertEqual(t("Disponent ABC1234", pl), t("Disponent", pl))  # 4 digits and letters: a reference number
        self.assertTrue(job_same.REQ.fullmatch("pref12345"))
        for standard in ("iso-27001", "ISO/IEC27001", "IEC/EN62443", "ISO_27001"):
            self.assertFalse(job_same.REQ.fullmatch(standard), standard)
        self.assertNotEqual(t("Auditor (ISO/IEC27001)", pl), t("Auditor (ISO/IEC27002)", pl))
        self.assertEqual(t("Prüfer 800-53", pl), "prufer 800 53")
        self.assertEqual(t("Techniker IEC62443", pl), "techniker iec62443")
        self.assertEqual(t("Disponent REF551204K", pl), "disponent")
        self.assertEqual(t("Disponent - REF2031Q", pl), "disponent")
        self.assertEqual(t("Disponent (R-123456)", pl), "disponent")
        self.assertEqual(t("Lagerleiter in Kühllogistik", pl), "lagerleiter in kuhllogistik")
        self.assertEqual(job_same.job_key("Musterlager B.V.", "Lagerleiter", pl), job_same.job_key("Musterlager GmbH", "Lagerleiter", pl))

    def test_a_place_after_a_dash_is_not_in_the_title(self):
        pl = {"stuttgart"}
        t = job_same.job_title
        self.assertEqual(t("Teamleiter IT-Lager (m/w/d) - Stuttgart", pl), "teamleiter it lager")
        self.assertEqual(t("Lagerleiter - Kühlhaus", pl), "lagerleiter kuhlhaus")
        self.assertEqual(t("Lagerleiter | Stuttgart", pl), "lagerleiter")
        self.assertEqual(t("Teamleiter IT-Lager - Stuttgart (Hybrid)", pl), "teamleiter it lager")
        self.assertEqual(t("Lagerleiter - Stuttgart (Nord)", pl), "lagerleiter nord")  # the text of the bracket stays
        self.assertTrue(job_applied.matcher({"musterlager|teamleiter it lager"}, pl)("Musterlager GmbH", "Teamleiter IT-Lager - Stuttgart"))
        self.assertEqual(self.count_of([("Musterlager GmbH", "Teamleiter IT-Lager (m/w/d) - Stuttgart"),
                                        ("Musterlager GmbH", "Teamleiter IT-Lager (m/w/d)", "Dresden")]), 1)

    def test_only_one_place_word_after_a_dash_and_outside_brackets_is_cut(self):
        pl = {"lager nord", "france", "germany", "stuttgart"}
        t = job_same.job_title
        self.assertEqual(t("Teamleiter (all genders) | Lager Nord", pl), "teamleiter lager nord")
        self.assertNotEqual(t("Disponent (Full Remote - France)", pl), t("Disponent (Full Remote - Germany)", pl))
        self.assertEqual(t("Disponent (m/w/d) - Germany \U0001F1E9\U0001F1EA", pl), "disponent")

    def test_a_role_in_a_field_is_its_own_job(self):
        self.add(title="Lagerleiter in Kühllogistik")
        self.add(title="Lagerleiter", location="Dresden")
        self.assertEqual(self.count(), 2)


class Ads(Rows):
    def test_one_title_in_three_cities_is_one_job(self):
        for city in ("Stuttgart", "Munich", "Dresden"):
            self.add(location=city)
        self.add(title="Disponent")
        self.assertEqual(self.count(), 2)
        self.assertEqual(len({job for key, job in self.jobs().items() if "|lagerleiter|" in key}), 1)

    def test_one_ad_text_below_seven_titles_asks_the_model(self):
        for title in ("Disponent", "Einkäufer", "Kommissionierer", "Staplerfahrer", "Lagerist", "Packer", "Versandplaner"):
            self.add(company="Kranwerk Personal", title=title, jd=JD)
        ask = same(YES)
        self.assertEqual(self.count(ask), 1)
        self.assertEqual(len(ask.asked), 6)

    def test_one_ad_text_and_one_title_in_two_cities_needs_no_model(self):
        ask = same(NO)
        self.add(location="Stuttgart", jd=JD)
        self.add(location="Munich", jd=JD)
        self.assertEqual(self.count(ask), 1)
        self.assertEqual(ask.asked, [])

    def test_one_ad_text_with_no_answer_of_the_model_is_two_jobs(self):
        self.add(title="Lagerleiter", jd=JD)
        self.add(title="Disponent", jd=JD)
        self.assertEqual(self.count(), 2)

    def test_an_ad_that_is_almost_the_same_is_asked_one_time_and_the_answer_is_kept(self):
        ask = same(YES)
        self.add(title="Lagerleiter", jd=JD)
        self.add(title="Lagerleiter Zentrallager", jd=NEAR)
        self.assertEqual(self.count(ask), 1)
        self.assertEqual(self.count(ask), 1)
        self.assertEqual((len(ask.asked), self.cached()), (1, 1))

    def test_a_no_or_a_failed_answer_gives_two_jobs(self):
        for answer, kept in ((NO, 1), ("not json", 0), (RuntimeError("down"), 0)):
            self.new_db()
            ask = same(answer)
            self.add(title="Lagerleiter", jd=JD)
            self.add(title="Lagerleiter Zentrallager", jd=NEAR)
            self.assertEqual((self.count(ask), self.cached()), (2, kept), answer)

    def test_the_model_splits_one_ad_text_by_title(self):
        for title in ("Disponent", "Assistent Einkauf", "Assistent Versand"):
            self.add(company="Kranwerk", title=title, jd=JD)
        got = self.jobs(same(lambda pair: {"same": "Assistent" in pair[0] and "Assistent" in pair[2], "quote": "q", "why": "w"}))
        by_title = {r["title"]: got[r["key"]] for r in self.rows()}
        self.assertEqual(by_title["Assistent Einkauf"], by_title["Assistent Versand"])
        self.assertNotEqual(by_title["Assistent Einkauf"], by_title["Disponent"])

    def test_two_level_words_of_one_level_are_two_levels(self):
        ask = same(YES)
        self.add(title="Schichtleiter Lager", jd=JD)
        self.add(title="Teamleiter Lager", jd=NEAR)
        self.assertEqual(job_same.level("Schichtleiter Lager")[0], job_same.level("Teamleiter Lager")[0])
        self.assertEqual((self.count(ask), ask.asked), (2, []))

    def test_two_levels_on_one_ad_text_are_two_jobs(self):
        ask = same(YES)
        self.add(title="Teamleiter Lager", jd=JD)
        self.add(title="Standortleiter Lager", jd=NEAR)
        self.assertEqual((self.count(ask), ask.asked), (2, []))  # the level differs: never asked

    def test_a_row_joins_only_the_first_job_of_a_group_of_ads(self):
        second = JD.replace("twelve people", "thirteen people")
        third = second.replace("the plant manager", "the site manager")
        one = {("Disponent", "Disponent Nord"), ("Disponent Nord", "Disponent Hafen")}
        for title, jd in (("Disponent", JD), ("Disponent Nord", second), ("Disponent Hafen", third)):
            self.add(title=title, jd=jd)
        got = self.jobs(same(lambda pair: {"same": (pair[0], pair[2]) in one, "quote": "q", "why": "w"}))
        by_title = {r["title"]: got[r["key"]] for r in self.rows()}
        self.assertEqual(by_title["Disponent"], by_title["Disponent Nord"])
        self.assertNotEqual(by_title["Disponent"], by_title["Disponent Hafen"])

    def test_one_ad_below_two_company_names_asks_the_model_and_is_one_job(self):
        ask = same(YES)  # a recruiter and its client
        self.add(company="Nordhafen Personal", jd=JD)
        self.add(company="Kranwerk", jd=NEAR)
        self.assertEqual((self.count(ask), len(ask.asked)), (1, 1))

    def test_two_company_names_with_other_ads_or_a_no_are_two_jobs(self):
        ask = same(YES)
        self.add(company="Musterlager", jd=JD)
        self.add(company="Kranwerk", jd="Lagerleiter at Kranwerk. You run the hall.")
        self.assertEqual((self.count(ask), ask.asked), (2, []))  # another text: never asked
        self.new_db()
        ask = same(NO)
        self.add(company="Musterlager", jd=JD)
        self.add(company="Kranwerk", jd=NEAR)
        self.assertEqual((self.count(ask), len(ask.asked)), (2, 1))

    def test_merges_across_companies_reach_the_first_job(self):
        # the two titles of the second company are one job (one ad); it joins the first company by one title,
        # and the third company joins it by the other
        for company, title in (("Musterlager", "Lagerleiter"), ("Kranwerk", "Lagerleiter"),
                               ("Kranwerk", "Lagerleiter Zentrallager"), ("Nordhafen", "Lagerleiter Zentrallager")):
            self.add(company=company, title=title, jd=JD)
        self.assertEqual(self.count(same(YES)), 1)

    def test_a_title_with_other_words_after_a_dash_asks_the_model(self):
        german = "Kranwerk sucht eine Leitung für den Standort. Sie führen das Team und berichten an die Werkleitung."
        ask = same(YES)
        self.add(company="Kranwerk", title="Standortleiter Betrieb (all genders)", jd=JD)
        self.add(company="Kranwerk", title="Standortleiter Betrieb (m/f/d) - DE", jd=german)
        self.add(company="Nordhafen", title="Leiter Lager und Versand (m/w/d) Kühlhaus", jd=NEAR)
        self.add(company="Nordhafen", title="Leiter Lager und Versand (m/w/d) – Tiefkühlung", jd=german)
        self.assertEqual((self.count(ask), len(ask.asked)), (2, 2))
        self.new_db()  # no dash: a longer title is another role, and it is never asked over another ad
        ask = same(YES)
        self.add(title="Lagerleiter", jd=JD)
        self.add(title="Lagerleiter Kühlhaus", jd=german)
        self.assertEqual((self.count(ask), ask.asked), (2, []))

    def test_an_ad_that_cannot_be_read_does_not_stop_the_groups(self):
        self.add(title="Disponent", jd=JD, status="new")
        self.add(title="Packer", jd=JD.replace("twelve", "nine"), status="new")
        Path(self.rows()[0]["jd_path"]).unlink()
        self.assertEqual(self.count(same(YES)), 2)

    def test_an_answer_that_was_kept_on_a_later_row_of_a_job_still_merges(self):
        ask = same(YES)
        self.add(company="Kranwerk", title="Wir suchen: Disponent Nord", jd=JD)
        self.add(company="Kranwerk", title="Disponent Nord", jd=JD)
        self.assertEqual((self.count(ask), len(ask.asked)), (1, 1))
        other = self.tmp / "other.txt"
        other.write_text(JD.replace("Duty 3", "Task 3"), encoding="utf-8")
        with self.con:  # a new first row of the job, with an ad of its own
            self.con.execute("insert into jobs (rowid, key, company, title, location, status, jd_path, urls) values"
                             " (0, 'kranwerk|disponent nord|aaa', 'Kranwerk', 'Disponent Nord - Stuttgart', 'aaa', 'open', ?, '[]')",
                             (str(other),))
            self.con.execute("insert into jobs (key, company, title, location, status, urls) values"
                             " ('x|y|stuttgart', 'x', 'y', 'Stuttgart', 'dropped', '[]')")
        self.assertEqual(len({job for key, job in self.jobs().items() if key.startswith("kranwerk|")}), 1)

    def test_each_row_of_a_job_with_an_applied_row_is_applied(self):
        self.add(location="Stuttgart", status="applied")
        self.add(location="Dresden")
        self.add(location="Munich", status="expired")
        self.add(title="Disponent")
        job_same.mark_applied(self.con, self.jobs())
        self.assertEqual([r["status"] for r in self.rows()], ["applied", "applied", "expired", "open"])


class Employers(Rows):
    def test_two_spellings_of_one_company_with_one_title_are_one_job(self):
        for a, b in (("MUSTER LAGER", "musterlager"), ("Nordhafen Umschlag", "Nordhafenumschlag"),
                     ("Kranwerk", "kranwerksysteme"), ("Musterlager GmbH", "jobs.musterlager.example"),
                     ("PROBE HALLE", "PROBEHALLEGmbH"), ("Nordhafen Umschlag Betrieb", "NUB"),
                     ("Nordhafen Umschlag Betrieb", "nub gmbh")):
            self.assertEqual(self.count_of([(a, None, "Dresden"), (b, None, "Dresden")]), 1, (a, b))

    def test_a_job_platform_of_a_pack_joins_the_employer_in_its_city(self):
        make_person(self, add={"platforms": ["Jobportal"]})
        title = "Standortleiter Lager (w/m/d) – Umschlag & Versand"
        self.assertEqual(self.count_of([("Kranwerk Europa", title), ("Jobportal Muster", title)]), 1)
        self.assertEqual(self.count_of([("Kranwerk Europa", title, "Munich, Bavaria, Germany"), ("Jobportal", title, "München")]), 1)
        self.assertEqual(self.count_of([("Kranwerk Europa",), ("Jobportal Muster", None, "Dresden")]), 2)
        # a title that two employers and the platform hold names no one employer
        self.assertEqual(self.count_of([("Kranwerk",), ("Nordhafen",), ("Jobportal",)]), 3)
        # two spellings are one employer, so the title has two employers and the platform joins
        self.assertEqual(self.count_of([("Nordhafen Umschlag",), ("Nordhafenumschlag",), ("Jobportal",)]), 1)

    def test_with_no_platform_in_the_packs_no_name_is_a_platform(self):
        self.assertEqual(self.count_of([("Kranwerk Europa",), ("Jobportal Muster",)]), 2)

    def test_related_names_stay_two_employers_when_they_are_not_one(self):
        for names, jobs in (((("Nordhafen",), ("Nordhafens Technik",)), 2),  # the rest of the name has under 3 letters
                            ((("Musterlager",), ("Kranwerk",)), 2),
                            ((("Online gmbh",), ("Jobs ag",)), 2),  # names that are empty with no site word
                            ((("Nordhafen Umschlag Betrieb", None, "Dresden"), ("NUB",)), 2),  # another city
                            ((("Kranwerk",), ("kranwerksysteme",), ("Nordhafen",)), 3),  # 3 employers
                            ((("Stadt Musterstadt",), ("Stadtwerke Musterstadt",)), 2)):  # a shared first word
            self.assertEqual(self.count_of(names), jobs, names)
        self.assertFalse(job_same._related({""}, {"jobportal"}, True))  # no name is no employer
        self.assertEqual(job_same._letters("nordhafenumschlag1"), job_same._letters("nordhafen umschlag"))
        self.assertNotEqual(job_same._letters("halle 1"), job_same._letters("halle 2"))
        self.assertIsNone(job_same._letters("ab gmbh"))  # under 3 letters: no name rule
        self.assertIsNone(job_same._letters(""))

    def test_a_legal_form_with_no_space_reaches_the_ad_check_below_another_title(self):
        ask = same(YES)
        title = "Standortleiter Betrieb (m/w) im Bereich Lager"
        first, second = ("Kranwerk Europa", f"{title} & Versand", None, JD), ("kranwerkeuropagmbh", f"{title}, Versand & Zoll", None, NEAR)
        self.assertEqual(self.count_of([first, second], ask), 1)
        self.assertEqual(len(ask.asked), 1)

    def test_two_sites_for_jobs_are_two_employers(self):
        self.assertEqual(job_same.job_key("jobs.musterlager.example", "x"), job_same.job_key("Musterlager GmbH", "x"))
        self.assertNotEqual(job_same.job_key("DE Lagertechnik", "x"), job_same.job_key("Lagertechnik gmbh", "x"))  # no address: the words stay
        self.assertEqual(self.count_of([("jobs.musterlager.example",), ("jobs.kranwerk.example",)]), 2)


class Check(Rows):
    def check(self, company, title, tasks=(), rows=(), jd=None, ask=None, apps=()):
        return job_same.check(self.db, company, title, jd=jd, board=lambda: list(tasks), tracker=lambda: list(rows),
                              same_role=ask, apps=apps)

    def test_the_exit_codes(self):
        self.add(card="101")
        tasks = [{"id": 101, "status": "todo", "title": "Musterlager GmbH application: Lagerleiter (German) 80%"}]
        code, hits = self.check("Musterlager", "Lagerleiter (m/w/d)", tasks)
        self.assertEqual(code, 1)
        self.assertTrue(any("101" in hit for hit in hits))
        self.assertEqual(self.check("Musterlager", "Einkaufsleiter", tasks)[0], 0)
        sent = [row("2026-11-01", "Kranwerk", "Lagerleiter in Stuttgart")]
        self.assertEqual(self.check("Kranwerk", "Lagerleiter", [], sent)[0], 1)
        self.assertEqual(self.check("Kranwerk", "Disponent", [], sent)[0], 0)
        prepared = [row("2026-11-01", "Kranwerk", "Lagerleiter", job_applied.NOT_SENT), {"date": "", "company": "", "role": ""}]
        self.assertEqual(self.check("Kranwerk", "Lagerleiter", [], prepared)[0], 0)

    def test_no_check_is_possible_without_the_board_the_tracker_or_the_database(self):
        def down():
            raise RuntimeError("board down")
        self.assertEqual(job_same.check(self.db, "Musterlager", "Disponent", board=down, tracker=lambda: [])[0], 2)
        self.assertEqual(job_same.check(self.db, "Musterlager", "Disponent", board=lambda: None, tracker=lambda: [])[0], 2)
        self.assertEqual(job_same.check(self.db, "Musterlager", "Disponent", board=lambda: [], tracker=down)[0], 2)
        missing = self.tmp / "none.db"
        self.assertEqual(job_same.check(missing, "Musterlager", "Disponent", board=lambda: [], tracker=lambda: [])[0], 2)
        self.assertFalse(missing.exists())

    def test_with_the_ad_a_title_with_other_words_is_found(self):
        self.add(title="Lagerleiter", jd=JD)
        ad = self.tmp / "ad.txt"
        ad.write_text(JD, encoding="utf-8")
        self.assertEqual(self.check("Musterlager", "Leiter Lagerbetrieb", jd=ad, ask=same(YES))[0], 1)
        self.assertEqual(self.check("Musterlager", "Einkaufsleiter", jd=ad, ask=same(NO))[0], 0)
        self.assertEqual(self.check("Musterlager", "Leiter Lagerbetrieb", jd=self.tmp / "missing.txt")[0], 2)
        ad.write_text("Another text about a forklift job in a hall in Bremen.", encoding="utf-8")
        self.assertEqual(self.check("Musterlager", "Leiter Lagerbetrieb", jd=ad, ask=same(YES))[0], 0)

    def test_with_the_ad_no_check_is_possible_when_the_model_fails(self):
        self.add(title="Lagerleiter", jd=JD)
        ad = self.tmp / "ad.txt"
        ad.write_text(JD, encoding="utf-8")
        for ask in (same(RuntimeError("quota")), same({"same": "maybe"})):  # a call that raised, an answer of no use
            self.assertEqual(self.check("Musterlager", "Leiter Lagerbetrieb", jd=ad, ask=ask)[0], 2)
            self.assertEqual(len(ask.asked), 1)
        self.assertEqual(self.check("Musterlager", "Lagerleiter", jd=ad, ask=same(RuntimeError("quota")))[0], 1)  # by the title

    def test_a_card_below_another_spelling_of_the_company_is_found(self):
        self.add(company="Kranwerk", title="Leiter Region")
        tasks = [{"id": 7, "status": "todo", "title": "Kranwerk application: Leiter Region (German) 61%"}]
        code, hits = self.check("kranwerksysteme", "Leiter Region", tasks)
        self.assertEqual(code, 1)
        self.assertTrue(any(hit.startswith("card #7") for hit in hits))
        self.assertEqual(self.check("Nordhafen", "Leiter Region", tasks)[0], 0)

    def test_the_ad_of_an_application_and_a_company_in_one_word_are_found(self):
        self.add(title="Disponent")
        apps = self.applications()
        ad = self.tmp / "ad.txt"
        ad.write_text(JD, encoding="utf-8")
        code, hits = self.check("BeispielLogistik1", "Lagerleiter Zentrale", jd=ad, ask=same(YES), apps=apps)
        self.assertEqual((code, hits), (1, ["applications/2026-11-09-beispiel-lagerleiter: same ad"]))
        sent = [row("2026-11-09", "Beispiel Logistik AG, Musterstadt", "Lagerleiter Zentrallager (m/w/d)")]
        self.assertEqual(self.check("BeispielLogistik1", "Lagerleiter Zentrallager (m/w/d)", [], sent)[0], 1)
        self.add(company="BeispielLogistik1", title="Einkäufer")
        code, hits = self.check("Beispiel Logistik AG", "Einkäufer")
        self.assertEqual(code, 1)
        self.assertTrue(any(hit.startswith("db beispiellogistik1|einkaufer") for hit in hits))


class Applications(Rows):
    def test_the_ads_of_the_application_folders(self):
        self.assertEqual([(folder, ad.title) for folder, ad in self.applications()],
                         [("2026-11-09-beispiel-lagerleiter", "Lagerleiter (m/w/d)")])
        own = job_same.application_jds()  # the folder of the personal folder: here the one of the example person
        self.assertEqual([folder for folder, _ in own], sorted(os.listdir(settings.path("applications"))))
        self.assertTrue(all(ad.title and ad.triples for _, ad in own))

    def test_a_row_with_the_ad_of_an_application_goes_to_the_user(self):
        apps = self.applications()
        for ask, status in ((same(YES), "needs_check"), (same(NO), "new"), (None, "new"), (same(RuntimeError("down")), "new")):
            self.new_db()
            key = self.add(company="BeispielLogistik1", title="Lagerleiter (Zentrallager)", jd=JD, status="new")
            hit = job_same.applied_by_jd(self.con, apps, ask)
            self.assertEqual(self.rows()[0]["status"], status)
            if status == "needs_check":
                self.assertEqual(hit, {key: "2026-11-09-beispiel-lagerleiter"})
                self.assertEqual(len(ask.asked), 1)
                self.assertEqual(self.rows()[0]["drop_reason"],
                                 "same job as applications/2026-11-09-beispiel-lagerleiter? Already applied, check before applying")
        ask = same(YES)
        self.new_db()
        self.add(title="Kranführer", jd="Kranwerk needs a crane driver for the night shift in the port, with other text here.", status="new")
        self.add(title="Teamleiter Lager", jd=JD, status="new")  # another level: never asked
        self.assertEqual((job_same.applied_by_jd(self.con, apps, ask), ask.asked), ({}, []))
        self.assertEqual(job_same._app_hits(None, [], [{"key": "k", "title": "t", "jd_path": "none"}], ask, [1]), {})


class Dupes(Rows):
    def dupes(self, tasks, apply=False, **more):
        board = tasks if isinstance(tasks, DupeBoard) else DupeBoard(tasks)
        return board, job_same.dupes(self.db, board, NOW, apply=apply, backup_dir=self.tmp / "b", **more)

    def card_ids(self):
        return {r["card_id"] for r in self.rows()}

    def test_apply_keeps_the_card_in_progress_and_a_second_run_changes_nothing(self):
        tasks = [{"id": 1, "status": "todo", "created_at": "2026-11-01", "title": "Musterlager application: Lagerleiter (German) 70%"},
                 {"id": 2, "status": "todo", "created_at": "2026-11-02", "title": "Musterlager GmbH application: Lagerleiter (m/w/d) (German) 72%"},
                 {"id": 3, "status": "blocked", "created_at": "2026-11-03", "title": "Musterlager application: Lagerleiter (English) 70%"},
                 {"id": 4, "status": "todo", "created_at": "2026-11-04", "title": "Musterlager application: Disponent (German) 60%"}]
        board, groups = self.dupes(tasks)
        self.assertEqual(([g["keep"] for g in groups], board.calls), (["3"], []))  # blocked: in progress, so kept
        board, _ = self.dupes(board, apply=True)
        self.assertEqual(board.calls, [("note", "1", "duplicate of #3"), ("done", "1"), ("note", "2", "duplicate of #3"), ("done", "2")])
        self.assertEqual({t["id"]: t["status"] for t in tasks}, {1: "done", 2: "done", 3: "blocked", 4: "todo"})
        self.assertTrue(list((self.tmp / "b").glob("*.db")))
        self.assertEqual((self.dupes(board, apply=True)[1], len(board.calls)), ([], 4))

    def test_a_todo_twin_of_a_done_card_or_of_a_card_in_progress_is_closed(self):
        tasks = [{"id": 1, "status": "todo", "created_at": "2026-11-01", "title": "Musterlager application: Teamleiter Lager (German) 55%"},
                 {"id": 2, "status": "done", "created_at": "2026-11-02", "history": [{"type": "note", "text": "Sent by the form."}],
                  "title": "Musterlager GmbH application: Teamleiter Lager (f/m/d) (German) 75%"},
                 {"id": 3, "status": "todo", "created_at": "2026-11-01", "title": "Kranwerk application: Disponent (German) 60%"},
                 {"id": 4, "status": "blocked", "created_at": "2026-11-05", "title": "Kranwerk gmbh application: Disponent (German) 60%"}]
        board, _ = self.dupes(tasks, apply=True)
        self.assertEqual(board.calls, [("note", "1", "duplicate of #2"), ("done", "1"), ("note", "3", "duplicate of #4"), ("done", "3")])
        self.assertEqual((self.dupes(board, apply=True)[1], len(board.calls)), ([], 4))

    def test_a_second_run_moves_the_rows_that_a_stopped_run_left_on_a_closed_card(self):
        title = "Musterlager application: Lagerleiter (German) 70%"
        self.add(card="6")
        tasks = [{"id": 5, "status": "todo", "created_at": "2026-11-01", "title": title},
                 {"id": 6, "status": "done", "created_at": "2026-11-02", "title": title,
                  "history": [{"type": "note", "text": "duplicate of #5"}]}]  # closed, then the run stopped before the save
        self.dupes(tasks)
        self.assertEqual(self.card_ids(), {"6"})  # a run with no apply writes nothing
        board, groups = self.dupes(tasks, apply=True)
        self.assertEqual((groups, board.calls, self.card_ids()), ([], [], {"5"}))
        with self.con:
            self.con.execute("update jobs set card_id='6'")
        chain = [{"id": 4, "status": "todo", "created_at": "2026-10-01", "title": title},
                 {"id": 5, "status": "done", "created_at": "2026-11-01", "title": title,
                  "history": [{"type": "note", "text": "duplicate of #4"}]}, tasks[1]]
        self.dupes(chain, apply=True)
        self.assertEqual(self.card_ids(), {"4"})  # a chain of twins ends at the kept card
        with self.con:
            self.con.execute("update jobs set card_id='3'")
        gone = [{"id": 3, "status": "done", "created_at": "2026-11-01", "title": title,
                 "history": [{"type": "note", "text": "duplicate of #9"}]}]
        self.dupes(gone, apply=True)
        self.assertEqual(self.card_ids(), {"3"})  # the kept card is not on the board: the rows stay
        loop = [{"id": i, "status": "done", "created_at": "2026-11-01", "title": title,
                 "history": [{"type": "note", "text": f"duplicate of #{j}"}]} for i, j in ((3, 2), (2, 3))]
        self.dupes(loop, apply=True)
        self.assertEqual(self.card_ids(), {"3"})  # a loop: the rows stay, and the run ends

    def test_the_cards_are_grouped_by_their_rows_and_by_the_model(self):
        self.add(title="Lagerleiter", jd=JD, card="101")
        self.add(title="Disponent", jd=JD, card="102")
        tasks = [{"id": 101, "status": "todo", "created_at": "2026-11-01", "title": "Musterlager GmbH application: Lagerleiter (German) 80%"},
                 {"id": 102, "status": "todo", "created_at": "2026-11-02", "title": "Musterlager GmbH application: Disponent (German) 80%"}]
        self.assertEqual(self.dupes(tasks)[1], [])  # with no answer of the model: two jobs
        groups = self.dupes(tasks, same_role=same(YES))[1]
        self.assertEqual([(g["keep"], g["drop"]) for g in groups], [("101", ["102"])])

    def test_a_todo_card_with_the_ad_of_an_application_is_closed(self):
        self.add(jd=JD, card="101")
        apps = self.applications()
        tasks = [{"id": 101, "status": "todo", "created_at": "2026-11-10", "title": "Musterlager GmbH application: Lagerleiter (German) 80%"}]
        board, groups = self.dupes(tasks, apply=True, same_role=same(YES), apps=apps)
        self.assertEqual(groups, [{"keep": "applications/2026-11-09-beispiel-lagerleiter", "drop": ["101"], "title": tasks[0]["title"]}])
        self.assertEqual(board.calls, [("note", "101", "duplicate of applications/2026-11-09-beispiel-lagerleiter: already applied"),
                                       ("done", "101")])
        self.assertEqual(self.dupes(board, apply=True, same_role=same(YES), apps=apps)[1], [])

    def test_the_dated_copy_goes_to_the_folder_backups_beside_the_state_as_for_each_other_tool(self):
        job_same.dupes(self.db, DupeBoard([]), NOW, apply=True)
        self.assertEqual([p.name for p in Path(self.db).parent.iterdir() if p.is_dir() and list(p.glob("*.db"))], ["backups"])

    def test_a_board_that_gives_no_card_list_changes_nothing(self):
        with self.assertRaises(RuntimeError):
            job_same.dupes(self.db, lambda *args: None, NOW, apply=True, backup_dir=self.tmp / "b")
        self.assertFalse((self.tmp / "b").exists())


class Database(unittest.TestCase):
    def test_the_table_of_the_answers_is_part_of_the_state(self):
        with tempfile.TemporaryDirectory() as folder:
            job_state.connect(os.path.join(folder, "jobs.db")).close()
            con = sqlite3.connect(os.path.join(folder, "jobs.db"))
            self.assertEqual([r[1] for r in con.execute("pragma table_info(same_role)")], ["pair", "same", "quote", "why", "asked"])
            con.close()


if __name__ == "__main__":
    unittest.main()
