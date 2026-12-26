#!/usr/bin/env python3
"""The dry run and the undo of the expiry sweep. Each path comes from scripts/settings.py.

  python3 scripts/job_sweep.py dry          print each role that the next expiry sweep would close, with
                                            the reason. It reads the pages as the sweep does, and it
                                            changes no row and no card.
  python3 scripts/job_sweep.py undo [RUN]   give each role that one sweep closed its status and its reason
                                            from before that sweep, and each of its cards its column from
                                            before. RUN is the start of the search, as its pass.json and
                                            the run list show it. No RUN: the newest sweep.

The weekly search runs the sweep (job_pass.expiry_sweep). A sweep can close open roles by a fault: a
site that was down for a long time, or a wrong closed word of a pack. The undo is for that case.

dry: the addresses that it asks for are in the file fetch.jsonl of the folder DRY_FOLDER in the folder
of the runs. A page that is gone is read a second time after job_pass.RECHECK_GAP seconds, so a dry
run can take some minutes.

undo: it holds the lock of the searches (job_run.pass_lock) from its first read to its last write,
and it makes a dated copy of the state file first. A role is left as it is when it changed after the
sweep: its status is not "expired", its reason is not the reason of the sweep, or a later sweep closed
it too. The command names each role that it left. A card moves back only when the sweep saved its
column and the card has the "role closed" note of the search; then it gets one note. A card with no
saved column is named, and the user moves it by hand. The cards change before the rows, so an undo
that stopped at the board can run again. The date of the last check of a role and its mark "not
confirmed open" are not saved by the sweep: they stay.

Exit 0: done. Exit 1: no state file, no sweep, or no sweep with the stamp RUN.
Test: python3 scripts/test_job_sweep.py
"""
import argparse
import datetime as dt
import sqlite3
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import job_cards  # noqa: E402
import job_pass  # noqa: E402
import job_run  # noqa: E402
import job_sources  # noqa: E402
import job_state  # noqa: E402
import settings  # noqa: E402
import sources  # noqa: E402
from board import SWEEP_UNDONE  # noqa: E402

DRY_FOLDER = "sweep-dry"  # in the folder of the runs: the log of the addresses of each dry run


class SweepError(Exception):
    """The command cannot run: the message says why."""


def _state(db):
    if not Path(db).exists():  # a connection would make an empty state file
        raise SweepError("no state file: no search ran yet")


def _cards(board):
    """{card id: card} of the board."""
    tasks = board("list")
    return {str(t["id"]): t for t in tasks} if isinstance(tasks, list) else {}


def dry(db, now, check, board=None, off=None):
    """The roles that a sweep at now would close: [{key, company, title, card_id, why}]. The state file is
    opened for reading only. check and off are the ones of job_pass.expiry_sweep. board gives the card
    list, so that no page of a done card is read; None, or a board that fails, reads for each row."""
    _state(db)
    cards = None
    if board:
        try:
            cards = {card: t.get("status") for card, t in _cards(board).items()} or None
        except Exception as e:
            print(f"the board gave no card list, the dry run checks each row: {type(e).__name__}", file=sys.stderr)
    con = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        closed = job_pass.expiry_sweep(con, now, check, cards, dry=True, off=off)
        rows = {r["key"]: dict(r) for r in con.execute("select key, company, title, card_id from jobs")}
    finally:
        con.close()
    return [{**rows[key], "why": why} for key, why in closed.items()]


def undo(db, board, run=None, now=None):
    """Undo one sweep (run: its stamp in the table swept; None: the newest). The caller holds the lock of
    the searches. Returns {run, restored: [key], left: [key], cards: [card id that moved back],
    by_hand: [card id with no saved column]}."""
    _state(db)
    con = job_state.connect(db)
    try:
        if run is None:
            newest = con.execute("select run_at from swept order by rowid desc limit 1").fetchone()
            if not newest:
                raise SweepError("no sweep closed a role: nothing to undo")
            run = newest["run_at"]
        saved = con.execute("select rowid, * from swept where run_at=? order by rowid", (run,)).fetchall()
        if not saved:
            raise SweepError(f"no sweep with the stamp {run} closed a role")
        job_state.backup(db, Path(db).parent / "backups", now or dt.datetime.now())
        restored, left, before = [], [], {}
        for s in saved:
            row = con.execute("select status, drop_reason, card_id from jobs where key=?", (s["key"],)).fetchone()
            later = con.execute("select 1 from swept where key=? and rowid>? and run_at!=?", (s["key"], s["rowid"], run)).fetchone()
            if not row or later or (row["status"], row["drop_reason"]) != ("expired", s["why"]):
                left.append(s["key"])
                continue
            restored.append((s["status"], s["drop_reason"], s["key"]))
            if row["card_id"]:
                before[str(row["card_id"])] = s["card"]
        cards, moved, by_hand = _cards(board) if before else {}, [], []
        for card, was in before.items():
            task = cards.get(card)
            if not task or not job_cards.closed_note(task):  # the search did not touch this card
                continue
            if not was:
                if task.get("status") == "done":
                    by_hand.append(card)
                continue
            if task.get("status") != was:
                board("move", card, was)
                moved.append(card)
            board("note", card, f"{SWEEP_UNDONE}: the expiry sweep of {run} closed this role by a fault. The role is open again.")
        with con:
            con.executemany("update jobs set status=?, drop_reason=? where key=?", restored)
    finally:
        con.close()
    return {"run": run, "restored": [key for _, _, key in restored], "left": left, "cards": moved, "by_hand": by_hand}


def parse(argv=None):
    p = argparse.ArgumentParser(description="The dry run and the undo of the expiry sweep of the weekly search.")
    actions = p.add_subparsers(dest="action", required=True)
    actions.add_parser("dry", help="print the roles that the next sweep would close; change nothing")
    actions.add_parser("undo", help="give the roles and the cards of one sweep their state from before") \
        .add_argument("run", nargs="?", help="the start of the search that ran the sweep (default: the newest sweep)")
    return p.parse_args(argv)


def main(argv=None, board=None, check=None, off=None):
    """board, check and off are stand-ins in tests."""
    args = parse(argv)
    board = board or job_cards.board_cli
    db, runs = Path(settings.path("database")), Path(settings.path("runs"))
    try:
        _state(db)
        if args.action == "undo":
            with job_run.pass_lock(runs):
                done = undo(db, board, args.run)
            print(f"sweep {done['run']}: {len(done['restored'])} roles have their status from before, "
                  f"{len(done['cards'])} cards moved back")
            for key in done["left"]:
                print(f"left as it is, it changed after the sweep: {key}")
            for card in done["by_hand"]:
                print(f"card {card}: its column from before the sweep is not saved, move it by hand")
            return 0
        if check is None:
            items = sources.load_all()
            check, off = job_sources.page_check(items), lambda url: sources.off(items, url)  # noqa: E731
        (runs / DRY_FOLDER).mkdir(parents=True, exist_ok=True)
        print(f"reading the pages; a page that is gone is read again after {job_pass.RECHECK_GAP} seconds", file=sys.stderr)
        with job_run.fetch_log(runs / DRY_FOLDER):
            closing = dry(db, dt.datetime.now(), check, board, off)
        for r in closing:
            print(f"{r['company']} | {r['title']} | card {r['card_id'] or '-'} | {r['why']}")
        print(f"the next sweep would close {len(closing)} roles; no row and no card was changed")
        return 0
    except SweepError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
