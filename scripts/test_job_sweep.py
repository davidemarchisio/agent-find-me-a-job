#!/usr/bin/env python3
"""Tests of the dry run and the undo of the expiry sweep (scripts/job_sweep.py).

Each test runs searches on stand-ins: the sources, the scorer, the pages and the board. No test
opens an address and no test calls a model. Each employer, title and address is invented.

Run: python3 scripts/test_job_sweep.py
"""
import contextlib
import copy
import datetime as dt
import io
import os
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_run  # noqa: E402
import job_state  # noqa: E402
import job_sweep  # noqa: E402
import settings  # noqa: E402
from board import ROLE_CLOSED, SWEEP_UNDONE  # noqa: E402
from test_job_flags import make_person  # noqa: E402
from test_job_pass import lead, src  # noqa: E402
from test_job_run import NOW, Case  # noqa: E402

TITLES = ("Gone", "Sent", "Old", "Live")
LATER = NOW + dt.timedelta(days=1)


class Board:
    """A board that keeps its cards: add makes a todo card, and done, move, block and note change it."""

    def __init__(self):
        self.tasks, self.fail = [], None

    def __call__(self, *args):
        if args[0] == self.fail:
            raise RuntimeError("the board cannot run")
        if args[0] == "list":
            return copy.deepcopy(self.tasks)
        if args[0] == "add":
            self.tasks.append({"id": len(self.tasks) + 1, "title": args[1], "status": "todo", "history": []})
            return {"id": len(self.tasks)}
        task = next(t for t in self.tasks if str(t["id"]) == str(args[1]))
        if args[0] == "note":
            task["history"].append({"type": "note", "text": args[2]})
        if args[0] in ("done", "move", "block"):
            task["status"] = {"done": "done", "block": "blocked"}.get(args[0]) or args[2]
        return None

    def card(self, title):
        return next(t for t in self.tasks if f": {title} " in t["title"])

    def status(self):
        return {title: self.card(title)["status"] for title in TITLES}


class Swept(Case):
    """Four roles with a card each. The card of Sent is in the column applied. Then one weekly search
    closes three of them: two pages are gone, and one deadline has passed."""

    def setUp(self):
        super().setUp()
        self.db, self.board = self.tmp / "jobs.db", Board()
        self.leads = {t: lead(title=t, **({"deadline": "2026-11-07"} if t == "Old" else {})) for t in TITLES}
        self.search(sources=[src("feed:a", list(self.leads.values()))], board=self.board)
        self.board("move", self.board.card("Sent")["id"], "applied")
        self.before = self.rows(), self.board.status()
        self.pages = {self.leads[t]["url"]: (404, "") for t in ("Gone", "Sent")}
        self.pages[self.leads["Live"]["url"]] = (200, "Apply now")

    def check(self, url):
        return self.pages[url]

    def sweep(self, now=NOW):
        folder = job_run.run_folder(self.tmp / "runs", now.date(), "weekly")
        return job_run.run("weekly", now, folder, self.db, [], lambda jds: [], {}, self.board, fetch=self.check,
                           sweep=self.check, off=lambda url: False, limits={}, aliases={})

    def rows(self):
        con = sqlite3.connect(self.db)
        con.row_factory = sqlite3.Row
        found = {r["title"]: dict(r) for r in con.execute("select * from jobs")}
        con.close()
        return found

    def state(self):
        return {t: (r["status"], r["drop_reason"]) for t, r in self.rows().items()}

    def set(self, sql, *args):
        con = job_state.connect(self.db)
        with con:
            con.execute(sql, args)
        con.close()


class Undo(Swept):
    def test_the_undo_of_a_sweep_gives_the_rows_and_the_cards_from_before(self):
        self.sweep()
        self.assertEqual([self.state()[t][0] for t in TITLES], ["expired"] * 3 + ["open"])
        self.assertEqual(self.board.status(), {"Gone": "done", "Sent": "applied", "Old": "done", "Live": "todo"})
        done = job_sweep.undo(self.db, self.board, now=NOW)
        self.assertEqual((self.rows(), self.board.status()), self.before)
        self.assertEqual((done["run"], len(done["restored"]), done["left"], done["by_hand"]),
                         (NOW.isoformat(timespec="seconds"), 3, [], []))
        self.assertEqual(sorted(done["cards"]), sorted(str(self.board.card(t)["id"]) for t in ("Gone", "Old")))
        for title in ("Gone", "Sent", "Old"):  # each card that got the note of the closed role gets the note of the undo
            notes = [h["text"] for h in self.board.card(title)["history"]]
            self.assertTrue(ROLE_CLOSED in notes[-2] and SWEEP_UNDONE in notes[-1], notes)
        self.assertFalse([h for h in self.board.card("Live")["history"] if SWEEP_UNDONE in h["text"]])

    def test_a_copy_of_the_state_file_is_made_before_the_undo(self):
        self.sweep()
        job_sweep.undo(self.db, self.board, now=LATER)
        newest = sorted((self.tmp / "backups").glob("jobs-*.db"))[-1]
        con = sqlite3.connect(newest)
        self.assertEqual(con.execute("select count(*) from jobs where status='expired'").fetchone()[0], 3)
        con.close()

    def test_a_second_undo_changes_nothing(self):
        self.sweep()
        job_sweep.undo(self.db, self.board, now=NOW)
        cards = self.board("list")
        again = job_sweep.undo(self.db, self.board, now=NOW)
        self.assertEqual((again["restored"], len(again["left"]), again["cards"]), ([], 3, []))
        self.assertEqual((self.rows(), self.board("list")), (self.before[0], cards))

    def test_a_row_that_changed_after_the_sweep_is_left(self):
        self.sweep()
        self.set("update jobs set status='applied', drop_reason='seen in the tracker' where title='Gone'")
        done = job_sweep.undo(self.db, self.board, now=NOW)
        self.assertEqual(self.state()["Gone"], ("applied", "seen in the tracker"))
        self.assertEqual([key.split("|")[1] for key in done["left"]], ["gone"])
        self.assertEqual(self.board.status()["Gone"], "done")  # the card of a row that is left is left too

    def test_the_undo_of_an_old_sweep_leaves_a_row_that_a_later_sweep_closed(self):
        self.sweep()
        job_sweep.undo(self.db, self.board, now=NOW)
        self.sweep(LATER)  # it closes the same three roles, with the same reasons
        done = job_sweep.undo(self.db, self.board, NOW.isoformat(timespec="seconds"), now=LATER)
        self.assertEqual((done["restored"], len(done["left"])), ([], 3))
        self.assertEqual([self.state()[t][0] for t in TITLES], ["expired"] * 3 + ["open"])
        done = job_sweep.undo(self.db, self.board, now=LATER)  # the default is the newest sweep
        self.assertEqual((done["run"], len(done["restored"])), (LATER.isoformat(timespec="seconds"), 3))
        self.assertEqual((self.state(), self.board.status()), ({t: (r["status"], r["drop_reason"])
                                                                for t, r in self.before[0].items()}, self.before[1]))

    def test_a_role_that_is_closed_again_gets_a_new_note(self):
        self.sweep()
        job_sweep.undo(self.db, self.board, now=NOW)
        self.sweep(LATER)
        notes = [h["text"] for h in self.board.card("Sent")["history"]]
        self.assertEqual([ROLE_CLOSED in n for n in notes[-3:]], [True, False, True], notes)
        self.assertEqual(self.board.status()["Gone"], "done")

    def test_a_card_with_no_saved_status_is_named_for_the_user(self):
        self.sweep()
        self.set("update swept set card=null")  # a sweep that got no card list from the board
        done = job_sweep.undo(self.db, self.board, now=NOW)
        self.assertEqual(sorted(done["by_hand"]), sorted(str(self.board.card(t)["id"]) for t in ("Gone", "Old")))
        self.assertEqual(self.board.status(), {"Gone": "done", "Sent": "applied", "Old": "done", "Live": "todo"})
        self.assertEqual({t: s for t, (s, _) in self.state().items()}, {t: r["status"] for t, r in self.before[0].items()})

    def test_a_board_that_fails_leaves_the_rows_and_the_undo_can_run_again(self):
        self.sweep()
        self.board.fail = "move"
        with self.assertRaises(RuntimeError):
            job_sweep.undo(self.db, self.board, now=NOW)
        self.assertEqual([self.state()[t][0] for t in TITLES], ["expired"] * 3 + ["open"])
        self.board.fail = None
        job_sweep.undo(self.db, self.board, now=NOW)
        self.assertEqual((self.rows(), self.board.status()), self.before)

    def test_no_sweep_and_an_unknown_sweep_are_errors(self):
        with self.assertRaisesRegex(job_sweep.SweepError, "no sweep"):
            job_sweep.undo(self.db, self.board, now=NOW)
        self.sweep()
        with self.assertRaisesRegex(job_sweep.SweepError, "2026-01-01"):
            job_sweep.undo(self.db, self.board, "2026-01-01T00:00:00", now=NOW)
        with self.assertRaisesRegex(job_sweep.SweepError, "no state file"):
            job_sweep.undo(self.tmp / "none.db", self.board, now=NOW)
        self.assertFalse((self.tmp / "none.db").exists())


class Dry(Swept):
    def test_a_dry_run_names_each_role_with_its_reason_and_changes_no_row(self):
        data = self.db.read_bytes()
        cards = self.board("list")
        got = job_sweep.dry(self.db, NOW, self.check, self.board, off=lambda url: False)
        self.assertEqual(sorted((r["title"], r["why"]) for r in got),
                         [("Gone", "url gone: 404"), ("Old", "deadline passed 2026-11-07"), ("Sent", "url gone: 404")])
        self.assertEqual({r["company"] for r in got}, {self.leads["Gone"]["company"]})
        self.assertEqual((self.rows(), self.board("list"), self.db.read_bytes()), (self.before[0], cards, data))
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("select count(*) from swept").fetchone()[0], 0)
        con.close()

    def test_a_dry_run_reads_no_page_of_a_done_card(self):
        self.board("done", self.board.card("Gone")["id"])
        got = job_sweep.dry(self.db, NOW, self.check, self.board, off=lambda url: False)
        self.assertEqual(sorted(r["title"] for r in got), ["Old", "Sent"])

    def test_a_dry_run_checks_each_row_when_the_board_gives_no_card_list(self):
        self.board("done", self.board.card("Gone")["id"])
        self.board.fail = "list"
        with contextlib.redirect_stderr(io.StringIO()) as said:
            got = job_sweep.dry(self.db, NOW, self.check, self.board, off=lambda url: False)
        self.assertEqual(sorted(r["title"] for r in got), ["Gone", "Old", "Sent"])
        self.assertIn("checks each row", said.getvalue())

    def test_a_dry_run_with_no_state_file_is_an_error_and_makes_no_file(self):
        with self.assertRaisesRegex(job_sweep.SweepError, "no state file"):
            job_sweep.dry(self.tmp / "none.db", NOW, self.check, self.board)
        self.assertFalse((self.tmp / "none.db").exists())


class Command(Swept):
    """The command on a personal folder in a temporary place, with the board and the pages of the test."""

    def setUp(self):
        super().setUp()
        make_person(self)
        self.db = Path(settings.path("database"))
        self.db.write_bytes((self.tmp / "jobs.db").read_bytes())
        self.runs = Path(settings.path("runs"))

    def command(self, *argv, code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            got = job_sweep.main(list(argv), board=self.board, check=self.check, off=lambda url: False)
        self.assertEqual(got, code, out.getvalue())
        return out.getvalue()

    def test_dry_prints_the_roles_and_writes_no_row(self):
        before = self.rows()
        out = self.command("dry")
        for title, why in (("Gone", "url gone: 404"), ("Old", "deadline passed 2026-11-07")):
            self.assertRegex(out, rf"{title}.*{why}")
        self.assertNotIn("Live", out)
        self.assertIn("3 roles", out)
        self.assertEqual(self.rows(), before)

    def test_undo_holds_the_lock_of_the_searches_while_it_writes(self):
        self.sweep()
        held, seen = [], []
        real = self.board.__call__

        @contextlib.contextmanager
        def lock(runs, *args, **more):
            held.append(Path(runs))
            yield
            held.pop()

        def board(*args):
            seen.append((args[0], list(held)))
            return real(*args)
        with mock.patch.object(job_run, "pass_lock", lock), mock.patch.object(job_sweep.job_state, "backup",
                                                                              side_effect=lambda *a: seen.append(("copy", list(held)))):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(job_sweep.main(["undo"], board=board), 0)
        self.assertTrue(seen and all(locks == [self.runs] for _, locks in seen), seen)
        self.assertEqual([self.state()[t][0] for t in TITLES], ["open"] * 4)
        self.assertIn("3 roles", out.getvalue())

    def test_undo_of_a_named_sweep_and_of_an_unknown_one(self):
        self.sweep()
        self.assertIn("no sweep", self.command("undo", "2026-01-01T00:00:00", code=1))
        self.assertIn("3 roles", self.command("undo", NOW.isoformat(timespec="seconds")))
        self.assertEqual(self.board.status(), self.before[1])


if __name__ == "__main__":
    unittest.main()
