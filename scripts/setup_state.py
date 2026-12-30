#!/usr/bin/env python3
"""The state of setup: what each step kept, what is open, and what repeats.

Commands:
  setup_state.py status                 each step with its state and its parts, the chat language, then the next step
  setup_state.py later STEP             record the step as open; setup goes on
  setup_state.py changed STEP           name the steps that repeat when an answer of STEP changes
  setup_state.py changed STEP --save    mark them "repeat needed"
  setup_state.py done STEP              remove the mark of the step, when its work is finished
  setup_state.py edited PATH...         exit 1 and the difference, when the user edited a file since the last record
  setup_state.py record TEXT [PATH...]  record a part: the settings and the named files, in the repo of the personal folder
  setup_state.py fault STEP WHAT [WORDS]  note a fault of the system that the user named or that setup found: the step,
                                        what is wrong, and the words of the user. It adds the note to the file of the
                                        faults in the personal folder and records it. STEP is a step, or "other".
  setup_state.py faults                 the place of that file and the number of its notes
  setup_state.py tested PART            exit 0: the part (job-mail, labels, tracker-timer) had its one run on a real
                                        mailbox, and setup offers it. Exit 1: no such run, and setup does not offer it
  setup_state.py tokens                 the measured tokens of each step
  setup_state.py text PART [NUMBER]     one part of the setup text (.claude/setup-text.md), so that a session loads
                                        the text step by step: "rules" (all that holds for each step), "words" (the half sentence
                                        that explains each word of the system), or the name of
                                        a step or of a part that runs alone. A long step has more parts: the output
                                        names each with its number. "sizes": the number of characters of each part

The state of a step comes from the files of the personal folder. The state file holds what the other
files cannot show: a step set to "later", a step that must repeat, and the days and counts that the
tools of the steps save there. A PATH is below the personal folder: my/facts.md, facts.md, or its full path.
No output of status, later, changed, done, record, fault or faults holds a value: it holds names of fields and files.
A setup session repairs no fault of the system: it changes no file outside the personal folder. It notes the fault
with the command fault, says "I wrote it down; setup goes on", and goes on. The user reads the file and sends it.
The line of the chat language says only if one is saved: a new session has no other way to know it. With none saved,
a second line names the language of this computer (scripts/system.py), for the first screen: the first message of the
user is often only the command.
"""
import datetime
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402
import system  # noqa: E402

STEPS = ("start", "computer", "cv", "region", "targets", "sources", "accounts", "forms", "trial")
# A changed answer of a step: these steps use it, so they repeat.
REPEATS = {
    "start": ("computer", "cv", "region"), "cv": ("targets", "forms"), "region": ("sources",),
    "targets": ("sources",), "sources": ("trial",), "accounts": ("trial",),
}
CHECK_ENDED = "setup-state.score_check_ended"
RUNS = "runs"  # the value of CHECK_ENDED from the start of a run of the sources step to its end
# The parts of each step that a file shows. A name with a dot is a field of the settings, {pack} is the
# first pack of the user. Another name is a path name of settings.py: the file or the folder is there.
PARTS = {
    # The chat language is a part of the step: without it a session after a restart does not know the language of the user.
    "start": ("repo", "computer.system", "profile.person.country", "profile.places",
              "profile.document_language", "profile.document_script", "profile.chat_language"),
    # The look and the backup answer are not the end of the step: the hooks, the test PDF and the search browser
    # each save their day when they pass (scripts/setup_computer.py).
    "computer": ("computer.system", "computer.tools", "computer.backup_folder", "setup-state.hooks_on",
                 "setup-state.pdf_tested", "setup-state.browser_tested"),
    # The accept of the CV is not the end of the step: the documents part and the check come after it.
    "cv": ("profile.person.name", "profile.person.email", "identity", "sections", "facts", "cv",
           "setup-state.cv_accepted", "setup-state.cv_checked"),
    "region": ("setup-state.agents_approved", "profile.regions", "region.{pack}.pack_date", "region.{pack}.rules",
               "setup-state.region_accepted"),
    "targets": ("profile.targets.titles", "titles", "scoring-rules"),
    # A run of the user ended, also one with no source. The score check and the job cards come after it: `done sources`
    # saves their day, also when the check stays open, and a new run replaces it with RUNS (scripts/setup_sources.py start).
    "sources": ("sources.{pack}.state", "sources.{pack}.run.ended", CHECK_ENDED),
    # The answer to the question for the job mail (on or off), then: the agent fills the forms in the form
    # browser, or "forms by hand". The step is not done while the question was not asked.
    "accounts": ("profile.alerts.reader", "computer.forms"),
    "forms": ("profile.form_answers",),  # one of FORM_ANSWERS: the CV step saves other form answers
    # The state of the trial comes from the trial only: the sources step makes the files of the search too. The
    # step is done after the user accepted the limits of the last screen (scripts/setup_trial.py).
    "trial": ("setup-state.trial.approved", "setup-state.trial.application", "setup-state.trial.shown",
              "setup-state.trial.limits"),
}
FORM_ANSWERS = ("salary_expectation", "earliest_start", "relocation", "background_check", "travel", "gender",
                "disability", "right_to_work")  # the screen of the forms step; the last name is of a profile of an older
#                version: the CV step asks for the right to work now, and saves it as work_permit
OPEN = "open"  # the word on the screen for a step set to "later"
CHAT = {True: "saved. Read it with `python3 scripts/settings.py get profile.chat_language`, and write to the user in it",
        False: "not saved. Write in the language that the user writes in, and save its name as profile.chat_language"}
FIRST = "  before the user wrote a sentence: write in the language of this computer, and do not save it: {}"
LATER, REPEAT = settings.STEP_STATES
# The way in which a form is filled (computer.forms), for the status of the accounts step.
WAYS = dict(zip(settings.FORMS, (
    "the agent fills them with the browser extension, in the job browser",
    "you fill them, with the answer file of the application",
    "the agent fills them with the browser extension, in the browser that you use",
    "the agent fills them through the port of the job browser, with no browser extension (scripts/form_port.py)")))
TELL = "Say this line to the user: these steps use an answer that changed. To repeat one: /setup and its name"
TEXT = os.path.join(settings.ROOT, ".claude", "setup-text.md")  # the whole setup text: a session loads it in parts
SAID = "I wrote it down; setup goes on"  # the one sentence that the session says after a note
FAULTS_HEAD = ("# Faults of the system, written down in setup\n\nSetup repairs no fault of the system. It notes each one here "
               "and goes on. Read this file, remove what you do not\nwant to share, and send it with the output of "
               "`/setup check` to the maker of the system.\n")
SETTINGS = ("profile.json", "computer.json", "setup-state.json", "region")  # each record holds these


def _repo():
    return os.path.join(settings.path("my"), ".git")


def _kept(part):
    if part == "repo":
        return os.path.exists(_repo())
    if "." not in part:
        place = settings.path(part)
        return bool(os.listdir(place)) if os.path.isdir(place) else os.path.exists(place)
    try:
        if part == "profile.form_answers":
            answers = settings.get(part)
            return isinstance(answers, dict) and any(  # the targets step saves the travel
                answers.get(name) not in settings.EMPTY for name in FORM_ANSWERS if name != "travel")
        if "{pack}" in part:
            part = part.format(pack=settings.get("profile.regions")[0])
        return settings.get(part) not in (*settings.EMPTY, RUNS)
    except (settings.SettingsError, IndexError):
        # A setup of an older version saved no day for the score check. The trial comes after it.
        return part == CHECK_ENDED and _kept("setup-state.trial.limits")


def _marks():
    try:
        return settings.get("setup-state.steps")
    except settings.SettingsError:
        return {}


def steps():
    """Each step as (name, state, the parts that are kept, the parts that are missing)."""
    marks, found = _marks(), []
    for step in STEPS:
        kept = [part for part in PARTS[step] if _kept(part)]
        missing = [part for part in PARTS[step] if part not in kept]
        state = {LATER: OPEN, REPEAT: REPEAT}.get(marks.get(step))
        state = state or ("done" if not missing else "started" if kept else "not started")
        found.append((step, state, kept, missing))
    return found


def following(found):
    """The step that `/setup` alone continues with: the first one that is not done and not open. None: all are."""
    return next((step for step, state, _, _ in found if state not in ("done", OPEN)), None)


def repeats(step):
    """The steps that repeat after a changed answer of the step: those that use it and have kept a part."""
    states = {name: (state, kept) for name, state, kept, _ in steps()}
    return [name for name in REPEATS.get(step, ()) if states[name][1] and states[name][0] != OPEN]


TESTED = os.path.join(settings.ROOT, "scripts", "tested-parts.json")


def tested(part):
    """The day of the one run of a part on a real mailbox, or None: setup offers no part with no such run. KeyError: no such part."""
    import json
    with open(TESTED, encoding="utf-8") as f:
        return json.load(f)["parts"][part]["tested"]


def since():
    """The time when setup started: the message of the user that started it, or with no such value the first record of
    the personal folder. None when there is none."""
    try:
        return settings.get("setup-state.started")
    except settings.SettingsError:
        pass
    first = _git("log", "--reverse", "--format=%cI").stdout.split() if os.path.exists(_repo()) else []
    return first[0] if first else None


NOT_MEASURED = "not measured: no record of a session of the agent program is found"


def grouped(number):
    """A number of the screen with its separators: 2,252,759. Another value stays as it is."""
    return f"{int(number):,}" if str(number).isdigit() else str(number)


def of_limit(total, limit):
    """The tokens of a step against the limit of the agents. No work costs 0 tokens: 0 is a step with no measure."""
    limit = grouped(limit)
    return f"{grouped(total)} of {limit}" if total else f"{NOT_MEASURED}. The limit of {limit} cannot stop this step"


def measure(step, logs=None):
    """Add the tokens that the system measured since the last measure to this step. The tokens, or None with no record.
    None also when the record of an earlier session is gone: the sum is then lower than at the last measure.
    The count comes from the record of the sessions and from the token record of the scripts, never from the agent."""
    import run_metrics
    start = since()
    now = run_metrics.work(logs, start)
    if now is None:
        return None
    now += run_metrics.calls(start)
    try:
        at, before = int(settings.get("setup-state.tokens_at")), settings.get("setup-state.tokens")
    except settings.SettingsError:
        at, before = 0, {}
    settings.set("setup-state.tokens_at", str(now))
    if now < at:
        return None
    settings.set(f"setup-state.tokens.{step}", str(int(before.get(step, 0)) + now - at))
    return now - at


def token_sum():
    """The one sum of the measured tokens of all steps, or None when no step was measured."""
    try:
        return sum(map(int, settings.get("setup-state.tokens").values())) or None
    except settings.SettingsError:
        return None


def token_lines():
    """The lines of the last screen: the tokens of each measured step, and one line for all steps with no measure."""
    try:
        kept = settings.get("setup-state.tokens")
    except settings.SettingsError:
        kept = {}
    if not kept:
        return [f"Tokens of each step: {NOT_MEASURED}."]
    left = ", ".join(step for step in STEPS if step not in kept)
    return ["Tokens of each step, measured by the system (input, output and cache writes; a text that is read "
            "again from the cache is not counted):",
            *(f"  - {step}: {grouped(kept[step])}" for step in STEPS if step in kept),
            f"  - the sum: {grouped(token_sum())}",
            *([f"  - not measured, the step ended before the system measured: {left}"] if left else [])]


def _git(*args):
    return subprocess.run(["git", "-C", settings.path("my"), *args], capture_output=True, text=True)


def _paths(paths):
    """The paths as names inside the personal folder. Each one is given as "my/...", as a full path or as such a
    name. ValueError for a path that leaves the folder."""
    my = settings.path("my")
    found = [os.path.relpath(os.path.join(my, settings.given(path)), my) for path in paths]
    if any(path.split(os.sep)[0] == ".." for path in found):
        raise ValueError
    return found


def text(name, number=None):
    """One part of the setup text. "rules": the text before the steps. A step: its text up to its first
    sub-heading, and one line for each later part of it. A step and a number: that later part."""
    with open(TEXT, encoding="utf-8") as f:
        whole = f.read()
    if name == "rules" and number is None:
        return whole[whole.index("\n# /setup\n") + 1:whole.index("\n## The steps\n")]
    sections = {head.split("\n", 1)[0]: "## /setup " + head for head in whole.split("\n## /setup ")[1:]}
    if name == "sizes" and number is None:
        return "\n".join([f"rules: {len(text('rules'))}"] + [
            f"{step}: " + ", ".join(str(len(part)) for part in re.split(r"(?m)^(?=### )", section))
            for step, section in sections.items()])
    parts = re.split(r"(?m)^(?=### )", sections[name])  # KeyError: no such part
    if number is not None:
        if not 1 <= int(number) < len(parts):
            raise KeyError(number)
        return parts[int(number)]
    more = [f"- `python3 scripts/setup_state.py text {name} {n}`: {part.splitlines()[0][4:]}" for n, part in enumerate(parts[1:], 1)]
    return parts[0] + ("\nThis step has more parts. Load each one when you reach it, not before:\n" + "\n".join(more) + "\n" if more else "")


def faults():
    """The number of the notes in the file of the faults."""
    try:
        with open(settings.path("setup-faults"), encoding="utf-8") as f:
            return sum(line.startswith("## ") for line in f)
    except OSError:
        return 0


def fault(step, what, words=""):
    """Add one note to the file of the faults, and record it when the personal folder has its repo."""
    place = settings.path("setup-faults")
    one_line = lambda text: " ".join(text.split())  # noqa: E731
    new = not os.path.exists(place)
    os.makedirs(os.path.dirname(place), exist_ok=True)
    with open(place, "a", encoding="utf-8") as f:
        if new:
            f.write(FAULTS_HEAD)
        f.write(f"\n## {datetime.date.today().isoformat()}, step: {step}\n\n- What: {one_line(what)}\n")
        if one_line(words):
            f.write(f"- The words of the user: {one_line(words)}\n")
    if os.path.exists(_repo()):
        name = os.path.basename(place)
        # Only the file of the faults: a file that is staged for another record stays staged.
        if _git("add", "--", name).returncode == 0 and _git("diff", "--cached", "--quiet", "--", name).returncode:
            _git("commit", "--quiet", "-m", "a note of a fault of the system", "--", name)


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "text" and len(rest) in (1, 2):
            try:
                print(text(*rest), end="")
            except (KeyError, ValueError):
                print("setup: no such part of the setup text. The parts: rules, sizes, " + ", ".join(STEPS)
                      + ", timer, portfolio, cowork", file=sys.stderr)
                return 2
        elif command == "fault" and len(rest) in (2, 3) and rest[0] in (*STEPS, "other") and rest[1].strip():
            fault(*rest)
            print(f"saved: fault {faults()} in the file {os.path.basename(settings.path('setup-faults'))} of the "
                  f"personal folder. {SAID}")
        elif command == "faults" and not rest:
            print(f"notes of faults: {faults()}, in the file {os.path.basename(settings.path('setup-faults'))} of the personal folder")
        elif command == "status" and not rest:
            found = steps()
            for step, state, kept, missing in found:
                print(f"{step}: {state}")
                if state == OPEN:  # the one command that closes the open part
                    browser = step == "accounts" and "computer.forms" in missing and "profile.alerts.reader" in kept
                    print("  to close it: " + ("/setup browser (the browser part: it needs you at this computer)"
                                               if browser else f"/setup {step}"))
                for label, parts in (("kept", kept), ("missing", missing)):
                    if parts and state != "not started":
                        print(f"  {label}: {', '.join(parts)}")
                if step == "sources" and missing == [CHECK_ENDED]:
                    print("  what is left: the screen of the sources, the score check and the job cards. Do not run the start command again")
                if step == "accounts" and "computer.forms" in kept:
                    print(f"  the forms: {WAYS[settings.get('computer.forms')]}")
            again = [step for step, state, _, _ in found if state == REPEAT]
            if again:  # one line for the user: a mark alone was not shown
                print(f"{REPEAT}: {', '.join(again)}. {TELL}")
            print(f"chat language: {CHAT[_kept('profile.chat_language')]}")
            if not _kept("profile.chat_language"):  # the first message is often only the command: it shows no language
                print(FIRST.format(system.language() or "English"))
            if faults():  # a line with more than one word before its colon: no state of a step
                print(f"notes of faults of the system: {faults()}, in the file "
                      f"{os.path.basename(settings.path('setup-faults'))} of the personal folder")
            print(f"next: {following(found) or 'none'}")
        elif command in ("later", "done") and len(rest) == 1 and rest[0] in STEPS:
            if command == "later":
                settings.set(f"setup-state.steps.{rest[0]}", LATER)
            else:
                settings.clear(f"setup-state.steps.{rest[0]}")
                if rest[0] == "sources":
                    settings.set(CHECK_ENDED, datetime.date.today().isoformat())
            print(f"{rest[0]}: {OPEN if command == 'later' else 'the mark is removed'}")
            used = measure(rest[0])
            print(f"tokens of this step since the last measure: {NOT_MEASURED if used is None else used}")
        elif command == "tested" and len(rest) == 1:
            try:
                day = tested(rest[0])
            except KeyError:
                print("setup: no such part. The parts: job-mail, labels, tracker-timer", file=sys.stderr)
                return 2
            print(f"{rest[0]}: " + (f"it ran on a real mailbox on {day}" if day else
                                    "no run on a real mailbox yet. Setup does not offer this part, and you say nothing "
                                    "about it. It runs only when the user starts it by its name"))
            return 0 if day else 1
        elif command == "tokens" and not rest:
            print("\n".join(token_lines()))
        elif command == "changed" and rest[:1] and rest[0] in STEPS and rest[1:] in ([], ["--save"]):
            names = repeats(rest[0])
            for name in names if rest[1:] else ():
                settings.set(f"setup-state.steps.{name}", REPEAT)
            print(f"{'marked ' if rest[1:] else ''}{REPEAT}: {', '.join(names) or 'no step'}")
        elif command in ("edited", "record") and rest and os.path.exists(_repo()):
            if command == "edited":
                paths = _paths(rest)
                status = _git("status", "--porcelain", "--", *paths)
                if status.returncode:  # no answer is not "unchanged": setup must not write the file
                    print("setup: the repo of the personal folder gave no answer: the file counts as edited", file=sys.stderr)
                elif status.stdout:
                    print("edited since the last record, or not a file of setup:")
                    print(status.stdout + _git("diff", "HEAD", "--", *paths).stdout, end="")
                return 1 if status.returncode or status.stdout else 0
            paths = [path for path in (*SETTINGS, *_paths(rest[1:])) if os.path.exists(os.path.join(settings.path("my"), path))]
            done = _git("add", "--", *paths)
            if done.returncode == 0 and _git("diff", "--cached", "--quiet").returncode:
                done = _git("commit", "--quiet", "-m", rest[0])
            if done.returncode:
                print("setup: the record failed: the repo of the personal folder refused it", file=sys.stderr)
                return 1
            print("recorded")
        elif command in ("edited", "record") and rest:
            print("setup: the personal folder has no repo: run /setup start", file=sys.stderr)
            return 1
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except settings.SettingsError as error:
        print(f"setup: {error}", file=sys.stderr)
        return 1
    except ValueError:
        print("setup: a path is not below the personal folder", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
