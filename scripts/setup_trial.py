#!/usr/bin/env python3
"""The trial of setup: one small search and one application on the local test form, stopped before
submission. This tool keeps the approval, counts the tokens, and prints the last screen.

Commands:
    plan [PACK]             what the trial uses, and if the user approved it. It changes nothing.
    approve                 after the yes of the user: make the two empty files, save the day, and
                            count the tokens that setup used until now
    usage before FIVE WEEK  the two values that the user read with /usage before the trial: the
    usage after FIVE WEEK   percent of the 5-hour limit and of the weekly limit. Then after it.
    mark search [TOKENS]    the search of the trial is finished: save its tokens
    mark application [TOKENS]   the application of the trial is finished: save its tokens
    end [PACK]              the last screen: the fixed text with the tokens and the plan share, the
                            limits, the next commands, the optional parts, each open point: the
                            list and the count of `/setup check`.
                            Exit 1: the application is not marked, the tracker has no row with
                            the stage "prepared, not sent", or the job card of that application
                            has the status todo and not doing.
    limits accept           after the yes of the user to the limits of the last screen

With no pack: the first pack of the profile.

The rules:
- The trial starts new cost, so one approval starts it. It opens no real form, makes no account,
  and sends and submits nothing: the application command runs with the word `test`.
- With a search, the application uses a job that the user added by hand, or the best ad of the
  search. When no search runs, the trial has no search and needs one job added by hand.
- The row of the trial in the tracker has the stage "prepared, not sent". Such a row is no applied
  role (scripts/job_applied.py), so a later search still shows the job.
- The tokens are read from the logs: each session of the agent program in this folder
  (scripts/run_metrics.py) and each model call of a script (scripts/model_call.py). The last
  answer of the agent can be missing from the count. With no log of a session, the agent gives
  the count of its session as TOKENS; with no number the screen says "not known", never 0.
- When the trial marked no search, the last screen gives the tokens of the model calls of the
  newest search that ran (the search of the score check). It says "0 (no search ran)" only when
  no search ran at all.
- No script can read the plan share. The user reads the two values of /usage before and after.
  With no values, or when a limit started new during the trial, the screen says "not known".
- A part that is marked a second time keeps its count, and the tokens since then are added.
- The limits of the last screen are the values of the profile. The user accepts them, or changes
  one with scripts/settings.py and then accepts.
- No output holds a value of the user: it holds counts, days, names of fields and commands.

Test: python3 scripts/test_setup_trial.py
"""
import contextlib
import datetime
import io
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import limits  # noqa: E402
import model_call  # noqa: E402
import run_metrics  # noqa: E402
import settings  # noqa: E402
import setup_check  # noqa: E402
import setup_limited  # noqa: E402
import setup_state  # noqa: E402
import tracker  # noqa: E402
from job_applied import NOT_SENT  # noqa: E402

KEY = "setup-state.trial."
UNKNOWN = "not known"
PARTS = ("search", "application")
NEVER = "The trial opens no real form, makes no account, and sends and submits nothing."
BY_HAND = (". \"Forms by hand\" is recorded: the trial fills no form, also not the local test form. "
           "It writes the answer file of the application")
NOT_KNOWN = ("Not known: a number of the trial, the tokens of a part or the plan share (no values of /usage, or a limit "
             "that started new during the trial). This is no open point: no command gives the number later.")
ASK_USAGE = ("plan share: no script can read it. Ask the user to type /usage and to give the two values: "
             "python3 scripts/setup_trial.py usage {} FIVE WEEK")
TEXT = (
    "Applications are the main cost, not the search. In this trial, setup used {setup} tokens, one search {search}, "
    "and one application {application}. That was {five}% of your 5-hour limit and {week}% of your weekly limit.",
    "Limits now: {agents} tokens for the weekly agents search. This limit stops work. The limit of applications of one "
    "week: {applications}. The token values for the search only warn.",
    "If you reach the limit of your Claude plan, the session ends with no warning. Your work is saved after each part.",
    "If usage credits are on in your account, work goes on at API prices. Check this before you start many applications.",
)
NEXT = (
    "python3 scripts/job_run.py daily: one search",
    "/apply <number of a job card>: one application, from the ad to the sent application.",
    "/update: get the new version of the system.",
    "/setup check: test everything. It changes nothing.",
)
OPTIONAL = (
    "/setup portfolio: the templates of work samples",
    "/setup cowork: the tracker skill and the copy hook for Claude Desktop",
    "/setup timer: the scheduled update of the tracker, when you answered \"later\" in the accounts step.",
)


class TrialError(Exception):
    """A problem that the caller can fix. The text holds no value of the user."""


def _get(name):
    try:
        return settings.get(KEY + name)
    except settings.SettingsError as error:
        if not str(error).startswith("missing:"):
            raise
        return ""


def _set(name, value):
    settings.set(KEY + name, str(value))


def _record(part):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        setup_state.main(["record", part])  # a personal folder with no repo keeps the setting: /setup check names the repo


def _today(today=None):
    return (today or datetime.date.today()).isoformat()


def total(logs=None):
    """The tokens of this folder until now: each session of the agent program and each model call of a script.
    None when no log of a session is there."""
    logs = Path(logs or run_metrics.session_logs())
    found = [run_metrics.session(logs, log.stem) for log in sorted(logs.glob("*.jsonl"))] if logs.is_dir() else []
    if not found:
        return None
    calls = run_metrics.jsonl(Path(settings.path("logs")) / model_call.RECORD)
    return sum(n["tokens"] for n in found if n) + sum(row[k] for row in calls for k in model_call.KEYS if type(row.get(k)) is int)


def by_hand():
    """True when the accounts step recorded "forms by hand": the trial then fills no form."""
    try:
        return settings.get("computer.forms") == "by hand"
    except settings.SettingsError:
        return False


def plan(pack):
    uses = setup_limited.trial(pack)
    job = ("a job that the user added by hand" if uses["lead"] else
           "the best ad of the search, or a job that the user adds by hand now" if uses["search"] else
           "NEEDED: one job added by hand. Ask the user for one job first")
    none = lambda: ("no search, the automatic search is off" if not setup_limited.sources_on(pack)  # noqa: E731
                    else "no search, no source passed its test")
    return [f"the trial: {'one small search' if uses['search'] else none()}; "
            f"{setup_limited.STOPS}{BY_HAND if by_hand() else ', on the local test form'}",
            f"the job of the application: {job}",
            NEVER,
            f"approved: {_get('approved') or 'no. The trial starts new cost: it needs one approval'}"]


def approve(today=None, logs=None):
    made = setup_limited.files()
    lines = [f"made: {', '.join(made) or 'nothing, each file is there'}"]
    if _get("approved"):
        return lines + [f"kept: the trial was approved on {_get('approved')}, and its counts are kept"]
    now = total(logs)
    _set("approved", _today(today))
    for name in ("setup", "at"):
        _set(name, UNKNOWN if now is None else now)
    _record("the user approved the trial")
    return lines + ["approved",
                    "tokens: read from the logs" if now is not None else
                    "tokens: no log of a session is found. Give the count of the session to each `mark` command",
                    ASK_USAGE.format("before")]


def usage(when, five, week):
    for name, value in (("five", five), ("week", week)):
        _set(f"{name}_{when}", settings._number(value, 0, 100))
    _record(f"the plan share {when} the trial")


def mark(part, given=None, logs=None):
    """Save the tokens of one part of the trial: the count of the logs since the last mark, or the given number.
    A part that is marked a second time, after a stop, keeps its first count: the new tokens are added."""
    if not _get("approved"):
        raise TrialError("the user did not approve the trial: run `plan`, and `approve` after the yes")
    now, at = total(logs), _get("at")
    if now is not None and at.isdigit() and now >= int(at):
        used = now - int(at)
    else:
        used = UNKNOWN if given is None else settings._number(given, 0, 10 ** 12)
    before = _get(part)
    if before.isdigit() and used != UNKNOWN:
        used += int(before)
    elif before.isdigit():
        used = int(before)
    _set(part, used)
    _set("at", UNKNOWN if now is None else now)
    _record(f"the {part} of the trial")
    return used


def _share(name):
    before, after = _get(f"{name}_before"), _get(f"{name}_after")
    if not before or not after:
        return UNKNOWN
    return str(int(after) - int(before)) if int(after) >= int(before) else UNKNOWN  # the limit started new during the trial


def last_search():
    """The tokens of the model calls of the newest search that came to its end (its pass.json), or None when
    no search ran. The search of the score check is such a search, also when the trial itself has none."""
    runs = Path(settings.path("runs"))
    found = []
    for log in runs.glob("*/pass.json") if runs.is_dir() else []:
        try:
            data = json.loads(log.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and "sources" in data and type(data.get("tokens")) is int:
            found.append((str(data.get("finished") or ""), data["tokens"]))
    return max(found)[1] if found else None


def fixed_text(pack):
    numbers = {name: _get(name) or UNKNOWN for name in ("setup", *PARTS)}
    if numbers["search"] == UNKNOWN:  # the trial marked no search: the search of the score check is the one search
        used = last_search()
        if used is not None:
            numbers["search"] = f"{used} (the model calls of the newest search)"
        elif not setup_limited.search_runs(pack):
            numbers["search"] = "0 (no search ran)"
    return [line.format(**numbers, five=_share("five"), week=_share("week"),
                        applications=_applications(),
                        agents=settings.get("profile.limits.agents_week_tokens")) for line in TEXT]


def _applications():
    """The limit of applications of one week, as words of the last screen."""
    most = limits.applications_limit()
    return "none, until you set one" if most is None else str(most)


def _not_sent():
    return sum(row["stage"] == NOT_SENT for row in tracker.rows())


def todo_cards(cards=None):
    """The numbers of the job cards with the status todo whose job has a row "prepared, not sent" in the
    tracker. Such a card must be in doing: its application is prepared. cards: the cards of the board; the
    default is the board of the personal folder. A board that cannot be read gives no number: the check
    of setup names a tool that does not run."""
    import board  # here: only the last screen reads the board
    import job_same
    wanted = set()
    for row in tracker.rows():
        if row["stage"] == NOT_SENT:
            wanted |= job_same.variants(row["company"], row["role"])
    try:
        cards = board.cli("list") if cards is None else cards
        return [str(card["id"]) for card in cards if card.get("status") == "todo" and job_same.card_keys(card, ()) & wanted]
    except (RuntimeError, ValueError, TypeError, KeyError):
        return []


def end(pack, today=None, cards=None):
    if not _get("application"):
        raise TrialError("the application of the trial is not marked: finish it, then run `mark application`")
    if not _not_sent():
        raise TrialError(f"the tracker has no row with the stage \"{NOT_SENT}\": the application of the trial is not finished")
    todo = todo_cards(cards)
    if todo:
        raise TrialError("the job card of the prepared application has the status todo: run "
                         + ", ".join(f"`python3 scripts/board.py claim {number}`" for number in todo))
    _set("shown", _today(today))
    _record("the last screen of the trial")
    text = fixed_text(pack)
    points = setup_check.open_points(setup_state.steps())  # the same list as /setup check: the two counts are equal
    accepted = _get("limits")
    get = lambda name: settings.get(f"profile.limits.{name}")  # noqa: E731
    return [*text, "",
            "The application of the trial is one application of this week. Its row in "
            f"the tracker has the stage \"{NOT_SENT}\": a later search still shows this job, and you can apply for it.",
            f"The values that only warn (0: no warning): {get('daily_search_tokens')} tokens for one search, and for all "
            f"searches of one week {get('week_tokens')} tokens as the aim and {get('week_max_tokens')} tokens as the most.",
            f"The limits were accepted on {accepted}." if accepted else "Do you accept these limits? (ok / change)",
            "", "Next commands:", *(f"  - {line}" for line in NEXT),
            "Optional parts:", *(f"  - {line}" for line in OPTIONAL),
            f"Open points: {len(points)}", *(f"  - {point}" for point in points),
            *([NOT_KNOWN] if UNKNOWN in text[0] else [])]


def main(args):
    command, rest = args[:1], args[1:]
    pack = lambda: rest[0] if rest else settings.get("profile.regions")[0]  # noqa: E731
    try:
        if command == ["plan"] and len(rest) <= 1:
            print("\n".join(plan(pack())))
        elif command == ["approve"] and not rest:
            print("\n".join(approve()))
        elif command == ["usage"] and len(rest) == 3 and rest[0] in ("before", "after"):
            usage(*rest)
            print(f"saved: the plan share {rest[0]} the trial")
        elif command == ["mark"] and rest[:1] and rest[0] in PARTS and len(rest) <= 2:
            used = mark(*rest)
            print(f"{rest[0]}: {used} tokens" + (ASK_USAGE.format("after").join(("\n", "")) if rest[0] == PARTS[-1] else ""))
        elif command == ["end"] and len(rest) <= 1:
            print("\n".join(end(pack())))
        elif args == ["limits", "accept"]:
            _set("limits", _today())
            _record("the user accepted the limits")
            print("saved: the limits are accepted")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (TrialError, settings.SettingsError, setup_limited.sources.SourcesError, tracker.TrackerError) as error:
        print(f"setup_trial: {error}", file=sys.stderr)
        return 1
    except ValueError:  # a number of the caller: only its kind is printed
        print("setup_trial: a number is not in its range: a percent is 0 to 100, and tokens are a whole number", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
