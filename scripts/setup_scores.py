#!/usr/bin/env python3
"""The score check of setup: the user sees real scored ads as a ranked list and names the ads
in the wrong place. It is the last part of the sources step.

Commands:
    list [PACK]        the ranked list of the check, the best ad first, each with a number. Below
                       an ad with a score: its five parts and the reasons that its row holds. The
                       first call of a check takes the 10 best scored ads of the state of the search.
    round none         the user agrees with the order: the check is saved as agreed
    round N,N,...      the numbers of the ads in the wrong place. After round 1: change the scoring
                       rules, then run `again`. After round 2: the check is saved with its open point.
    again              score the ads of the check again with the scoring rules of now (one model
                       call for each 10 ads), then print the list
    status             the state of the check, its open point and its file, as a path below the
                       personal folder. It prints no value of an ad.

With no pack: the first pack of the profile.

The rules:
- The ads are real: they come from the state of the search (the search of scripts/job_run.py
  scored them). This file reads no job source. With no scored ad, `list` says which command runs
  one search.
- When no search runs for the pack (scripts/setup_limited.py), the check needs 3 jobs added by
  hand. With fewer it is open, and `list` shows no ad.
- One check has 2 rounds at most. A round is one list and one answer of the user. After the
  second answer that names an ad, the check is saved with the count of these ads as its open
  point. An open point never stops setup.
- Round 2 shows the same ads as round 1, with new scores. An ad that the new rules drop stays
  in the list, with its reason in place of a score.
- Below an ad stand its reasons. A reason that fits is shown only with its origin: the words of the
  scoring rules that the model named for it, when the scoring rules hold these words
  (scripts/job_scorer.py). A reason with no such origin is not shown: the list gives their count.
- When the model gives no score for an ad of the check, `again` says so and the check waits:
  the next `again` scores the ads that still wait.
- `again` writes the new scores to the state of the search, also for each other row of the same
  job. The fit number in the title of a job card that is on the board changes with the next search.
- The check is one file beside the scoring rules. A new check begins when the last one is saved.

Test: python3 scripts/test_setup_scores.py
"""
import datetime as dt
import json
import os
import sqlite3
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402
import setup_limited  # noqa: E402
import sources  # noqa: E402

ROUNDS = 2
MOST = setup_limited.MOST
SCORED = ("open", "below_threshold")  # the states of a row with a score
SEARCH = "python3 scripts/job_run.py daily"
AGREED, OPEN_POINT, WAITS, CHANGE = "agreed", "saved with an open point", "the answer of the user", "change the scoring rules"
SCORE_COLUMNS = ("fit", "p_must", "p_work", "p_level", "p_domain", "p_practical", "fit_reasons", "drop_reason")


class ScoreError(Exception):
    """A problem that the caller can fix. The text holds no value of an ad."""


def _file():
    rules = Path(settings.path("scoring-rules"))
    return rules.with_name(rules.stem + ".check.json")


def _read():
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) and isinstance(data.get("keys"), list) else {}


def _write(data):
    target = _file()
    target.parent.mkdir(parents=True, exist_ok=True)
    new = target.with_name(target.name + ".new")
    new.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(new, target)


def _connect():
    import job_state
    path = settings.path("database")
    if not os.path.exists(path):
        raise ScoreError(f"no ad is scored yet: run one search first: {SEARCH}")
    return job_state.connect(path)


def _rows(con, keys):
    """The rows of the keys, the best score first. A row with no score comes last."""
    marks = ",".join("?" * len(keys))
    rows = con.execute(f"select * from jobs where key in ({marks})", keys).fetchall()
    scored = lambda row: row["status"] in SCORED and row["fit"] is not None  # noqa: E731
    return sorted(rows, key=lambda row: (not scored(row), -(row["fit"] or 0), keys.index(row["key"])))


def _line(number, row):
    if row["status"] in SCORED and row["fit"] is not None:
        score = f"{row['fit']}%"
    else:
        score = f"no score, {row['status']}: {row['drop_reason'] or 'no reason saved'}"
    return [f"{number}. {score} | {row['title'] or ''} | {row['company'] or ''} | {row['location'] or ''}",
            *(f"   {line}" for line in _why(row))]


def _why(row):
    """The five parts of a score, as one line. The reasons of the model are the lines of _reasons."""
    if row["status"] not in SCORED or row["fit"] is None:
        return []
    parts = [f"{name} {row['p_' + name]}" for name in ("must", "work", "level", "domain", "practical") if row["p_" + name] is not None]
    return ["parts: " + ", ".join(parts)] if parts else []


def _reasons(row, rules):
    """The lines of the reasons of one scored ad. A reason that fits needs an origin in the scoring rules."""
    import job_scorer
    try:
        saved = json.loads(row["fit_reasons"] or "{}")
    except ValueError:
        saved = {}
    if not isinstance(saved, dict) or not (row["status"] in SCORED and row["fit"] is not None):
        return []
    texts = lambda name: [" ".join(t.split()) for t in (saved.get(name) if isinstance(saved.get(name), list) else [])  # noqa: E731
                          if isinstance(t, str)]  # one line for each reason: a text of the model makes no line of the list
    fits, hidden = job_scorer.tested(texts("strengths"), rules)
    lines = [f'   fits: {text} (the scoring rules say: "{words}")' for text, words in fits]
    lines += [f"   gap: {text}" for text in texts("gaps")] + [f"   flag: {text}" for text in texts("flags")]
    if hidden:
        lines.append(f"   not shown: {hidden} reason(s) of the model with no origin in the scoring rules")
    return lines


def _show(con, data):
    """Save the order that the user sees, and give the lines of the list."""
    import job_scorer
    rows = _rows(con, data["keys"])
    data.update(shown=[row["key"] for row in rows], state=WAITS)
    _write(data)
    try:
        rules = job_scorer.rules()
    except job_scorer.ScoringRulesError:
        rules = ""  # with no rules no reason has an origin
    return [f"Round {data['rounds'] + 1} of {ROUNDS}. The ads, the best first:",
            *(line for number, row in enumerate(rows, 1) for line in (*_line(number, row), *_reasons(row, rules))),
            "Ask the user: which ads are in the wrong place? Then run: round N,N,... or round none"]


def listed(pack=None, today=None):
    """The lines of the list. A new check takes the best scored ads of the state of the search."""
    pack = pack or settings.get("profile.regions")[0]
    sources.load(pack)  # a pack with no sources file has no check
    point = setup_limited.score_point(pack)
    if point:
        return [point]
    data = _read()
    if data.get("state") == CHANGE:  # round 2 shows new scores: the old list is not shown a second time
        raise ScoreError("round 1 named an ad in the wrong place: change the scoring rules, then run the command again")
    con = _connect()
    try:
        if not data or data.get("state") in (AGREED, OPEN_POINT):
            marks = ",".join("?" * len(SCORED))
            keys = [row["key"] for row in con.execute(
                f"select key from jobs where status in ({marks}) and fit is not null order by fit desc, rowid limit ?",
                (*SCORED, MOST))]
            if not keys:
                raise ScoreError(f"no ad is scored yet: run one search first: {SEARCH}")
            data = {"format": settings.FORMAT, "started": (today or dt.date.today()).isoformat(), "keys": keys,
                    "rounds": 0, "wrong": 0}
        return _show(con, data)
    finally:
        con.close()


def answer(text):
    """Save the answer of the user for the list that was shown. It gives the line for the agent."""
    data = _read()
    if data.get("state") != WAITS:
        raise ScoreError("no list waits for an answer: run the command list first")
    if text == "none":
        data.update(state=AGREED, wrong=0)
        _write(data)
        return "saved: the user agrees with the order of the ads."
    numbers = sorted({int(part) for part in text.split(",")})
    if not numbers or numbers[0] < 1 or numbers[-1] > len(data["shown"]):
        raise ScoreError("a number names no ad of the list")
    data.update(rounds=data["rounds"] + 1, wrong=len(numbers), wrong_keys=[data["shown"][n - 1] for n in numbers])
    if data["rounds"] >= ROUNDS:
        data["state"] = OPEN_POINT
        _write(data)
        return f"saved with an open point: ads in the wrong place after {ROUNDS} rounds: {len(numbers)}. Setup goes on."
    data["state"] = CHANGE
    _write(data)
    return ("saved. Ask the user why each of these ads is in the wrong place. Write the scoring rules new with the "
            "answer (python3 scripts/setup_targets.py rules --over). Then run: python3 scripts/setup_scores.py again")


def again(scorer=None):
    """Score the ads of the check again with the scoring rules of now. It gives the lines of the list."""
    import job_pass
    import job_run
    import job_same
    import job_scorer
    data = _read()
    if data.get("state") != CHANGE:
        raise ScoreError("the ads are scored again only after round 1 named an ad in the wrong place")
    log = Path(settings.path("logs")) / "score-check-tokens.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    scorer = scorer or job_scorer.make_scorer(log)  # before a change: with no scoring rules nothing is reset
    with job_run.pass_lock(settings.path("runs")):
        con = _connect()
        try:
            job = job_same.jobs(con)
            wanted = {job[key] for key in data["keys"] if key in job}
            keys = [key for key in job if job[key] in wanted]
            usable = ",".join("?" * len(job_same.USABLE))
            with con:
                for key in keys:  # each row of the same job: a row that keeps its old score would give it back
                    con.execute(f"update jobs set status='new', {', '.join(c + '=null' for c in SCORE_COLUMNS)}"
                                f" where key=? and jd_path is not null and status in ({usable})", (key, *job_same.USABLE))
            job_pass._score(con, scorer)
            job_pass.wait_again(con, keys)  # a model call that failed two times: the ad waits for the next try
            marks = ",".join("?" * len(data["keys"]))
            if con.execute(f"select 1 from jobs where status='new' and key in ({marks})", data["keys"]).fetchone():
                raise ScoreError("the model gave no score for an ad of the check: run the command again")
            return _show(con, data)
        finally:
            con.close()


def point():
    """The open point of the check, or None. It holds counts only."""
    data = _read()
    if data.get("state") == OPEN_POINT:
        return (f"the score check has an open point (ads in the wrong place after {ROUNDS} rounds: {data.get('wrong', 0)}): "
                "run /setup sources")
    if data and data.get("state") != AGREED:
        return "the score check is not finished: run /setup sources"
    return None


def main(args):
    command, rest = args[:1], args[1:]
    try:
        if command == ["list"] and len(rest) <= 1:
            print("\n".join(listed(*rest)))
        elif command == ["round"] and len(rest) == 1:
            print(answer(rest[0]))
        elif command == ["again"] and not rest:
            print("\n".join(again()))
        elif command == ["status"] and not rest:
            data = _read()
            print(f"score check: {data.get('state', 'not run')}")
            print(f"rounds: {data.get('rounds', 0)} of {ROUNDS}")
            print(f"open point: {point() or 'none'}")
            print(f"file: {os.path.relpath(_file(), settings.path('my'))}")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (ScoreError, sources.SourcesError, settings.SettingsError) as error:
        print(f"setup_scores: {error}", file=sys.stderr)
        return 1
    except ValueError:
        print("setup_scores: an argument has the wrong form", file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error) as error:  # the text of the error can hold a path: only its kind is printed
        print(f"setup_scores: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    except Exception as error:  # the scorer: no scoring rules, or a model call that failed
        print(f"setup_scores: the ads were not scored ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
