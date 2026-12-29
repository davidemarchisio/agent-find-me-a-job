#!/usr/bin/env python3
"""Tests of the job cards (scripts/job_cards.py): the cards of a search, their order, the cards of closed roles.

Each test puts rows into a database in a temporary folder. The board is a stand-in that records
each call; the last class runs the board of a temporary personal folder with Node.js. The words
of the country and the date format come from the pack of the example person. Each employer,
title and address is invented.

Run: python3 scripts/test_job_cards.py
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import board as real_board  # noqa: E402
import job_cards  # noqa: E402
import job_same  # noqa: E402
import job_state  # noqa: E402
import settings  # noqa: E402
from test_job_flags import PERSON, make_person  # noqa: E402

NOW = dt.datetime(2026, 11, 8, 9, 0)
SITE = "https://jobs.musterlager.example/"


def by_fit(row):
    """A stand-in of the rank of the search pass: the best fit first."""
    return -row["fit"]


class FakeBoard:
    """It records the calls of the board. add gives the next id. list gives the cards (it is not recorded),
    or `listed` when it is set: None for a list that cannot be read, an error to raise."""

    def __init__(self, fail_on=None, tasks=None, listed=...):
        self.calls, self.n, self.fail_on, self.tasks, self.listed = [], 100, fail_on, tasks or [], listed

    def __call__(self, *args):
        if args[0] == "list":
            if isinstance(self.listed, Exception):
                raise self.listed
            return [dict(t) for t in self.tasks] if self.listed is ... else self.listed
        if args[0] == "add":
            if self.fail_on == self.n - 99:  # this add fails
                raise RuntimeError("board down")
            self.n += 1
        self.calls.append(args)
        return {"id": self.n} if args[0] == "add" else None

    def adds(self):
        return [c[1] for c in self.calls if c[0] == "add"]


class ListBoard:
    """A board with cards in their order: list gives them, reorder moves one to the end, note adds a note to one."""

    def __init__(self, tasks):
        self.tasks, self.calls = tasks, []

    def __call__(self, *args):
        self.calls.append(args)
        if args[0] == "list":
            return [dict(t) for t in self.tasks]
        t = next(t for t in self.tasks if str(t["id"]) == str(args[1]))
        if args[0] == "reorder":
            self.tasks.remove(t)
            self.tasks.append(t)
        elif args[0] == "note":
            t["history"] = t.get("history", []) + [{"type": "note", "text": args[2]}]
        elif args[0] in ("done", "block"):
            t["status"] = "done" if args[0] == "done" else "blocked"

    def ids(self, status="todo"):
        return [t["id"] for t in self.tasks if t["status"] == status]

    def changes(self):
        return [c for c in self.calls if c[0] != "list"]


class Rows(unittest.TestCase):
    person = {}

    def setUp(self):
        self.my = make_person(self, **self.person)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.db = self.tmp / "jobs.db"

    def add(self, title, company="Musterlager GmbH", location="Stuttgart", fit=80, status="open", **more):
        """A row of the database. Returns its key."""
        key = job_state.dedup_key(company, title, location)
        row = {"key": key, "company": company, "title": title, "location": location, "fit": fit, "status": status,
               "language": "English", "urls": json.dumps([SITE + title.replace(" ", "-")]), "posted": "2026-11-01", **more}
        con = job_state.connect(self.db)
        with con:
            con.execute(f"insert into jobs({', '.join(row)}) values({', '.join('?' * len(row))})", list(row.values()))
        con.close()
        return key

    def ranked(self, *roles):
        """The result of a pass for (key, horizon) pairs, in rank order."""
        con = job_state.connect(self.db)
        job = job_same.jobs(con)
        con.close()
        return [{"key": key, "job": job[key], "horizon": horizon} for key, horizon in roles]

    def rows(self):
        con = job_state.connect(self.db)
        found = [dict(r) for r in con.execute("select * from jobs order by rowid")]
        con.close()
        return found

    def run_sql(self, sql, *args):
        con = job_state.connect(self.db)
        with con:
            con.execute(sql, args)
        con.close()


class Create(Rows):
    def test_cards_by_horizon_and_then_by_rank_with_the_title_and_the_first_note(self):
        later = self.add("Schichtleiter Lager", fit=52)
        nxt = self.add("Teamleiter Lager", fit=65, language="German")
        now = self.add("Lagerleiter", deadline="2026-12-01")
        fake = FakeBoard()
        made = job_cards.create_cards(self.db, self.ranked((later, "later"), (nxt, "next"), (now, "now")), NOW, fake)
        self.assertEqual(fake.adds(), ["Musterlager GmbH application: Lagerleiter (English) 80%",
                                       "Musterlager GmbH application: Teamleiter Lager (German) 65%",
                                       "Musterlager GmbH application: Schichtleiter Lager (English) 52%"])
        self.assertEqual(fake.calls[0][2:], ("--initiative", "application", "--when", "now"))
        self.assertEqual(fake.calls[1], ("note", "101", f"Ad: {SITE}Lagerleiter (job-search 08.11.2026). Deadline 01.12.2026."))
        self.assertEqual(made, [("101", now), ("102", nxt), ("103", later)])
        self.assertEqual({r["key"]: r["card_id"] for r in self.rows()}, {now: "101", nxt: "102", later: "103"})

    def test_the_first_note_names_what_the_user_must_know(self):
        key = self.add("Lagerleiter", posted=None, spacing_blocked=1, urls="[]")
        fake = FakeBoard()
        ranked = self.ranked((key, "now"))
        job_cards.create_cards(self.db, ranked, NOW, fake)
        self.assertEqual(fake.calls[1][2], "Ad: none (job-search 08.11.2026). No posting date. Blocked by a company spacing limit.")
        self.run_sql("update jobs set card_id=null")
        ranked[0].update(send_after="2026-11-20", spacing_note="Application 4 in two weeks.")
        job_cards.create_cards(self.db, ranked, NOW, fake)
        self.assertTrue(fake.calls[-1][2].endswith(
            "Blocked by a company spacing limit: send after 20.11.2026. Application 4 in two weeks."))

    def test_a_job_whose_link_no_program_can_open_keeps_its_card_and_the_note_says_that_the_user_opens_it(self):
        closed, readable = "https://feed.example/go/1", "https://werk.example/jobs/1"
        for urls, says, first in (([closed], True, closed), ([closed, readable], False, readable)):
            self.run_sql("delete from jobs")
            key, fake = self.add("Lagerleiter", urls=json.dumps(urls)), FakeBoard()
            with mock.patch.object(job_cards.sources, "load_all",
                                   lambda: [{"address": "https://feed.example/api?q={q}", "feed": {"by_hand": True}}]):
                job_cards.create_cards(self.db, self.ranked((key, "now")), NOW, fake)
            note = fake.calls[1][2]
            self.assertEqual((job_cards.BY_HAND in note, note.split()[1]), (says, first))

    def test_the_first_note_says_when_the_company_is_the_name_of_the_job_source(self):
        notes = {}
        for source, company in (("feed:Amt", "Amt"), ("site:Amt (de)", "Amt"), ("feed:Amt", "Kranwerk"), ("ats:Amt", "Amt")):
            self.run_sql("delete from jobs")
            key = self.add("Lagerleiter", company=company, source=source)
            fake = FakeBoard()
            job_cards.create_cards(self.db, self.ranked((key, "now")), NOW, fake)
            notes[source, company] = fake.calls[1][2].endswith(job_cards.NO_EMPLOYER)
        self.assertEqual(list(notes.values()), [True, True, False, False])  # an employer board is its own employer

    def test_two_jobs_of_a_source_that_names_no_employer_get_two_cards_with_one_title(self):
        keys = []
        for number in (1, 2):
            key = self.add("Lagerleiter", company="Amt", source="feed:Amt", urls=json.dumps([f"{SITE}stelle/{number}"]))
            keys.append(job_state.stand_in_key(key, f"{SITE}stelle/{number}"))
            self.run_sql("update jobs set key=? where key=?", keys[-1], key)
        fake = FakeBoard()
        made = job_cards.create_cards(self.db, self.ranked((keys[0], "now"), (keys[1], "now")), NOW, fake)
        self.assertEqual((len(made), len(fake.adds()), len(set(fake.adds()))), (2, 2, 1))  # two cards, the same title
        notes = [call[2] for call in fake.calls if call[0] == "note"]
        self.assertEqual([f"{SITE}stelle/{number}" in note for number, note in zip((1, 2), notes)], [True, True])
        self.assertEqual(len({row["card_id"] for row in self.rows()}), 2)
        fake.tasks = [{"id": card, "title": title, "status": "todo"} for (card, _), title in zip(made, fake.adds())]
        again = job_cards.create_cards(self.db, self.ranked((keys[0], "now"), (keys[1], "now")), NOW, fake)
        self.assertEqual((again, len(fake.adds())), ([], 2))  # the next pass makes no new card: each row names its card

    def test_one_card_for_a_job_in_two_places_and_no_second_card_in_the_next_pass(self):
        first = self.add("Lagerleiter", location="Stuttgart")
        second = self.add("Lagerleiter", location="Dresden")
        fake = FakeBoard()
        job_cards.create_cards(self.db, self.ranked((first, "now"), (second, "now")), NOW, fake)
        self.assertEqual(len(fake.adds()), 1)
        self.assertIn(f" Locations: Stuttgart {SITE}Lagerleiter; Dresden {SITE}Lagerleiter.", fake.calls[1][2])
        self.assertEqual({r["card_id"] for r in self.rows()}, {"101"})
        third = self.add("Lagerleiter", location="Leipzig")
        fake.tasks = [{"id": 101, "status": "todo", "title": fake.adds()[0]}]
        job_cards.create_cards(self.db, self.ranked((first, "now"), (third, "now")), NOW, fake)
        self.assertEqual(len(fake.adds()), 1)
        self.assertEqual(fake.calls[-1], ("note", "101", f"Also at Leipzig: {SITE}Lagerleiter (job-search 08.11.2026)."))

    def test_a_card_made_by_hand_is_the_card_of_its_job(self):
        key = self.add("Lagerleiter")
        fake = FakeBoard(tasks=[{"id": 7, "status": "done", "title": "Musterlager GmbH application: Lagerleiter (Deutsch) 70%"}])
        self.assertEqual(job_cards.create_cards(self.db, self.ranked((key, "now")), NOW, fake), [])
        self.assertEqual(fake.calls, [])  # a done card gets no note
        self.assertEqual(self.rows()[0]["card_id"], "7")

    def test_an_error_of_the_board_keeps_the_finished_cards(self):
        keys = [self.add("Lagerleiter"), self.add("Teamleiter Lager")]
        ranked = self.ranked(*((key, "now") for key in keys))
        with self.assertRaises(RuntimeError):
            job_cards.create_cards(self.db, ranked, NOW, FakeBoard(fail_on=2))
        self.assertEqual([r["card_id"] for r in self.rows()], ["101", None])
        fake = FakeBoard(tasks=[{"id": 101, "status": "todo", "title": "Musterlager GmbH application: Lagerleiter (English) 80%"}])
        job_cards.create_cards(self.db, ranked, NOW, fake)
        self.assertEqual(fake.adds(), ["Musterlager GmbH application: Teamleiter Lager (English) 80%"])

    def test_a_board_list_that_cannot_be_read_stops_before_a_card_is_made(self):
        ranked = self.ranked((self.add("Lagerleiter"), "now"))
        for listed in (None, RuntimeError("board list failed")):
            fake = FakeBoard(listed=listed)
            with self.assertRaises(RuntimeError):
                job_cards.create_cards(self.db, ranked, NOW, fake)
            self.assertEqual(fake.calls, [])
        self.assertIsNone(self.rows()[0]["card_id"])


class OtherPack(Rows):
    person = {"add": {"date_format": "%m/%d/%Y"}}

    def test_a_date_has_the_format_of_the_pack(self):
        key = self.add("Lagerleiter", deadline="2026-12-01")
        fake = FakeBoard()
        job_cards.create_cards(self.db, self.ranked((key, "now")), NOW, fake)
        self.assertEqual(fake.calls[1][2], f"Ad: {SITE}Lagerleiter (job-search 11/08/2026). Deadline 12/01/2026.")
        self.assertEqual(job_cards._date("Deadline 12/01/2026.", "deadline", job_cards.date_format()), "2026-12-01")

    def test_a_pack_with_no_format_gives_year_month_day(self):
        make_person(self, pack={})
        self.assertEqual(job_cards.date_format(), "%Y-%m-%d")
        key = self.add("Lagerleiter", deadline="2026-12-01")
        fake = FakeBoard()
        job_cards.create_cards(self.db, self.ranked((key, "now")), NOW, fake)
        self.assertEqual(fake.calls[1][2], f"Ad: {SITE}Lagerleiter (job-search 2026-11-08). Deadline 2026-12-01.")


class Sync(Rows):
    def test_the_dates_of_a_note(self):
        fmt = job_cards.date_format()
        self.assertEqual(fmt, "%d.%m.%Y")
        self.assertEqual(job_cards._date("Seen. Deadline 30.11.2026. Posted: 2026-11-02.", "deadline", fmt), "2026-11-30")
        self.assertEqual(job_cards._date("Seen. Deadline 30.11.2026. Posted: 2026-11-02.", "posted", fmt), "2026-11-02")
        self.assertEqual(job_cards._date("posted 2 Nov 2026, seen", "posted", "%d %b %Y"), "2026-11-02")
        for text in ("no date", "posted soon", "posted 31.13.2026", "posted 30.11."):
            self.assertIsNone(job_cards._date(text, "posted", fmt), text)

    def test_todo_cards_are_ordered_by_when_and_then_by_rank(self):
        for number, (title, fit) in enumerate((("Lagerleiter", 90), ("Teamleiter Lager", 80), ("Schichtleiter Lager", 70),
                                               ("Leiter Logistik", 60)), 1):
            self.add(title, fit=fit, card_id=str(number))
        fake = ListBoard([{"id": 9, "status": "todo", "when": "now"},  # a card made by hand: not moved
                          {"id": 4, "status": "todo", "when": "now"}, {"id": 1, "status": "todo", "when": "later"},
                          {"id": 3, "status": "applied", "when": "now"},  # sent: no todo card
                          {"id": 2, "status": "todo", "when": "now"}])
        job_cards.sync_cards(self.db, fake, rank_key=by_fit)
        self.assertEqual((fake.ids(), fake.ids("applied")), ([9, 2, 4, 1], [3]))
        calls = len(fake.calls)
        job_cards.sync_cards(self.db, fake, rank_key=by_fit)
        self.assertEqual(len(fake.calls), calls + 1)  # the order is right: only the list call

    def test_a_card_made_by_hand_gets_a_row_from_its_title_and_its_notes(self):
        self.add("Lagerleiter", fit=80, card_id="101")
        def card(number, title, when, note="", status="todo"):
            return {"id": number, "status": status, "when": when, "title": title, "created_at": "2026-11-05T10:00:00.000Z",
                    "history": [{"type": "note", "text": note}]}
        fake = ListBoard([
            card(5, "Kranwerk application: Teamleiter Lager (deutsch) 70%", "next",
                 "Ad: https://jobs.kranwerk.example/1 (job-search 05.11.2026). Posted 06.10.2026. Deadline 30.11.2026."),
            card(6, "Probe Spedition KG application: Schichtleiter Lager (English) 55%", "later"),
            card(7, "Beispiel Logistik AG application: Leiter Logistik (English) 90%", "now", "Posted 2026-11-02."),
            card(8, "Nordhafen Umschlag Betrieb application: Lagerleiter (English) 95%", "now", status="done"),
            card(10, "Nordhafen Umschlag Betrieb application: Leiter Lager (English) 85%", "now", status="interview"),
            {"id": 9, "status": "todo", "when": "now", "title": "Write the cover letter again"},
            {"id": 101, "status": "todo", "when": "now", "title": "Musterlager GmbH application: Lagerleiter (English) 80%"}])
        job_cards.sync_cards(self.db, fake, aliases={}, rank_key=by_fit)
        self.assertEqual(fake.ids(), [9, 7, 101, 5, 6])  # now, then next, then later; in now the better fit first
        got = {r["card_id"]: r for r in self.rows()}
        self.assertEqual(set(got), {"5", "6", "7", "101"})
        self.assertEqual((got["5"]["company"], got["5"]["title"], got["5"]["fit"], got["5"]["status"], got["5"]["language"]),
                         ("Kranwerk", "Teamleiter Lager", 70, "open", "Deutsch"))
        self.assertEqual((json.loads(got["5"]["urls"]), got["5"]["posted"], got["5"]["deadline"], got["5"]["source"]),
                         (["https://jobs.kranwerk.example/1"], "2026-10-06", "2026-11-30", "board"))
        self.assertEqual((got["7"]["posted"], got["6"]["posted"], got["6"]["urls"]), ("2026-11-02", None, "[]"))
        calls = len(fake.calls)
        job_cards.sync_cards(self.db, fake, aliases={}, rank_key=by_fit)
        self.assertEqual((len(fake.calls), len(self.rows())), (calls + 1, 4))  # no row two times, the order is right
        again = self.add("Teamleiter Lager", company="Kranwerk", location="Dresden")
        later = FakeBoard(tasks=fake.tasks)
        job_cards.create_cards(self.db, self.ranked((again, "now")), NOW, later)
        self.assertEqual(later.adds(), [])  # the job of a card made by hand gets no second card

    def test_a_card_made_by_hand_reads_the_title_list_of_the_person(self):
        fake = ListBoard([{"id": 5, "status": "todo", "when": "now", "title": "Kranwerk application: Lagerleiter (English) 70%"}])
        with self.assertRaises(OSError):  # no title list in this folder: the search stops
            job_cards.sync_cards(self.db, fake, rank_key=by_fit)
        self.assertEqual(self.rows(), [])
        shutil.copy(os.path.join(PERSON, "search", "title-list.json"), settings.path("titles"))
        job_cards.sync_cards(self.db, fake, rank_key=by_fit)
        self.assertEqual(self.rows()[0]["low_competition"], 1)  # the title is on the list

    def test_the_card_of_a_closed_role_gets_one_note_and_a_todo_card_is_done(self):
        for number, (title, status) in enumerate((("Lagerleiter", "expired"), ("Teamleiter Lager", "open"),
                                                  ("Schichtleiter Lager", "expired")), 1):
            self.add(title, status=status, card_id=str(number), drop_reason="deadline passed" if status == "expired" else None)
        fake = ListBoard([{"id": 1, "status": "applied", "when": "now"}, {"id": 2, "status": "todo", "when": "now"},
                          {"id": 3, "status": "todo", "when": "now"}])
        job_cards.sync_cards(self.db, fake, rank_key=by_fit)
        job_cards.sync_cards(self.db, fake, rank_key=by_fit)
        self.assertEqual(fake.changes(), [("note", "1", "role closed: deadline passed"),
                                          ("note", "3", "role closed: deadline passed"), ("done", "3")])
        self.assertEqual((fake.ids("applied"), fake.ids()), ([1], [2]))
        done = ListBoard([{"id": 1, "status": "done", "when": "now"}])
        job_cards.sync_cards(self.db, done, rank_key=by_fit)
        self.assertEqual(done.changes(), [])  # no note for a done card

    def test_a_card_with_two_rows_closes_when_each_row_is_closed(self):
        self.add("Lagerleiter", location="Stuttgart", status="expired", card_id="1", drop_reason="page gone")
        self.add("Lagerleiter", location="Dresden", card_id="1")
        fake = ListBoard([{"id": 1, "status": "todo", "when": "now"}])
        job_cards.sync_cards(self.db, fake, rank_key=by_fit)
        self.assertEqual(fake.changes(), [])
        self.run_sql("update jobs set status='expired', drop_reason='page gone'")
        job_cards.sync_cards(self.db, fake, rank_key=by_fit)
        self.assertEqual(fake.changes(), [("note", "1", "role closed: page gone"), ("done", "1")])

    def test_a_todo_card_of_a_role_with_an_application_is_blocked(self):
        reason = job_same.APPLIED_JD + "2026-11-09-beispiel-lagerleiter"
        self.add("Lagerleiter", status="needs_check", card_id="1", drop_reason=reason)
        fake = ListBoard([{"id": 1, "status": "todo", "when": "now"}])
        job_cards.sync_cards(self.db, fake, rank_key=by_fit)
        self.assertEqual(fake.changes(), [("block", "1", f"already applied? {reason} (job-search): check before applying")])

    def test_the_default_rank_is_the_one_of_the_search_pass(self):
        fake = ListBoard([])
        try:
            import job_pass  # noqa: F401
        except ImportError:  # the search pass is not in this folder yet: the order cannot be made
            with self.assertRaises(ImportError):
                job_cards.sync_cards(self.db, fake)
        else:
            job_cards.sync_cards(self.db, fake)
        self.assertEqual(fake.calls, [("list",)])


class Read(Rows):
    def test_the_row_of_a_card(self):
        self.add("Lagerleiter", fit=60, card_id="101", location="Dresden")
        self.add("Lagerleiter", fit=80, card_id="101", deadline="2026-12-01", contact="Erika Musterfrau",
                 fit_reasons=json.dumps({"strengths": ["leads a team"]}))
        got = job_cards.row_for_card(self.db, 101, rules="")
        self.assertEqual((got["title"], got["fit"], got["deadline"], got["contact"]),
                         ("Lagerleiter", 80, "2026-12-01", "Erika Musterfrau"))
        self.assertEqual((got["urls"], got["fit_reasons"]), ([SITE + "Lagerleiter"], {"strengths": [], "not_shown": 1}))
        self.assertIsNone(job_cards.row_for_card(self.db, "999"))
        self.run_sql("update jobs set fit_reasons='no JSON'")
        self.assertIsNone(job_cards.row_for_card(self.db, "101", rules="")["fit_reasons"])  # no reason of the model as it is

    def test_a_reason_that_fits_is_on_a_job_card_only_with_its_origin_in_the_scoring_rules(self):
        rules = "## Experience\n- Led a warehouse team of twelve people for three years.\n"
        saved = {"strengths": ["leads a team [from: warehouse team of twelve people]",  # the rules hold these words
                               "speaks Danish [from: fluent Danish in daily work]",  # the rules do not hold them
                               "ten years of SAP"],  # no origin named
                 "gaps": ["no forklift licence"], "flags": ["shift work"]}
        self.add("Lagerleiter", fit=80, card_id="101", fit_reasons=json.dumps(saved))
        shown = job_cards.row_for_card(self.db, 101, rules=rules)["fit_reasons"]
        self.assertEqual(shown, {"strengths": ['leads a team (the scoring rules say: "warehouse team of twelve people")'],
                                 "gaps": ["no forklift licence"], "flags": ["shift work"], "not_shown": 2})
        self.assertNotIn("Danish", json.dumps(shown))
        with_no_rules = job_cards.row_for_card(self.db, 101)["fit_reasons"]  # the person of the test has no scoring rules
        self.assertEqual((with_no_rules["strengths"], with_no_rules["not_shown"]), ([], 3))

    def test_one_command_shows_a_job_by_its_card_or_its_number(self):
        ad = self.tmp / "ad.md"
        ad.write_text("Lagerleiter. Sie führen zehn Personen.", encoding="utf-8")
        parts = dict(zip(("p_must", "p_work", "p_level", "p_domain", "p_practical"), (30, 20, 15, 10, 5)))
        flag = 'relocation: Kiel (the ad says: "Der Umzug ist nötig.")'
        self.add("Lagerleiter", card_id="101", jd_path=str(ad), flag="instruction in the ad", **parts,
                 fit_reasons=json.dumps({"gaps": ["SAP"], "flags": [flag], "quotes": {"must": "Sie führen zehn Personen."}}))
        self.add("Schichtleiter Lager", fit=None, status="dropped", drop_reason="hard requirement: a forklift licence")
        shown = job_cards.show(self.db, card="101", rules="")
        self.assertIn('must 30, the ad says: "Sie führen zehn Personen."', shown)
        for part in ("80% | Lagerleiter | Musterlager GmbH | Stuttgart", "work 20: no quote",
                     "gap: SAP", f"flag: {flag}", "the check for instructions: instruction in the ad", SITE + "Lagerleiter",
                     "Sie führen zehn Personen."):
            self.assertIn(part, shown)
        dropped = job_cards.show(self.db, number=2, rules="")
        self.assertIn("no score, dropped: hard requirement: a forklift licence", dropped)
        self.assertIn("no text of the ad is saved", dropped)
        self.assertEqual(job_cards.show(self.db, number=1, rules=""), shown)
        self.assertIsNone(job_cards.show(self.db, card="999", rules=""))
        self.assertIsNone(job_cards.show(self.tmp / "none.db", number=1, rules=""))
        self.assertEqual(job_cards.job_list(self.db, "schicht musterlager"),
                         ["2. no score, dropped: hard requirement: a forklift licence | Schichtleiter Lager | Musterlager GmbH | Stuttgart"])
        self.assertEqual([line.split(".")[0] for line in job_cards.job_list(self.db)], ["1", "2"])

    def test_the_command_line_shows_a_job_and_the_list(self):
        self.add("Lagerleiter", card_id="101")
        run = lambda *args: subprocess.run([sys.executable, "-B", job_cards.__file__, *args], capture_output=True,  # noqa: E731
                                           text=True, env={**os.environ, settings.VARIABLE: self.my})
        os.makedirs(os.path.dirname(settings.path("database")), exist_ok=True)
        shutil.copy(self.db, settings.path("database"))
        for args in (("show", "101"), ("show", "--job", "1"), ("jobs",), ("jobs", "lager")):
            done = run(*args)
            self.assertEqual((done.returncode, "Lagerleiter" in done.stdout), (0, True), done.stderr)
        self.assertEqual([run(*args).returncode for args in (("show", "999"), ("show",), ("show", "--job", "x"))], [1, 2, 2])

    def test_no_database_gives_no_row_and_makes_no_file(self):
        self.assertIsNone(job_cards.row_for_card(self.tmp / "none.db", "101"))
        self.assertFalse((self.tmp / "none.db").exists())

    def test_the_roles_that_the_user_must_judge(self):
        self.add("Lagerleiter", status="needs_check", flag="instruction in the ad", drop_reason="a hard requirement")
        self.add("Teamleiter Lager", status="score_failed", first_seen="2026-11-01")
        self.add("Schichtleiter Lager")
        got = job_cards.needs_check(self.db)
        self.assertEqual([(r["status"], r["title"]) for r in got],
                         [("needs_check", "Lagerleiter"), ("score_failed", "Teamleiter Lager")])
        self.assertEqual((got[0]["url"], got[0]["flag"], got[0]["drop_reason"]),
                         (SITE + "Lagerleiter", "instruction in the ad", "a hard requirement"))

    def test_the_two_commands(self):
        self.add("Lagerleiter", card_id="101")
        self.add("Teamleiter Lager", status="score_failed")
        command = [sys.executable, "-B", job_cards.__file__]
        env = {**os.environ, settings.VARIABLE: self.my}
        r = subprocess.run([*command, "101", str(self.db)], capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, json.loads(r.stdout)["title"]), (0, "Lagerleiter"))
        r = subprocess.run([*command, "999", str(self.db)], capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        r = subprocess.run([*command, "needs-check", str(self.db)], capture_output=True, text=True, env=env)
        self.assertEqual([row["title"] for row in json.loads(r.stdout)], ["Teamleiter Lager"])
        r = subprocess.run(command, capture_output=True, text=True, env=env)  # no argument: the usage
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn("needs-check", r.stderr)


class SendAfter(Rows):
    """A card that a company spacing limit held back comes back after its day."""

    def card(self, number, fit, text, when="later", status="todo"):
        return {"id": number, "status": status, "when": when,
                "title": f"Musterlager GmbH application: Rolle {number} (English) {fit}%",
                "history": [{"type": "note", "text": f"Ad: {SITE}rolle (job-search 01.11.2026). {text}"}]}

    def test_a_card_whose_day_has_passed_moves_to_now_or_to_next_by_its_fit(self):
        held = "Blocked by a company spacing limit: send after {}."
        fake = FakeBoard(tasks=[
            self.card(1, 80, held.format("07.11.2026")),  # the day passed: now
            self.card(2, 65, held.format("2026-11-01")),  # the day passed: next
            self.card(3, 55, held.format("07.11.2026")),  # its fit gives later: it stays
            self.card(4, 80, held.format("08.11.2026")),  # the day is today: not passed
            self.card(5, 80, held.format("20.11.2026")),  # the day is not reached
            self.card(6, 80, "Blocked by a company spacing limit."),  # no day
            self.card(7, 80, "No posting date."),  # a card in later for another reason
            self.card(8, 80, held.format("07.11.2026"), status="blocked"),  # not a todo card
            self.card(9, 80, held.format("07.11.2026"), when="next")])  # the user moved it
        moved = job_cards.send_after(fake, NOW.date())
        self.assertEqual(moved, ["card 1: from later to now", "card 2: from later to next"])
        self.assertEqual(fake.calls, [("edit", "1", "--when", "now"), ("edit", "2", "--when", "next")])

    def test_the_newest_day_of_the_notes_holds_and_a_card_with_no_fit_stays(self):
        card = self.card(1, 80, "Blocked by a company spacing limit: send after 01.11.2026.")
        card["history"].append({"type": "note", "text": "send after 30.11.2026"})
        by_hand = {"id": 2, "status": "todo", "when": "later", "title": "A task of the user",
                   "history": [{"type": "note", "text": "send after 01.11.2026"}]}
        fake = FakeBoard(tasks=[card, by_hand])
        self.assertEqual(job_cards.send_after(fake, NOW.date()), [])
        self.assertEqual(fake.calls, [])

    def test_the_search_skill_runs_the_command_after_each_search(self):
        with open(os.path.join(ROOT, ".claude", "skills", "job-search", "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("After each search, run `python3 scripts/job_cards.py send-after`", text)
        self.assertIn("Ask no question for this change", text)

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_the_command_moves_the_card_on_the_board_of_the_personal_folder(self):
        settings.set("computer.tools.node", shutil.which("node"))
        real_board.cli("add", "Musterlager GmbH application: Lagerleiter (English) 80%", "--initiative", "application",
                       "--when", "later")
        real_board.cli("note", "1", "Blocked by a company spacing limit: send after 01.01.2020.")
        r = subprocess.run([sys.executable, "-B", job_cards.__file__, "send-after"], capture_output=True, text=True,
                           env={**os.environ, settings.VARIABLE: self.my})
        self.assertEqual((r.returncode, r.stdout), (0, "card 1: from later to now\n"), r.stderr)
        self.assertEqual(real_board.cli("list", "--when", "now")[0]["id"], 1)
        r = subprocess.run([sys.executable, "-B", job_cards.__file__, "send-after"], capture_output=True, text=True,
                           env={**os.environ, settings.VARIABLE: self.my})
        self.assertEqual(r.stdout, "no card to move\n")


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class OnTheBoard(Rows):
    def test_the_cards_of_a_search_are_on_the_board_of_the_personal_folder(self):
        settings.set("computer.tools.node", shutil.which("node"))
        first = self.add("Lagerleiter", deadline="2026-12-01")
        second = self.add("Teamleiter Lager", fit=65, status="expired", drop_reason="page gone")
        made = job_cards.create_cards(self.db, self.ranked((second, "later"), (first, "now")), NOW)
        self.assertEqual(made, [("1", first), ("2", second)])
        job_cards.sync_cards(self.db, rank_key=by_fit)
        with open(os.path.join(self.my, "board.json"), encoding="utf-8") as f:
            tasks = json.load(f)["tasks"]
        self.assertEqual([(t["title"], t["status"], t["when"], t["initiative"]) for t in tasks],
                         [("Musterlager GmbH application: Lagerleiter (English) 80%", "todo", "now", "application"),
                          ("Musterlager GmbH application: Teamleiter Lager (English) 65%", "done", "later", "application")])
        notes = [h["text"] for h in tasks[1]["history"] if h["type"] == "note"]
        self.assertEqual(notes, [f"Ad: {SITE}Teamleiter-Lager (job-search 08.11.2026).", "role closed: page gone"])
        self.assertEqual({h["by"] for t in tasks for h in t["history"]}, {settings.get("profile.board.actor")})
        real_board.cli("move", 1, "applied")
        self.assertEqual(real_board.cli("list", "--status", "applied")[0]["id"], 1)


if __name__ == "__main__":
    unittest.main()
