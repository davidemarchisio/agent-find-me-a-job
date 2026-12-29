#!/usr/bin/env python3
"""The trial of setup: one small search and one application on the local test form, stopped before
submission. This tool keeps the approval, counts the tokens, and prints the last screen.

Commands:
    plan [PACK]             what the trial uses, and if the user approved it. It changes nothing.
    approve                 after the yes of the user: make the two empty files, save the day, and
                            count the tokens that setup used until now
    usage before FIVE WEEK  the two values that the user read with /usage before the trial: the
    usage after FIVE WEEK   percent of the 5-hour limit and of the weekly limit. Then after it.
    best                    the job card for the application when the user gives no ad of the own: the best one
                            with no flag. A better one with a flag is named. With a flag on each card, the
                            question for the user
    mark search             the search of the trial is finished: save the tokens of the model calls of its scripts
    mark application        the application of the trial is finished: save the tokens of the session since the last mark
    documents               the CV and the letter of the application, each as a path in the form that the system
                            of the user opens, and the one question about the letter. For the screen of the user
    letter ok               after the ok of the user to that question. The last screen needs it
    end [PACK]              the last screen: the fixed text with the tokens and the plan share, the
                            tokens of the application and one number for its checks (each run of
                            scripts/verify_application.py on its folder, also a run that failed), the limits, the next commands, the optional parts, each open point: the
                            list and the count of `/setup check`.
                            Exit 1: the application is not marked, the tracker has no row with
                            the stage "prepared, not sent", or the job card of that application
                            has the status todo and not doing.
    limits accept           after the yes of the user to the limits of the last screen. It prints the two
                            closing lines of setup: "Setup is finished." and the one next step for this user

With no pack: the first pack of the profile.

The rules:
- The trial starts new cost, so one approval starts it. It opens no real form, makes no account,
  and sends and submits nothing: the application command runs with the word `test`.
- With a search, the application uses a job that the user added by hand, or the best ad of the
  search. When no search runs, the trial has no search and needs one job added by hand.
- The row of the trial in the tracker has the stage "prepared, not sent". Such a row is no applied
  role (scripts/job_applied.py), so a later search still shows the job.
- The tokens are measured by the system, never by the agent: each session of the agent program in
  this folder since setup started (scripts/run_metrics.py) and each model call of a script
  (scripts/model_call.py). A text that is read again from the cache is not counted, and a session
  from before setup is not counted. The search gets the model calls of its scripts; the work of
  the session in the same time is not the search. The last screen names each part with no number as
  "not measured", never 0, and no estimate is taken. With no number at all, one line says so.
- The search of the last screen is the first search since setup started that called a model (the
  search of the score check): a second search of the same day finds no new ad and calls none. With
  no such search it is the search that the trial marked. The screen says "0 (no search ran)" only
  when no search ran at all.
- `end` measures the tokens of the step trial before it prints them.
- No script can read the plan share. The user reads the two values of /usage before and after.
  With no values, or when a limit started new during the trial, the screen leaves the share out.
- A part that is marked a second time keeps its count, and the tokens since then are added.
- The limits of the last screen are the values of the profile. The user accepts them, or changes
  one with scripts/settings.py and then accepts. One sentence says what stops work and what only
  warns, and a value that is 0 is not in it. The question is the last line of the screen.
- An open point names the command that its step names, and no part as a file saves it. Each next
  command is a slash command.
- No output holds a value of the user: it holds counts, days, names of fields and commands. One command
  prints more, for the screen of the user: `documents` prints the paths of the two documents.
- The user reads the letter of the trial before the last screen: no check of a script can tell if a fact
  of the letter is a fact of the user.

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
import job_cards  # noqa: E402
import limits  # noqa: E402
import model_call  # noqa: E402
import run_metrics  # noqa: E402
import settings  # noqa: E402
import setup_check  # noqa: E402
import setup_limited  # noqa: E402
import setup_state  # noqa: E402
import tracker  # noqa: E402
import verify_application  # noqa: E402
from job_applied import NOT_SENT  # noqa: E402

KEY = "setup-state.trial."
UNKNOWN = "not known"
PARTS = ("search", "application")
NEVER = "The trial opens no real form, makes no account, and sends and submits nothing."
BY_HAND = (". \"Forms by hand\" is recorded: the trial fills no form, also not the local test form. "
           "It writes the answer file of the application")
BROWSER_OPEN = (". The browser part of the accounts step is open: the trial fills no form, also not the local test "
                "form. It writes the answer file of the application. To test the form too, run /setup browser first, "
                "when you are at this computer")
ASK_USAGE = ("plan share, optional: no script can read it. The user can type /usage and give the two values: "
             "python3 scripts/setup_trial.py usage {} FIVE WEEK. With no values the screen leaves the share out, "
             "and nothing waits for them")
TEXT = (
    "Applications are the main cost, not the search. {used}",
    "{limits}",
    "If you reach the limit of your Claude plan, the session ends with no warning. Your work is saved after each part.",
    "If usage credits are on in your account, work goes on at API prices. Check this before you start many applications.",
)
WARNS = (("daily_search_tokens", "{} tokens for one search"), ("week_tokens", "{} tokens as the aim for the searches of one week"),
         ("week_max_tokens", "{} tokens as the most for the searches of one week"))
FINISHED = "Setup is finished."
NEXT = (
    "/job-search: one search. You can also ask in your words: \"search for jobs\".",
    "/apply <number of a job card>: one application, from the ad to the sent application.",
    "/update: get the new version of the system.",
    "/setup check: test everything. It changes nothing.",
)
OPTIONAL = (
    "/setup portfolio: the templates of work samples",
    "/setup cowork: the tracker skill and the copy hook for Claude Desktop",
    "/setup timer: the scheduled update of the tracker. Setup did not ask you for it: this command starts it.",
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
    """The tokens of the work in this folder since setup started: each session of the agent program and each
    model call of a script. A cache read is not counted, and a session from before setup is not counted.
    None when no log of a session is there."""
    since = setup_state.since()
    used = run_metrics.work(logs, since)
    return None if used is None else used + run_metrics.calls(since)


def by_hand():
    """True when the accounts step recorded "forms by hand": the trial then fills no form."""
    try:
        return settings.get("computer.forms") == "by hand"
    except settings.SettingsError:
        return False


def browser_open():
    """True when the browser part of the accounts step is put off: no answer is saved for the forms."""
    try:
        settings.get("computer.forms")
    except settings.SettingsError:
        return dict((step, state) for step, state, _, _ in setup_state.steps())["accounts"] == setup_state.OPEN
    return False


def plan(pack):
    uses = setup_limited.trial(pack)
    job = ("a job that the user added by hand" if uses["lead"] else
           "the best ad of the search, or a job that the user adds by hand now" if uses["search"] else
           "NEEDED: one job added by hand. Ask the user for one job first")
    none = lambda: ("no search, the automatic search is off" if not setup_limited.sources_on(pack)  # noqa: E731
                    else "no search, no source passed its test")
    return [f"the trial: {'one small search' if uses['search'] else none()}; "
            f"{setup_limited.STOPS}{BY_HAND if by_hand() else BROWSER_OPEN if browser_open() else ', on the local test form'}",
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
    _set("at_calls", run_metrics.calls(setup_state.since()))
    _record("the user approved the trial")
    return lines + ["approved",
                    "tokens: measured from the record of the sessions" if now is not None else
                    "tokens: not measured, no record of a session of the agent program is found. Give no estimate",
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
    calls, at_calls = run_metrics.calls(setup_state.since()), _get("at_calls")
    if given is not None:
        used = settings._number(given, 0, 10 ** 12)
    elif part == "search" and at_calls.isdigit() and calls >= int(at_calls):
        # A search is the model calls of its scripts. The work of the session in the same time is not the search.
        used = calls - int(at_calls)
    elif part != "search" and now is not None and at.isdigit() and now >= int(at):
        used = now - int(at)
    else:
        used = UNKNOWN
    before = _get(part)
    if before.isdigit() and used != UNKNOWN:
        used += int(before)
    elif before.isdigit():
        used = int(before)
    _set(part, used)
    _set("at", UNKNOWN if now is None else now)
    _set("at_calls", calls)
    _record(f"the {part} of the trial")
    return used


def _share(name):
    before, after = _get(f"{name}_before"), _get(f"{name}_after")
    if not before or not after:
        return UNKNOWN
    return str(int(after) - int(before)) if int(after) >= int(before) else UNKNOWN  # the limit started new during the trial


def first_search():
    """The tokens of the first search since setup started that came to its end (its pass.json) and called a model,
    or None. The search of the score check is such a search, also when the trial itself has none."""
    runs, start = Path(settings.path("runs")), (setup_state.since() or "")[:10]
    found = []
    for log in runs.glob("*/pass.json") if runs.is_dir() else []:
        try:
            data = json.loads(log.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and "sources" in data and type(data.get("tokens")) is int and data["tokens"]:
            found.append((str(data.get("finished") or ""), data["tokens"]))
    return min((run for run in found if run[0][:10] >= start), default=(None, None))[1]


def fixed_text(pack):
    numbers = {name: _get(name) or UNKNOWN for name in ("setup", *PARTS)}
    first = first_search()
    if first:
        numbers["search"] = f"{first} (your first search)"
    elif numbers["search"] == UNKNOWN and not setup_limited.search_runs(pack):
        numbers["search"] = "0 (no search ran)"
    get = lambda name: settings.get(f"profile.limits.{name}")  # noqa: E731
    limit = limits_line(get("agents_week_tokens"), limits.applications_limit(), {name: get(name) for name, _ in WARNS})
    return [line.format(used=_used(numbers), limits=limit) for line in TEXT]


def limits_line(agents, applications, warns):
    """One sentence for the limits: what stops work, and what only warns. A value that is 0 is no limit: it is left out."""
    stops = f"{setup_state.grouped(agents)} tokens in one week for the agents that read job sites in a browser in the weekly search"
    stops += f", and at {applications} applications in one week" if applications else ""
    only = [words.format(setup_state.grouped(warns[name])) for name, words in WARNS if str(warns[name]) != "0"]
    return (f"Limits now: work stops at {stops}; " + (f"these values only warn: {', '.join(only)}." if only else
                                                      "no value that only warns is set.")
            + ("" if applications else " The applications of one week have no limit, until you set one."))


def _used(numbers):
    """The sentences for the measured numbers and for the plan share. A number that is not known is in no sentence."""
    names = {"setup": "setup", "search": "one search", "application": "one application"}
    known = [(names[part], setup_state.grouped(numbers[part].partition(" ")[0]), *numbers[part].partition(" ")[1:])
             for part in names if numbers[part] != UNKNOWN]
    missing = [names[part] for part in names if numbers[part] == UNKNOWN]
    if not known:
        said = "The tokens of this trial were not measured."
    else:
        (first, count, *note), *more = known
        parts = [f"{first} used {count} tokens" + "".join(note), *(f"{name} " + "".join(rest) for name, *rest in more)]
        said = "In this trial, " + (", ".join(parts[:-1]) + ", and " if more else "") + parts[-1] + "."
        said += f" Not measured: {' and '.join(missing)}." if missing else ""
    share = [f"{_share(name)}% of your {limit} limit" for name, limit in (("five", "5-hour"), ("week", "weekly"))
             if _share(name) != UNKNOWN]
    return said + (f" That was {' and '.join(share)}." if share else "")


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


def best(cards=None):
    """The lines for the job of the application: the best open job card of the search with no flag, by the order of the
    board. A flag that says "remote: full" is no doubt about the job. cards: as in todo_cards."""
    import board
    try:
        cards = board.cli("list") if cards is None else cards
    except RuntimeError as error:
        raise TrialError(str(error)) from None
    ready = sorted((card for card in cards if card.get("status") == "todo"),
                   key=lambda card: job_cards.ORDER[card.get("when") or "later"])
    left = []
    for card in ready:
        row = job_cards.row_for_card(settings.path("database"), card["id"])
        if row is None:
            continue
        flags = [flag for flag in (row["fit_reasons"] or {}).get("flags") or [] if not flag.startswith("remote")]
        if not flags:
            return [*(f"left out, it has a flag: job card {number}: {'; '.join(found)}" for number, found in left),
                    f"the job of the application: job card {card['id']}"]
        left.append((card["id"], flags))
    if not left:
        raise TrialError("the search made no job card: ask the user for one job, and save it with scripts/setup_limited.py lead")
    number, flags = left[0]
    return [f"the best job card is {number}, and it has a flag: {'; '.join(flags)}",
            "Ask the user, with the employer, the title and the flag: \"This is the best ad of the search, and it does not fit "
            "one of your answers. Do I take it for the trial? (ok / another job of the list / an ad of your own)\""]


def check_rounds():
    """The count of the runs of the script check on the application that was checked last. None: no run is recorded."""
    folders = Path(settings.path("applications")).glob("*/" + verify_application.ROUNDS)
    newest = max(folders, key=lambda path: path.stat().st_mtime, default=None)
    return verify_application.rounds(newest.parent) if newest else None


ASK_LETTER = "Is each fact in the letter yours? (ok / change)"


def documents():
    """The CV and the letter of the application that was made last, each in the form that the system of the user
    opens, and the one question about them. The lines are for the screen of the user: a path holds the name of a folder."""
    import setup_cv  # here: only this command needs the form of a path
    letters = Path(settings.path("applications")).glob("*/cover-letter.pdf")
    newest = max(letters, key=lambda path: path.stat().st_mtime, default=None)
    if newest is None or not (newest.parent / "cv.pdf").is_file():
        raise TrialError("no application has a compiled CV and a compiled letter: finish the application of the trial first")
    return [f"the CV: {setup_cv.shown_place(str(newest.parent / 'cv.pdf'))}",
            f"the letter: {setup_cv.shown_place(str(newest))}",
            f"Say both places to the user, and ask: \"{ASK_LETTER}\" After the ok: python3 scripts/setup_trial.py letter ok"]


def end(pack, today=None, cards=None, logs=None):
    if not _get("application"):
        raise TrialError("the application of the trial is not marked: finish it, then run `mark application`")
    if not _not_sent():
        raise TrialError(f"the tracker has no row with the stage \"{NOT_SENT}\": the application of the trial is not finished")
    if not _get("letter"):
        raise TrialError("the user did not read the documents of the trial: run `documents`, ask its question, "
                         "and run `letter ok` after the ok of the user")
    todo = todo_cards(cards)
    if todo:
        raise TrialError("the job card of the prepared application has the status todo: run "
                         + ", ".join(f"`python3 scripts/board.py claim {number}`" for number in todo))
    setup_state.measure("trial", logs)
    _set("shown", _today(today))
    _record("the last screen of the trial")
    text, steps, application = fixed_text(pack), setup_state.token_lines(), _get("application")
    accepted, rounds = _get("limits"), check_rounds()
    # The same list as /setup check, with the same count. Before the accept of the limits, the trial itself is
    # open there: on this screen its open part is the question of the last line.
    db = settings.path("database")
    judge = len(job_cards.needs_check(db)) if os.path.exists(db) else 0
    points = [point for point in setup_check.open_points(setup_state.steps()) if accepted or not point.startswith("the step trial ")]
    return [*text, "",
            "The application of the trial is one application of this week. Its row in "
            f"the tracker has the stage \"{NOT_SENT}\": a later search still shows this job, and you can apply for it.",
            f"You read the CV and the letter of the trial on {_get('letter')}, and said that each fact in the letter is yours.",
            f"The application of the trial{f' used {setup_state.grouped(application)} tokens' if application != UNKNOWN else ''}: " + (
                f"the script check ran {rounds} times on its documents. This one number counts each run, also a run "
                "that failed. A normal application needs one run." if rounds else
                "the script check of an application did not run on its documents."),
            *([job_cards.to_judge(judge)] if judge else []),
            "", "Next commands:", *(f"  - {line}" for line in NEXT),
            "Optional parts:", *(f"  - {line}" for line in OPTIONAL),
            *(steps if len(steps) > 1 or "were not measured" not in text[0] else []),  # nothing measured: said one time
            f"Open points: {len(points)}", *(f"  - {point}" for point in points), "",
            *([f"The limits were accepted on {accepted}.", *finished(points)] if accepted else
              [f"{ASK_LIMITS} With \"ok\", the limits stay as the line \"Limits now\" says."])]


ASK_LIMITS = "Do you accept these limits? (ok / change)"


def finished(points=None):
    """The two closing lines of setup: the fixed sentence, and the one next step for this user."""
    points = setup_check.open_points(setup_state.steps()) if points is None else points
    return [FINISHED, f"Your next step: {points[0]}" if points else "Your next step: /job-search, your first search."]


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
        elif command == ["mark"] and len(rest) == 1 and rest[0] in PARTS:  # no number: the system measures
            used = mark(*rest)
            print(f"{rest[0]}: {used} tokens" + (ASK_USAGE.format("after").join(("\n", "")) if rest[0] == PARTS[-1] else ""))
        elif args == ["best"]:
            print("\n".join(best()))
        elif args == ["documents"]:
            print("\n".join(documents()))
        elif args == ["letter", "ok"]:
            _set("letter", _today())
            _record("the user read the documents of the trial")
            print("saved: the user read the letter, and each fact in it is a fact of the user")
        elif command == ["end"] and len(rest) <= 1:
            print("\n".join(end(pack())))
        elif args == ["limits", "accept"]:
            _set("limits", _today())
            _record("the user accepted the limits")
            print("\n".join(["saved: the limits are accepted", *finished()]))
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
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
