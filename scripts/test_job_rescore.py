#!/usr/bin/env python3
"""Tests of scripts/job_rescore.py: the saved roles are scored again after the scoring rules changed.

No test opens an address and no test calls a model: the scorer of each test is a function of
the test, and it reads the scoring rules of the temporary personal folder. The board is a
stand-in that keeps its cards. Each employer, title and place is invented.

Run: python3 scripts/test_job_rescore.py
"""
import contextlib
import datetime as dt
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_pass  # noqa: E402
import job_rescore as rescore  # noqa: E402
import job_run  # noqa: E402
import job_same  # noqa: E402
import job_state  # noqa: E402
import limits  # noqa: E402
import settings  # noqa: E402
from test_job_flags import make_person  # noqa: E402

NOW = dt.datetime(2026, 11, 8, 9, 0)
COMPANIES = ("Alder", "Birch", "Cedar", "Dogwood", "Elm", "Fir", "Ginkgo", "Hazel")
TITLES = ("Nurse", "Baker", "Driver", "Welder", "Roofer", "Farmer", "Tailor", "Mason")
TOKENS = 1000  # the tokens of one model call of the stand-in


def parts(total):
    """The parts of a score with this sum."""
    out = {}
    for name, most in job_pass.CAPS.items():
        out[name] = min(most, total)
        total -= out[name]
    return out


class Board:
    """A board that keeps its cards: list gives them, edit changes the title and the horizon, note adds a note to a card."""

    def __init__(self):
        self.tasks, self.calls = [], []

    def card(self, number, title, when, status="todo"):
        self.tasks.append({"id": number, "title": title, "when": when, "status": status, "history": []})

    def __call__(self, *args):
        self.calls.append(args)
        if args[0] == "list":
            return [dict(t) for t in self.tasks]
        task = next(t for t in self.tasks if str(t["id"]) == str(args[1]))
        if args[0] == "edit":
            task.update({name.lstrip("-"): value for name, value in zip(args[2::2], args[3::2])})
        elif args[0] == "note":
            task["history"].append({"type": "note", "text": args[2]})
        elif args[0] in ("done", "block"):
            task["status"] = "done" if args[0] == "done" else "blocked"

    def of(self, number):
        return next(t for t in self.tasks if t["id"] == number)

    def notes(self, number):
        return [h["text"] for h in self.of(number)["history"]]


class Case(unittest.TestCase):
    def setUp(self):
        self.my = make_person(self)
        self.db = Path(settings.path("database"))
        self.db.parent.mkdir(parents=True, exist_ok=True)
        self.rules("Each ad: 80")
        self.board, self.calls = Board(), 0

    def rules(self, text):
        path = Path(settings.path("scoring-rules"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")

    def role(self, n, fit=80, status="open", card=None, ad=True, **more):
        """A saved role with the number n. Its ad names its number. Returns its key."""
        key = job_state.dedup_key(COMPANIES[n], TITLES[n], "Town")
        path = self.db.parent / f"ad-{n}.txt"
        path.write_text(f"The full text of the ad with the number {n} of the test.", encoding="utf-8")
        row = {"key": key, "company": COMPANIES[n], "title": TITLES[n], "location": "Town", "fit": fit, "status": status,
               "language": "English", "posted": "2026-11-01", "card_id": card, "jd_path": str(path) if ad else None, **more}
        con = job_state.connect(self.db)
        with con:
            con.execute(f"insert into jobs({', '.join(row)}) values({', '.join('?' * len(row))})", list(row.values()))
        con.close()
        return key

    def scorer(self, ads):
        """The stand-in of the model. The scoring rules name the score: "Each ad: N", or "Ad K: N" for one ad."""
        self.calls += 1
        log = next(Path(settings.path("runs")).glob("*-rescore*")) / "tokens.jsonl"
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"input_tokens": TOKENS}) + "\n")
        rules, out = Path(settings.path("scoring-rules")).read_text(encoding="utf-8"), []
        for i, ad in enumerate(ads):
            number = ad.split("number ")[1].split()[0]
            own = [line for line in rules.splitlines() if line.startswith((f"Ad {number}:", "Each ad:"))]
            out.append({"id": f"r{i}", "must_haves": 3, "real_gaps": 0, "parts": parts(int(own[-1].split(": ")[1]))})
        return out

    def run_command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = rescore.main(list(args), scorer=self.scorer, board=self.board, now=NOW)
        self.out = out.getvalue()
        return code

    def row(self, key):
        con = job_state.connect(self.db)
        row = con.execute("select status, fit from jobs where key=?", (key,)).fetchone()
        con.close()
        return tuple(row)

    def log(self):
        folder = sorted(Path(settings.path("runs")).glob("*-rescore*"))[-1]
        return json.loads((folder / "pass.json").read_text(encoding="utf-8"))


class NewRules(Case):
    def test_new_rules_give_the_new_fit_and_the_new_horizon_of_the_card(self):
        key = self.role(0, fit=90, card="7")
        self.board.card(7, "Alder application: Nurse (English) 90%", job_pass.horizon(90, False))
        self.rules("Each ad: 62")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual(self.row(key), ("open", 62))
        card = self.board.of(7)
        self.assertEqual(card["title"], "Alder application: Nurse (English) 62%")
        self.assertEqual(card["when"], job_pass.horizon(62, False))
        self.assertNotEqual(card["when"], job_pass.horizon(90, False))
        self.assertIn("fit 62% (was 90%)", self.board.notes(7)[0])
        self.assertIn("roles scored again: 1 of 1", self.out)

    def test_a_horizon_that_the_old_fit_did_not_give_stays(self):
        self.role(0, fit=90, card="7")
        self.board.card(7, "Alder application: Nurse (English) 90%", "later")  # the user moved the card
        self.rules("Each ad: 62")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual(self.board.of(7)["when"], "later")
        self.assertEqual(self.board.of(7)["title"], "Alder application: Nurse (English) 62%")

    def test_a_card_in_work_gets_a_note_only(self):
        self.role(0, fit=90, card="7")
        self.board.card(7, "Alder application: Nurse (English) 90%", "now", status="doing")
        self.rules("Each ad: 62")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual(self.board.of(7)["title"], "Alder application: Nurse (English) 90%")
        self.assertEqual(self.board.of(7)["when"], "now")
        self.assertIn("The card is in work", self.board.notes(7)[0])

    def test_a_role_that_falls_below_the_threshold_keeps_its_card(self):
        key = self.role(0, fit=90, card="7")
        self.board.card(7, "Alder application: Nurse (English) 90%", "now")
        self.rules("Each ad: 30")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual(self.row(key), ("below_threshold", 30))
        self.assertEqual(self.board.of(7)["status"], "todo")
        self.assertIn("The card stays", self.board.notes(7)[0])
        self.assertNotIn("done", [call[0] for call in self.board.calls])

    def test_a_job_with_an_application_and_a_closed_role_are_not_scored(self):
        sent, closed = self.role(0, fit=90, status="applied", card="7"), self.role(1, fit=70, status="expired")
        marked = self.role(2, fit=None, status="needs_check", drop_reason=job_same.APPLIED_JD + "x")
        self.board.card(7, "Alder application: Nurse (English) 90%", "now", status="doing")
        self.rules("Each ad: 30")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual(self.calls, 0)
        self.assertEqual([self.row(sent), self.row(closed), self.row(marked)],
                         [("applied", 90), ("expired", 70), ("needs_check", None)])
        self.assertEqual(self.board.notes(7), [])

    def test_a_role_that_rises_over_the_threshold_waits_for_the_next_search(self):
        key = self.role(0, fit=30, status="below_threshold")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual(self.row(key), ("open", 80))
        self.assertIn("open roles with no job card: 1", self.out)

    def test_a_row_with_no_ad_copies_the_new_score_of_its_job(self):
        first = self.role(0, fit=90)
        con = job_state.connect(self.db)
        with con:  # the same job at another place, made from a card: it has no saved ad
            con.execute("insert into jobs(key, company, title, location, status, fit) values('other', 'Alder', 'Nurse',"
                        " 'Village', 'open', 90)")
        con.close()
        self.rules("Each ad: 62")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual([self.row(first), self.row("other")], [("open", 62), ("open", 62)])
        self.assertEqual(self.calls, 1)

    def test_a_role_that_failed_two_times_is_scored_again(self):
        key = self.role(0, fit=None, status="score_failed", drop_reason="parts missing or out of range")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual(self.row(key), ("open", 80))

    def test_a_saved_ad_that_is_gone_is_counted_and_the_other_roles_are_scored(self):
        gone, other = self.role(0, fit=90), self.role(1, fit=90)
        (self.db.parent / "ad-0.txt").unlink()
        self.rules("Each ad: 62")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual([self.row(gone)[0], self.row(other)], ["no_jd", ("open", 62)])
        self.assertIn("saved ad not readable: 1", self.out)

    def test_a_board_that_gives_no_list_stops_before_a_change(self):
        key = self.role(0, fit=90)
        self.board = lambda *args: None
        self.rules("Each ad: 62")
        self.assertEqual(self.run_command(), 1, self.out)
        self.assertEqual((self.calls, self.row(key)), (0, ("open", 90)))

    def test_the_run_is_in_the_run_list_with_its_tokens(self):
        self.role(0)
        self.assertEqual(self.run_command(), 0, self.out)
        log = self.log()
        self.assertEqual((log["pass"], log["tokens"], log["roles"], log["stop"]), ("rescore", TOKENS, 1, ""))
        self.assertNotIn("sources", log)  # the first search of a new user stays the first search
        self.assertTrue(list((self.db.parent / "backups").glob("*.db")))


class Stops(Case):
    def setUp(self):
        super().setUp()
        for name, value in (("BATCH", 2), ("WORKERS", 1)):  # one call for each 2 ads, one call at a time
            patch = mock.patch.object(job_pass, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.keys = [self.role(n, fit=90) for n in range(6)]
        self.rules("Each ad: 62")

    def stopped_after(self, count):
        """One run that an error stops after the first `count` roles. Returns its exit code."""
        batches = job_pass._batches

        def breaks(con, scorer, waiting):
            batches(con, scorer, waiting[:count])
            raise OSError("the disk is full")
        with mock.patch.object(job_pass, "_batches", breaks):
            return self.run_command()

    def test_no_token_value_stops_the_run(self):
        settings.set("profile.limits.daily_search_tokens", 2 * TOKENS)  # the tokens of two of the three calls
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual(self.calls, 3)
        self.assertEqual([self.row(key)[1] for key in self.keys], [62] * 6)
        self.assertNotIn("token value", self.out)
        self.assertNotIn("keep their old score", self.out)
        self.assertEqual((self.log()["scored"], self.log()["tokens"]), (sorted(self.keys), 3 * TOKENS))
        self.assertFalse(hasattr(rescore, "LIMIT") or hasattr(rescore, "_capped"))

    def test_the_next_run_with_the_same_rules_goes_on_after_a_stop(self):
        self.assertEqual(self.stopped_after(4), limits.STOP, self.out)
        self.assertEqual([self.row(key)[1] for key in self.keys], [62, 62, 62, 62, 90, 90])
        self.assertIn("roles that keep their old score: 2", self.out)
        self.assertEqual(self.run_command("--dry"), 0, self.out)
        self.assertIn("roles to score again: 2 (jobs: 2)", self.out)
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual(self.calls, 3)
        self.assertEqual([self.row(key)[1] for key in self.keys], [62] * 6)

    def test_new_rules_after_a_stop_score_each_role(self):
        self.assertEqual(self.stopped_after(4), limits.STOP, self.out)
        self.rules("Each ad: 55")
        self.assertEqual(self.run_command(), 0, self.out)
        self.assertEqual([self.row(key)[1] for key in self.keys], [55] * 6)

    def test_an_error_after_the_first_scores_still_changes_the_cards_of_the_scored_roles(self):
        self.board.card(7, "Alder application: Nurse (English) 90%", "now")
        con = job_state.connect(self.db)
        with con:
            con.execute("update jobs set card_id='7' where key=?", (self.keys[0],))
        con.close()
        batches = job_pass._batches

        def breaks(con, scorer, waiting):
            batches(con, scorer, waiting[:2])
            raise OSError("the disk is full")
        with mock.patch.object(job_pass, "_batches", breaks):
            self.assertEqual(self.run_command(), limits.STOP, self.out)
        self.assertEqual([self.row(key)[1] for key in self.keys], [62, 62, 90, 90, 90, 90])
        self.assertEqual(self.board.of(7)["title"], "Alder application: Nurse (English) 62%")
        self.assertIn("An error stopped the scoring (OSError)", self.out)
        self.assertNotIn("disk", self.out)
        self.assertEqual(self.log()["scored"], sorted(self.keys[:2]))

    def test_a_model_that_gives_no_score_changes_no_role(self):
        def dead(ads):
            raise RuntimeError("no model")
        self.scorer = dead
        self.assertEqual(self.run_command(), limits.STOP, self.out)
        self.assertEqual([self.row(key) for key in self.keys], [("open", 90)] * 6)
        self.assertIn("The model gave no score", self.out)


class Dry(Case):
    def test_the_dry_mode_prints_the_counts_and_changes_nothing(self):
        key = self.role(0, fit=90, card="7")
        self.role(1, fit=40, status="below_threshold")
        self.role(2, fit=90, status="applied")
        self.rules("Each ad: 62")
        self.assertEqual(self.run_command("--dry"), 0, self.out)
        self.assertIn("roles to score again: 2 (jobs: 2)", self.out)
        self.assertIn("model calls: about 1", self.out)
        self.assertEqual((self.calls, self.board.calls, self.row(key)), (0, [], ("open", 90)))
        self.assertFalse(Path(settings.path("runs")).exists() and list(Path(settings.path("runs")).iterdir()))

    def test_the_dry_mode_changes_no_byte_of_a_state_file_from_before_a_table(self):
        self.role(0, fit=90)
        con = job_state.connect(self.db)
        con.execute("drop table same_role")
        con.execute("pragma user_version=0")
        con.close()
        before = self.db.read_bytes()
        self.assertEqual(self.run_command("--dry"), 0, self.out)
        self.assertIn("roles to score again: 1 (jobs: 1)", self.out)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.db.parent.iterdir() if p.name.startswith(self.db.name)), [self.db.name])

    def test_no_state_of_the_search_and_no_rules_stop_before_a_change(self):
        self.assertEqual(self.run_command(), 1, self.out)
        self.assertIn("run one search first", self.out)
        self.role(0)
        Path(settings.path("scoring-rules")).unlink()
        self.assertEqual(self.run_command(), 1, self.out)
        self.assertIn("no scoring rules", self.out)
        self.assertEqual(self.calls, 0)
        self.assertFalse(list(Path(settings.path("runs")).glob("*-rescore*")))


if __name__ == "__main__":
    unittest.main()
