#!/usr/bin/env python3
"""Score the saved roles again with the scoring rules of now. Use it after the scoring rules changed.

  python3 scripts/job_rescore.py         score again each role that has a saved ad and no application
  python3 scripts/job_rescore.py --dry   print the number of roles and of model calls: no model call, no change

Exit 0: each role was scored. Exit 3: the run stopped at the token value or the model gave no score;
the lines say which. Exit 1: the run did not start, or an error stopped it; the line says which.
After an error of the board the new scores are saved already.

The rules:
- A role is scored again when it has a score or a reason for no score (open, below the threshold,
  dropped, to judge by hand, failed two times) and a row of its job has a saved ad. The rows of one
  job (job_same) get one score. A job with an application, and a closed role, are not scored again.
- A dated copy of the state of the search is made first. No source is read.
- The run is one run by scripts: it has its own folder in the folder of the runs, and its tokens
  count in the run list and in the week. It stops when its tokens reach the value
  profile.limits.daily_search_tokens; the value 0 never stops it. The model calls that run at
  that moment (job_pass.WORKERS at most) still end. A role that was not scored keeps its old score. The next run with the same scoring rules goes on after the last role that was scored.
- A job card in todo gets the new fit in its title. Its horizon changes when the fit moves to
  another horizon and the card still has the horizon of the old fit: a horizon that the user or a
  company limit set stays. A card in another column gets a note only.
- No card is closed. A card whose role fell below the threshold, or lost its score, gets a note:
  the user decides. A role that is open now and has no card gets its card in the next search.

Test: python3 scripts/test_job_rescore.py
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import sqlite3
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import board as board_file  # noqa: E402
import job_cards  # noqa: E402
import job_pass  # noqa: E402
import job_run  # noqa: E402
import job_same  # noqa: E402
import job_scorer  # noqa: E402
import job_state  # noqa: E402
import limits  # noqa: E402
import settings  # noqa: E402

LABEL = "rescore"  # the name of the run in its folder and in the run list
AGAIN = (*job_same.USABLE, "score_failed")  # the states of a row that is scored again
RESET = ("drop_reason", *job_pass.COPIED)  # the columns that the scorer fills
SEARCH = "python3 scripts/job_run.py daily"
LIMIT = "profile.limits.daily_search_tokens"


class RescoreError(Exception):
    """A problem that the caller can fix. The text holds no value of an ad."""


def groups(con, done=()):
    """The rows to score again: one list of keys for each job, in the order of the rows. done: the keys
    that a stopped run scored with the same scoring rules."""
    job = job_same.jobs(con)  # kept answers only: no model is asked
    rows = con.execute("select key, status, drop_reason, jd_path from jobs order by rowid").fetchall()
    sent = {job[r["key"]] for r in rows
            if r["status"] == "applied" or (r["drop_reason"] or "").startswith(job_same.APPLIED_JD)}
    found, has_ad = {}, set()
    for r in rows:
        if r["status"] in AGAIN and job[r["key"]] not in sent:
            found.setdefault(job[r["key"]], []).append(r["key"])
            if r["jd_path"]:
                has_ad.add(job[r["key"]])
    return [keys for name, keys in found.items() if name in has_ad and not set(keys) <= set(done)]


def _restore(con, before, keys):
    """Each row of keys that still waits copies the new score of its job. A row whose job got none gets
    its old state back. Returns the keys with their old state."""
    marks = ",".join("?" * len(keys))
    waits = [k for (k,) in con.execute(f"select key from jobs where status='new' and key in ({marks})", keys)]
    job_pass._copy(con, job_same.jobs(con), waits)
    old = [k for (k,) in con.execute(f"select key from jobs where status='new' and key in ({marks})", keys)]
    with con:
        for key in old:
            con.execute(f"update jobs set status=?, {', '.join(c + '=?' for c in RESET)} where key=?",
                        (before[key]["status"], *(before[key][c] for c in RESET), key))
    return old


class TokenStop(Exception):
    """The tokens of the run reached the value: no more model call."""


def _capped(scorer, folder, limit):
    """The scorer, with a stop before each call when the tokens of the run reached limit (0: no stop)."""
    def call(ads):
        if limit and job_run.tokens(folder) >= limit:
            raise TokenStop()
        return scorer(ads)
    return call


def _fit(rows):
    """The best fit of the open rows, or None with no open row."""
    return max((r["fit"] for r in rows if r["status"] == "open" and r["fit"] is not None), default=None)


def _cards(before, rows, scored, tasks, board, day):
    """Change the job cards of the scored rows. Returns (cards with a new fit, cards whose role fell)."""
    by_card = {}
    for r in rows:
        if r["card_id"]:
            by_card.setdefault(str(r["card_id"]), []).append(r)
    moved = fell = 0
    for task in tasks:
        own = by_card.get(str(task["id"]), [])
        if task.get("status") == "done" or not any(r["key"] in scored for r in own):
            continue
        old, new = _fit([before[r["key"]] for r in own]), _fit(own)
        if old == new:
            continue
        head = f"Scored again on {day} with the scoring rules of now:"
        if new is None:  # no row of the card is open now
            best = max(own, key=lambda r: (r["key"] in scored, r["fit"] or 0))
            now = (f"fit {best['fit']}%, below the threshold of {job_pass.THRESHOLD}%" if best["status"] == "below_threshold"
                   else f"no score, {best['status']}: {best['drop_reason'] or 'no reason saved'}")
            board("note", str(task["id"]), f"{head} {now} (was {old}%). The card stays: you decide.")
            fell += 1
            continue
        moved += 1
        was = f"was {old}%" if old is not None else "it had no score"
        if task.get("status") != "todo":
            board("note", str(task["id"]), f"{head} fit {new}% ({was}). The card is in work: its title and its horizon stay.")
            continue
        title = task.get("title") or ""
        edit = ["--title", board_file._FIT.sub(f"{new}%", title)] if board_file._FIT.search(title) else []
        blocked = any(r["spacing_blocked"] for r in own)
        to = job_pass.horizon(new, blocked)
        turn = old is not None and task.get("when") == job_pass.horizon(old, blocked) != to
        if turn:
            edit += ["--when", to]
        if edit:
            board("edit", str(task["id"]), *edit)
        board("note", str(task["id"]), f"{head} fit {new}% ({was})."
                                       + (f" Horizon: {to} (was {task['when']})." if turn else ""))
    return moved, fell


def rescore(db, scorer, now, board, folder, limit=0, done=(), backup_dir=None):
    """Score the saved roles again and change their cards. Returns the report: counts, and the keys that were scored.

    The card list is read first, and then the dated copy is made: a board that cannot be read stops
    the run before a change. scorer is the scorer of the search pass (job_scorer.make_scorer); its
    token lines are in folder. limit: the tokens at which the run stops, 0 for no stop."""
    tasks = board("list")
    if not isinstance(tasks, list):
        raise RescoreError("the board gave no card list: nothing was scored")
    if not job_state.backup(db, backup_dir or Path(db).parent / "backups", now):
        raise RescoreError(f"no role is saved: run one search first: {SEARCH}")
    con = job_state.connect(db)
    try:
        todo = groups(con, done)
        keys = [key for part in todo for key in part]
        before = {r["key"]: dict(r) for r in con.execute("select * from jobs")}
        with con:  # each row of the job: a row that keeps its old score would give it back
            con.executemany(f"update jobs set status='new', {', '.join(c + '=null' for c in RESET)} where key=?",
                            [(key,) for key in keys])
        error = None
        try:
            job_pass._score(con, _capped(scorer, folder, limit))
        except Exception as e:  # the roles that have a new score keep it: their cards must still follow
            error = type(e).__name__
        finally:  # also after a stop by the user: no row stays with no score
            old = _restore(con, before, keys) if keys else []
        rows = [dict(r) for r in con.execute("select * from jobs order by rowid")]
    finally:
        con.close()
    scored, used, stop = set(keys) - set(old), job_run.tokens(folder), ""
    if error:  # the text of the error can hold a path or a value of an ad: only its kind is kept
        stop = f"An error stopped the scoring ({error}). Each role that was not scored keeps its old score."
    elif old and limit and used >= limit:
        stop = (f"The token value of one run by scripts is reached: {used / 1e6:.1f}M of {limit / 1e6:.1f}M. The run "
                "stopped, and each role that was not scored keeps its old score. To score the other roles, raise the "
                f"value (python3 scripts/settings.py set {LIMIT} NUMBER) and run the command again.")
    elif old:
        stop = "The model gave no score for some roles: they keep their old score. Run the command again later."
    moved, fell = _cards(before, rows, scored, tasks, board, now.strftime(job_cards.date_format()))
    if scored:
        job_cards.sync_cards(db, board)  # the order of the cards in each horizon, as after a search
    state = lambda name: sum(r["status"] == name for r in rows if r["key"] in scored)  # noqa: E731
    return {"roles": len(keys), "scored": sorted(scored), "open": state("open"),
            "below_threshold": state("below_threshold"), "dropped": state("dropped"), "needs_check": state("needs_check"),
            "score_failed": state("score_failed"), "no_ad": state("no_jd"), "cards_new_fit": moved, "cards_fell": fell,
            "open_no_card": sum(r["status"] == "open" and not r["card_id"] for r in rows if r["key"] in scored),
            "stop": stop}


def _rules_mark():
    """The mark of the scoring rules of now: two runs with one mark used the same rules."""
    return hashlib.sha256(job_scorer.rules().encode()).hexdigest()


def stopped_before(runs, mark):
    """The keys that the newest run scored, when that run stopped and used the scoring rules of now; else []."""
    logs = [job_run._log(f) for f in sorted(Path(runs).glob(f"*-{LABEL}*")) if f.is_dir()]
    logs = [log for log in logs if isinstance(log.get("started"), str)]
    newest = max(logs, key=lambda log: log["started"], default={})
    keys = newest.get("scored")
    return keys if newest.get("stop") and newest.get("rules") == mark and isinstance(keys, list) else []


def lines(report):
    """The lines of the report. They hold counts, and no value of an ad."""
    left = report["roles"] - len(report["scored"])
    out = [f"roles scored again: {len(report['scored'])} of {report['roles']}",
           f"open: {report['open']}, below the threshold: {report['below_threshold']}, dropped: {report['dropped']}, "
           f"to judge by hand: {report['needs_check'] + report['score_failed']}, saved ad not readable: {report['no_ad']}",
           f"job cards with a new fit: {report['cards_new_fit']}; job cards whose role fell (a note, no card closed): "
           f"{report['cards_fell']}"]
    if left:
        out.append(f"roles that keep their old score: {left}")
    if report["open_no_card"]:
        out.append(f"open roles with no job card: {report['open_no_card']}. The next search makes their cards: {SEARCH}")
    if report["needs_check"] + report["score_failed"]:
        out.append("The roles to judge by hand: python3 scripts/job_cards.py needs-check")
    return out + ([report["stop"]] if report["stop"] else [])


def dry(db, done=()):
    """The lines of the dry mode: the number of roles and of model calls. Nothing is changed: the state
    file is opened read-only, and the count is made on a copy in memory."""
    con = job_state.read_copy(db)
    try:
        todo = groups(con, done)
    finally:
        con.close()
    return [f"roles to score again: {sum(map(len, todo))} (jobs: {len(todo)})",
            f"model calls: about {math.ceil(len(todo) / job_pass.BATCH)}, each with up to {job_pass.BATCH} ads",
            "dry mode: no model call was made and nothing was changed"]


def run(now, scorer=None, board=None):
    """The command with no option, under the lock of the state file. Returns (the report, its folder)."""
    db, runs = Path(settings.path("database")), Path(settings.path("runs"))
    with job_run.pass_lock(runs):
        mark = _rules_mark()
        done = stopped_before(runs, mark)
        folder = job_run.run_folder(runs, now.date(), LABEL)
        (folder / "mode.txt").write_text(f"{LABEL}\n", encoding="utf-8")
        summary = {"pass": LABEL, "started": now.isoformat(timespec="seconds"), "rules": mark, "card_ids": []}
        job_run.write_log(folder, summary)
        report = {"scored": [], "stop": "the run stopped with an error"}
        try:
            report = rescore(db, scorer or job_scorer.make_scorer(folder / "tokens.jsonl"), now,
                             board or job_cards.board_cli, folder, settings.get(LIMIT), done)
        finally:  # the tokens that were used are in the log in each case
            summary.update({k: v for k, v in report.items() if k != "scored"},
                           scored=sorted({*done, *report["scored"]}) if report["stop"] else report["scored"],
                           finished=dt.datetime.now().isoformat(timespec="seconds"), tokens=job_run.tokens(folder))
            job_run.write_log(folder, summary, indent=1, ensure_ascii=False)
        return report, folder


def main(argv=None, scorer=None, board=None, now=None):
    p = argparse.ArgumentParser(description="Score the saved roles again with the scoring rules of now.")
    p.add_argument("--dry", action="store_true", help="print the number of roles and of model calls, and change nothing")
    args = p.parse_args(argv)
    try:
        db, runs = Path(settings.path("database")), Path(settings.path("runs"))
        if not db.exists():
            raise RescoreError(f"no role is saved: run one search first: {SEARCH}")
        if args.dry:
            print("\n".join(dry(db, stopped_before(runs, _rules_mark()))))
            return 0
        stale = job_scorer.rubric_warning()
        if stale:
            print(stale, file=sys.stderr)
        report, _ = run(now or dt.datetime.now(), scorer, board)
        print("\n".join(lines(report)))
        return limits.STOP if report["stop"] else 0
    except (RescoreError, job_scorer.ScoringRulesError, settings.SettingsError) as error:
        print(f"job_rescore: {error}", file=sys.stderr)
    except (OSError, sqlite3.Error) as error:  # the text of the error can hold a path: only its kind is printed
        print(f"job_rescore: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
    except Exception as error:  # the board or the scorer; the text can hold a value of an ad
        print(f"job_rescore: the run stopped ({type(error).__name__})", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
