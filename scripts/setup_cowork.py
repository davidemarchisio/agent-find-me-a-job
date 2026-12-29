#!/usr/bin/env python3
"""The optional part "cowork" of setup: the tracker skill for Cowork, and the hook that copies
the PDF files of the applications to a folder that Claude Desktop can read.

Commands:
    skill             write the skill text with the paths of this computer into the folder cowork
                      of the personal folder, and pack it there as a zip file
    hook on FOLDER    save the folder, and add the hook to the local settings of Claude Code
    hook off          remove the hook from the local settings. The saved folder stays.
    copy              the work of the hook: copy each PDF file of the applications that is new
                      or changed. With no saved folder it does nothing.

The rules:
- The skill text is made from scripts/cowork-skill.md. The repo holds no packed skill.
- The hook is off until the user runs "hook on". Its folder is the value computer.cowork.copy_folder.
- The copy keeps the folders of the applications. It deletes no file of the target folder.
- State outside WSL: built, not tested.

Test: python3 scripts/test_setup_cowork.py
"""
import json
import os
import re
import shlex
import shutil
import sys
import zipfile

sys.dont_write_bytecode = True
import settings  # noqa: E402
from job_applied import NOT_SENT  # noqa: E402

NAME = "job-application-tracker"
TEMPLATE = os.path.join(settings.ROOT, "scripts", "cowork-skill.md")
FOLDER_KEY = "computer.cowork.copy_folder"
LOCAL = os.path.join(settings.ROOT, ".claude", "settings.local.json")
EVENT = "Stop"  # the hook runs when Claude Code ends an answer
HOOK = 'python3 -B "$CLAUDE_PROJECT_DIR/scripts/setup_cowork.py" copy'


class CoworkError(Exception):
    """A step that cannot be done. The text names the step, never a value."""


def _windows(text):
    """One argument for PowerShell."""
    return text if re.fullmatch(r"[\w/.:=-]+", text) else "'" + text.replace("'", "''") + "'"


def commands():
    """The start of a tracker command: (for a tool of the computer, for the terminal of the user)."""
    repo, my = settings.path("repo"), settings.path("my")
    other = os.environ.get(settings.VARIABLE)  # the personal folder is not the default one
    script = ["python3", "scripts/tracker.py"]
    shell = f"cd {shlex.quote(repo)} && " + " ".join(
        ([f"{settings.VARIABLE}={shlex.quote(my)}"] if other else []) + script)
    system = os.environ.get("WSL_DISTRO_NAME")
    if not system:
        return shell, shell
    parts = ["wsl.exe", "-d", system, "--cd", repo, "--exec"]
    parts += (["env", f"{settings.VARIABLE}={my}"] if other else []) + script
    return " ".join(_windows(part) for part in parts), shell


def skill():
    """Write the skill text and pack it. Returns the names of the two files."""
    with open(TEMPLATE, encoding="utf-8") as f:
        text = f.read()
    run, shell = commands()
    for mark, value in (("{RUN}", run), ("{SHELL}", shell), ("{NOT_SENT}", NOT_SENT)):
        text = text.replace(mark, value)
    folder = settings.path("cowork")
    os.makedirs(os.path.join(folder, NAME), exist_ok=True)
    with open(os.path.join(folder, NAME, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write(text)
    with zipfile.ZipFile(os.path.join(folder, NAME + ".zip"), "w", zipfile.ZIP_DEFLATED) as pack:
        pack.writestr(NAME + "/SKILL.md", text)
    return f"{NAME}/SKILL.md", NAME + ".zip"


def _local():
    if not os.path.exists(LOCAL):
        return {}
    try:
        with open(LOCAL, encoding="utf-8") as f:
            data = json.load(f)
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict) \
            or not isinstance(data.get("hooks", {}).get(EVENT, []), list):
        raise CoworkError("the local settings of Claude Code cannot be read: nothing is changed")
    return data


def _switch(on):
    """Add or remove the hook in the local settings. Each other entry stays."""
    data = _local()
    hooks = data.setdefault("hooks", {})
    entries = []
    for entry in hooks.get(EVENT, []):
        if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
            kept = [h for h in entry["hooks"] if not (isinstance(h, dict) and h.get("command") == HOOK)]
            if not kept and entry["hooks"]:
                continue  # the entry held this hook only
            entry = {**entry, "hooks": kept}
        entries.append(entry)
    if on:
        entries.append({"hooks": [{"type": "command", "command": HOOK}]})
    hooks[EVENT] = entries
    if not entries:
        del hooks[EVENT]
    if not hooks:
        del data["hooks"]
    if not data and not os.path.exists(LOCAL):
        return
    os.makedirs(os.path.dirname(LOCAL), exist_ok=True)
    with open(LOCAL, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def _inside(folder, base):
    folder, base = os.path.realpath(folder), os.path.realpath(base)
    return os.path.commonpath([folder, base]) == base


def hook_on(folder):
    folder = os.path.abspath(os.path.expanduser(folder)) if folder.strip() else ""  # no name is not the folder of the command
    if not os.path.isdir(folder):
        raise CoworkError("the folder is not there: make it first, and name it as this system reads it")
    if _inside(folder, settings.path("applications")):
        raise CoworkError("the folder must be outside the folder of the applications")
    _local()  # local settings that cannot be read stop the command before the folder is saved
    settings.set(FOLDER_KEY, folder)
    _switch(True)


def copy():
    """Copy each PDF file of the applications that is new or changed. Returns the count."""
    try:
        target = settings.get(FOLDER_KEY)
    except settings.SettingsError:
        return 0  # no folder: the hook was never turned on
    source = settings.path("applications")
    if not os.path.isdir(target) or _inside(target, source):
        raise CoworkError("the folder of the hook is not there, or it is inside the applications: run hook on FOLDER again")
    count = 0
    for base, _, names in os.walk(source):
        for name in names:
            if not name.lower().endswith(".pdf"):
                continue
            old = os.path.join(base, name)
            new = os.path.join(target, os.path.relpath(old, source))
            state = os.stat(old)
            # the copy gets the time of its source: the same size and the same time (a file system can cut it) is no change
            if os.path.exists(new) and os.path.getsize(new) == state.st_size and abs(os.path.getmtime(new) - state.st_mtime) < 2:
                continue
            os.makedirs(os.path.dirname(new), exist_ok=True)
            shutil.copy2(old, new)
            count += 1
    return count


def main(args):
    try:
        if args == ["skill"]:
            text, pack = skill()
            print(f"made: {text} and {pack} in the folder cowork of the personal folder")
        elif len(args) == 3 and args[:2] == ["hook", "on"]:
            hook_on(args[2])
            print("the hook is on: it copies the PDF files of the applications when Claude Code ends an answer")
        elif args == ["hook", "on"]:
            raise CoworkError("the hook needs its folder: ask the user, then run hook on FOLDER")
        elif args == ["hook", "off"]:
            _switch(False)
            print("the hook is off")
        elif args == ["copy"]:
            count = copy()
            if count:
                print(f"copied: {count} PDF file(s)")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (CoworkError, settings.SettingsError) as error:
        print(f"setup_cowork: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error can hold a path: only its kind is printed
        print(f"setup_cowork: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
