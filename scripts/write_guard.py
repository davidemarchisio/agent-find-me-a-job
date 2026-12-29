#!/usr/bin/env python3
"""The hook that refuses a write of a session to a file of the system.

A session for a user writes the personal folder only. Before each call of a write tool of Claude Code
(Write, Edit, MultiEdit, NotebookEdit), .claude/settings.json calls this hook with the JSON of the call
on stdin. Exit 2 with one line on stderr: the write is refused, and the line says the cause and the
next step. Exit 0: the write passes.

A write passes when its file is in the personal folder, outside this folder (a scratch folder), or a
file that git ignores. Each other file of this folder is a file of the system: a tool, a style, a
template, a text of a command, a test, also a new one.

The block is on in a folder that holds a personal folder. A clone with no personal folder is the clone
of a developer, and it has no block. A developer with a personal folder sets the environment value
AFMAJ_DEVELOPER=1. The hook checks no command of the shell, and it changes nothing outside this folder.
A call that the hook cannot read is not stopped.
Test: python3 scripts/test_write_guard.py
"""
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEVELOPER = "AFMAJ_DEVELOPER"
REFUSED = ("Refused: a session for a user writes the personal folder only, and {} is a file of the system. "
           "Do not change it in another way. Write the fault down for the user with "
           "`python3 scripts/setup_state.py fault STEP \"<what is wrong>\"`, and go on.")


def _inside(path, folder):
    return path == folder or path.startswith(folder + os.sep)


def refusal(path, cwd=ROOT):
    """The line of the refusal for a write to this path, or None when the write passes."""
    import settings
    my = os.path.realpath(settings.path("my"))
    if os.environ.get(DEVELOPER) == "1" or not os.path.isdir(my):
        return None
    root = os.path.realpath(ROOT)
    full = os.path.realpath(os.path.join(cwd, path))
    if _inside(full, my) or not _inside(full, root):
        return None
    try:  # exit 0: git ignores the file. With no git and with no repo, each other file of this folder is refused.
        if subprocess.run(["git", "-C", root, "check-ignore", "-q", full], capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=20).returncode == 0:
            return None
    except (OSError, subprocess.TimeoutExpired):
        pass
    return REFUSED.format(os.path.relpath(full, root))


def main():
    try:
        call = json.load(sys.stdin)
        given = call["tool_input"]
        path = given.get("file_path") or given.get("notebook_path")
        line = refusal(path, call.get("cwd") or ROOT) if isinstance(path, str) and path else None
    except Exception:  # a fault of the hook never stops a session
        line = None
    if line:
        print(line, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
