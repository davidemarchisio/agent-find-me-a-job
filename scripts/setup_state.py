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

The state of a step comes from the files of the personal folder. The state file holds what the other
files cannot show: a step set to "later", a step that must repeat, and the days and counts that the
tools of the steps save there. A path is below the personal folder.
No output of status, later, changed, done or record holds a value: it holds names of fields and files.
The line of the chat language says only if one is saved: a new session has no other way to know it.
"""
import os
import subprocess
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402

STEPS = ("start", "computer", "cv", "region", "targets", "sources", "accounts", "forms", "trial")
# A changed answer of a step: these steps use it, so they repeat.
REPEATS = {
    "start": ("computer", "cv", "region"), "cv": ("targets", "forms"), "region": ("sources",),
    "targets": ("sources",), "sources": ("trial",), "accounts": ("trial",),
}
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
    "sources": ("sources.{pack}.state", "sources.{pack}.run.ended"),  # a run of the user ended, also one with no source
    # The answer to the question for the job mail (on or off), then: the agent fills the forms in the form
    # browser, or "forms by hand". The step is not done while the question was not asked.
    "accounts": ("profile.alerts.reader", "computer.forms"),
    "forms": ("profile.form_answers",),  # one of FORM_ANSWERS: the CV step saves other form answers
    "trial": ("leads", "processes", "tracker", "setup-state.trial.shown"),  # the last screen of the trial was shown
}
FORM_ANSWERS = ("salary_expectation", "earliest_start", "relocation", "background_check", "travel", "gender",
                "disability")  # the screen of the forms step
OPEN = "open"  # the word on the screen for a step set to "later"
CHAT = {True: "saved. Read it with `python3 scripts/settings.py get profile.chat_language`, and write to the user in it",
        False: "not saved. Write in the language that the user writes in, and save its name as profile.chat_language"}
LATER, REPEAT = settings.STEP_STATES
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
            return isinstance(answers, dict) and any(answers.get(name) not in settings.EMPTY for name in FORM_ANSWERS)
        if "{pack}" in part:
            part = part.format(pack=settings.get("profile.regions")[0])
        return settings.get(part) not in settings.EMPTY
    except (settings.SettingsError, IndexError):
        return False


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


def _git(*args):
    return subprocess.run(["git", "-C", settings.path("my"), *args], capture_output=True, text=True)


def _paths(paths):
    """The paths, each below the personal folder. ValueError for a path that leaves it."""
    my = settings.path("my")
    for path in paths:
        if os.path.isabs(path) or os.path.relpath(os.path.join(my, path), my).split(os.sep)[0] == "..":
            raise ValueError
    return list(paths)


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "status" and not rest:
            found = steps()
            for step, state, kept, missing in found:
                print(f"{step}: {state}")
                for label, parts in (("kept", kept), ("missing", missing)):
                    if parts and state != "not started":
                        print(f"  {label}: {', '.join(parts)}")
            print(f"chat language: {CHAT[_kept('profile.chat_language')]}")
            print(f"next: {following(found) or 'none'}")
        elif command in ("later", "done") and len(rest) == 1 and rest[0] in STEPS:
            if command == "later":
                settings.set(f"setup-state.steps.{rest[0]}", LATER)
            else:
                settings.clear(f"setup-state.steps.{rest[0]}")
            print(f"{rest[0]}: {OPEN if command == 'later' else 'the mark is removed'}")
        elif command == "changed" and rest[:1] and rest[0] in STEPS and rest[1:] in ([], ["--save"]):
            names = repeats(rest[0])
            for name in names if rest[1:] else ():
                settings.set(f"setup-state.steps.{name}", REPEAT)
            print(f"{'marked ' if rest[1:] else ''}{REPEAT}: {', '.join(names) or 'no step'}")
        elif command in ("edited", "record") and rest and os.path.exists(_repo()):
            if command == "edited":
                status = _git("status", "--porcelain", "--", *_paths(rest))
                if status.returncode:  # no answer is not "unchanged": setup must not write the file
                    print("setup: the repo of the personal folder gave no answer: the file counts as edited", file=sys.stderr)
                elif status.stdout:
                    print("edited since the last record, or not a file of setup:")
                    print(status.stdout + _git("diff", "HEAD", "--", *rest).stdout, end="")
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
    sys.exit(main(sys.argv[1:]))
