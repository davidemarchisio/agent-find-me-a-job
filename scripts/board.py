#!/usr/bin/env python3
"""The launcher of the task board, and the title of a job card
"<Company> application: <Role> (<Language>) NN%": the one place that knows them.

The board is scripts/board.js with its page scripts/board.html. Its file is the board file of the
personal folder (settings.path("board")), and the actor of each change is the setting
profile.board.actor. Nothing is installed on the computer.

  python3 scripts/board.py <command> [args]   run a board command (no command: the list of commands)
  python3 scripts/board.py serve <port>       show the page of the board at that port of this computer
Python: cli(*args) runs a command; add and list return its JSON. A board that cannot run or cannot
be read raises, so that a search stops.
Test: python3 scripts/test_board.py
"""
import json
import os
import re
import subprocess
import sys
from collections import namedtuple

sys.dont_write_bytecode = True  # a command of the board writes nothing in this folder
import job_language  # noqa: E402
import settings  # noqa: E402

BOARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "board.js")
ROLE_CLOSED = "role closed"  # the note of a card whose role is closed; the undo opens only a card with this note
SWEEP_UNDONE = "sweep undone"  # the note of a card whose role an undo of the expiry sweep opened again (job_sweep)
Card = namedtuple("Card", "company role fit")
_CARD = re.compile(r"(.+?) application: (.+)", re.I)
_FIT = re.compile(r"(\d+)\s*%\s*$")
_WELL_FORMED = re.compile(r".+ application: .+ \([^)]+\) \d+%")


def _command(args):
    """The command line of the board and its variables: the file and the actor come from the settings."""
    try:
        node = settings.get("computer.tools.node")
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        node = "node"
    env = {**os.environ, "BOARD_FILE": settings.path("board"), "BOARD_AGENT": settings.get("profile.board.actor")}
    return [node, BOARD, *map(str, args)], env


def cli(*args):
    """Run a board command. add and list return its JSON, each other command None."""
    command, env = _command([*args, "--json"])
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=120, env=env)
    except OSError as error:
        raise RuntimeError(f"the board cannot run: Node.js does not start ({type(error).__name__})") from None
    if r.returncode:
        raise RuntimeError(f"board {args[0]} failed ({r.returncode}): {r.stderr.strip()}")
    return json.loads(r.stdout) if args[0] in ("add", "list") else None


def languages():
    """The language names that a card title may hold: the languages of the profile and of each pack of the user."""
    return list(dict.fromkeys(name for pack in settings.get("profile.regions") for name in job_language.names(pack)))


def card_title(company, role, language, fit):
    return f"{company} application: {role} ({language}) {fit}%"


def _tail():
    names = "|".join(re.escape(name) for name in languages())
    return re.compile(rf"\s*\(({names})\)\s*(\d+\s*%)?\s*$", re.I)


def parse_title(title):
    """Card(company, role, fit) of a job card title, fit None when it has none; None for any other card."""
    m = _CARD.match(title or "")
    if not m:
        return None
    fit = _FIT.search(title)
    return Card(m[1], _tail().sub("", m[2]), int(fit[1]) if fit else None)


def title_language(title):
    """The language name in the last brackets of a card title, as the settings write it, or None."""
    m = _tail().search(title or "")
    return next((name for name in languages() if m and name.casefold() == m[1].casefold()), None)


def well_formed(title):
    """True for a title with a language and a fit. Any other title is a fault of the card."""
    return bool(_WELL_FORMED.fullmatch(title or ""))


if __name__ == "__main__":
    try:
        command, env = _command(sys.argv[1:])
        sys.exit(subprocess.run(command, env=env).returncode)
    except settings.SettingsError as error:
        sys.exit(f"board: {error}")
    except OSError as error:
        sys.exit(f"board: Node.js does not start ({type(error).__name__})")
