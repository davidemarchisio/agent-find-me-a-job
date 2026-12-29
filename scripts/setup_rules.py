#!/usr/bin/env python3
"""The rules file of the user: the file of the personal folder that each agent reads last.

Commands:
  setup_rules.py make        make the file with its head and with no rule. A file that is there is kept
  setup_rules.py add TEXT    add one rule at the end of the file, in the words of the user
  setup_rules.py show        the rules of the file
  setup_rules.py check       exit 0: the file is there. Exit 1: it is not

The file is settings.path("rules"). AGENTS.md says what a rule of the user can do and what it cannot.
Setup makes the file in the targets step, and asks the user one time for rules. After setup the user
writes the file by hand, and an agent adds a line only when the user says so.

A rule is saved as one line with single spaces. `add` changes no line that is there: it writes the
old text and the new line to one new file that replaces the old one. Each change is recorded.

Only `show` prints a rule of the user.

Test: python3 scripts/test_setup_rules.py
"""
import contextlib
import io
import os
import re
import sys

sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402

HEAD = """# My rules

The agents read this file last. A rule here is stronger than a rule of the system.
I write the rules. An agent adds a lesson only when I say so.

"""


class RulesError(Exception):
    """A problem of the rules file. The text never holds a value of the user."""


def _read():
    """The text of the file, or None when the file is not there."""
    try:
        with open(settings.path("rules"), encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None


def _save(text, part):
    setup_start._guarded()
    place = settings.path("rules")
    with open(place + ".new", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(place + ".new", place)  # a stop in the middle of the write leaves the old rules whole
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        failed = setup_state.main(["record", part, os.path.relpath(place, settings.path("my"))])
    if failed:
        raise RulesError("the record failed: the repo of the personal folder refused it")


def make():
    """Make the file when it is not there. True: it was made."""
    if _read() is not None:
        return False
    _save(HEAD, "the rules file of the user, with no rule")
    return True


def add(text):
    rule = re.sub(r"^[-*] ", "", " ".join(text.split()))  # one list mark: the file writes its own
    rule = "" if rule in ("-", "*") else rule
    if not rule:
        raise RulesError("no rule: the text is empty")
    old = _read()
    old = HEAD if old is None else old if old.endswith("\n") or not old else old + "\n"
    _save(f"{old}- {rule}\n", "one more rule of the user")


def rules():
    """Each line of the file that is a rule."""
    return [line.strip() for line in (_read() or "").splitlines() if line.lstrip().startswith(("-", "*"))]


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "make" and not rest:
            print("made: the rules file, with no rule" if make() else "kept: the rules file is there")
        elif command == "add" and len(rest) == 1:
            add(rest[0])
            print(f"saved: the rule. The file holds {len(rules())} rule(s)")
        elif command == "show" and not rest:
            print("\n".join(rules()) or "the file holds no rule")
        elif command == "check" and not rest:
            if _read() is None:
                print("missing: the rules file of the user: run `python3 scripts/setup_rules.py make`")
                return 1
            print(f"the rules file is there: {len(rules())} rule(s)")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (RulesError, setup_start.StartError, settings.SettingsError) as error:
        print(f"setup: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"setup: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
