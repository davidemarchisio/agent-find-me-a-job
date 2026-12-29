#!/usr/bin/env python3
"""The check of setup: it tests everything, changes no file, and prints no value of the user.

Run: python3 scripts/setup_check.py

The output has four parts: the version, the tests, the steps, the open points.
- A call with an argument gives exit 2. A test that fails gives exit 1: the repo of the personal folder and its identity, the hooks, tmux,
  the settings files.
- An open point gives no exit code: a step that is not done, job sources that cannot be read, too few job sources, a source that needs
  a reader, a shipped pack that is newer than the copy of the user, a score check that is not finished
  or has an open point, a command of a search that no allow rule covers.

The output holds names of fields, steps, packs and commands, and counts. No value of a file of the
personal folder is printed, so the user can send the output to another person. The sources that need
a reader are a count: the list "sites to read yourself" of /setup sources names them.

The allow rules are those of the two settings files of Claude Code in this folder. A rule of the
settings in the home folder is not read. The version is the newest date in CHANGELOG.md.
"""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True  # the check changes no file: no cache folder beside the scripts
import settings  # noqa: E402
import setup_limited  # noqa: E402
import setup_scores  # noqa: E402
import setup_state  # noqa: E402
import source_works  # noqa: E402
import sources  # noqa: E402

HOOKS = ("pre-commit", "commit-msg", "pre-push")
HOOKS_FOLDER = ".githooks"
# The commands of a search that run with no question when an allow rule covers them. The list of the
# allow rules that the repo ships (scripts/allow-rules.json) covers each of them: a test proves it.
SEARCH_COMMANDS = (
    "python3 scripts/job_run.py daily",
    "python3 scripts/job_run.py weekly",
    "python3 scripts/limits.py status",
)
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def _git(folder, *args):
    try:
        done = subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True)
    except OSError:
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _json(*names):
    """A JSON file of this folder, or None when it is not there or cannot be read."""
    try:
        with open(os.path.join(settings.path("repo"), *names), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def version():
    try:
        with open(os.path.join(settings.path("repo"), "CHANGELOG.md"), encoding="utf-8") as f:
            found = DATE.findall(f.read())
    except OSError:
        found = []
    return max(found, default="no release yet")


def guard():
    """The problems of the guard of the personal folder: its own repo, the identity in it, the hooks."""
    found, my, repo = [], settings.path("my"), settings.path("repo")
    if not os.path.exists(os.path.join(my, ".git")):
        found.append("the personal folder has no repo of its own: run /setup start")
    else:  # with no repo there, git would answer with the settings of this folder
        found += [f"the repo of the personal folder has no local {name}: run /setup start"
                  for name in ("user.name", "user.email") if not _git(my, "config", "--local", name)]
    if _git(repo, "config", "--local", "core.hooksPath") != HOOKS_FOLDER:
        found.append("the hooks are off (core.hooksPath): run /setup computer")
    found += [f"the hook {name} is missing or cannot run" for name in HOOKS
              if not os.access(os.path.join(repo, HOOKS_FOLDER, name), os.X_OK)]
    return found


def _packs():
    try:
        packs = settings.get("profile.regions")
    except settings.SettingsError:
        return []
    return [pack for pack in packs if isinstance(pack, str) and settings.PACK.fullmatch(pack)] if isinstance(packs, list) else []


def _covers(rule, command):
    """True when an allow rule of Claude Code covers the command."""
    if rule == "Bash":
        return True
    pattern = re.fullmatch(r"Bash\((.*)\)", rule if isinstance(rule, str) else "")
    if not pattern:
        return False
    pattern = pattern.group(1)
    if pattern.endswith(":*"):
        return command.startswith(pattern[:-2])
    return fnmatch.fnmatchcase(command, pattern)


def not_covered():
    """Each command of a search that no allow rule covers."""
    rules = []
    for name in ("settings.json", "settings.local.json"):
        found = _json(".claude", name)
        found = found.get("permissions") if isinstance(found, dict) else None
        found = found.get("allow") if isinstance(found, dict) else None
        rules += found if isinstance(found, list) else []
    return [command for command in SEARCH_COMMANDS if not any(_covers(rule, command) for rule in rules)]


def pack_points(pack):
    """The open points of one pack: the count of its job sources, the readers to build, a newer shipped pack."""
    found = []
    try:
        items = sources.load(pack)
    except sources.SourcesError:
        items = None
        found.append(f"the job sources of the pack {pack} cannot be read: run /setup sources")
    if items is not None:
        working, least = source_works.count(items)["working"], source_works.READY["working"]
        if working < least:
            found.append(f"not enough job sources yet ({working} of {least}), pack {pack}: run /setup sources")
        readers = sum(isinstance(source.get("test"), dict) and source["test"].get("state") == "needs a reader" for source in items)
        if readers:
            found.append(f"request for the next version: {readers} sources of the pack {pack} need a reader. "
                         'The list "sites to read yourself" of /setup sources names them')
    shipped = _json("regions", pack, "region.json")
    shipped = shipped.get("pack_date") if isinstance(shipped, dict) else None
    try:
        own = settings.get(f"region.{pack}.pack_date")
    except settings.SettingsError:
        own = None
    if isinstance(shipped, str) and (not isinstance(own, str) or own < shipped):
        found.append(f"the shipped pack {pack} is newer than your copy: run /setup region")
    return found


def _by_hand_point(pack):
    """The open point of a score check that waits for jobs added by hand, for one pack. None: no such point."""
    try:
        return setup_limited.score_point(pack)
    except (OSError, ValueError, sources.SourcesError, settings.SettingsError):
        return None  # the sources that cannot be read have their own point


def open_points(steps):
    """Each open point, with the command that closes it. The last screen of the trial shows this list and no other
    point, so the two screens give the same count."""
    # A point names no part as a file saves it: `python3 scripts/setup_state.py status` lists the missing parts.
    # The browser part of the accounts step has its own command, the one that the step names.
    points = ["the browser part of the accounts step is open: run /setup browser"
              if step == "accounts" and missing == ["computer.forms"] else f"the step {step} is {state}: run /setup {step}"
              for step, state, _, missing in steps if state != "done"]
    for pack in _packs():
        points += pack_points(pack)
    points += [point for point in (setup_scores.point(), *map(_by_hand_point, _packs())) if point]
    points += [f"no allow rule covers this command of a search: {command}" for command in not_covered()]
    return points


def main(args):
    if args:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    failed = guard()
    if not shutil.which("tmux"):
        failed.append("tmux is not installed: run /setup computer")
    failed += [f"settings: {line}" for line in settings.check()]
    steps = setup_state.steps()
    points = open_points(steps)

    print(f"version: {version()}")
    print(f"tests: {len(failed)} failed" if failed else "tests: all passed")
    for line in failed:
        print(f"  FAILED: {line}")
    print("steps:")
    for step, state, _, _ in steps:
        print(f"  {step}: {state}")
    print(f"open points: {len(points)}")
    for line in points:
        print(f"  - {line}")
    return 1 if failed else 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
