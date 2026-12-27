#!/usr/bin/env python3
"""The hook that names a session of Claude Code after its job card.

The prompt "/apply N" (also "apply N" and "/apply #N", in small or capital letters) gives the session the name "#N - <Role>, <Company>". The role and the
company come from the title of job card N. When the board gives no such card, the name is "#N".
Each other prompt gets no name. The hook never stops a prompt: it ends with exit 0.

.claude/settings.json calls it at each prompt. It reads the JSON of the hook from stdin and
writes the JSON with the name to stdout.
Test: python3 scripts/test_session_title.py
"""
import json
import re
import subprocess
import sys

sys.dont_write_bytecode = True

PROMPT = re.compile(r"/?apply\s+#?(\d+)\b", re.I)


def card_title(number):
    """The title of a card of the board, or None when the board gives no such card."""
    try:
        import board
        command, env = board._command(["show", number, "--json"])
        shown = subprocess.run(command, env=env, capture_output=True, text=True, timeout=20,
                               stdin=subprocess.DEVNULL)
        return json.loads(shown.stdout)["title"] if shown.returncode == 0 else None
    except Exception:  # no board, no settings, no Node.js: the name is the number alone
        return None


def session_title(prompt, card_title=card_title):
    """The name of the session for this prompt, or None when the prompt starts no application."""
    m = PROMPT.match(prompt if isinstance(prompt, str) else "")
    if not m:
        return None
    try:
        import board  # only for a prompt that starts an application, and a board that does not load is no fault
        card = board.parse_title(card_title(m[1]))
    except Exception:
        card = None
    return f"#{m[1]} - {card.role}, {card.company}" if card else f"#{m[1]}"


def main():
    try:
        title = session_title(json.load(sys.stdin).get("prompt"))
    except Exception:
        title = None
    if title:
        json.dump({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "sessionTitle": title}}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
