#!/usr/bin/env python3
"""Batch applications: one agent session for each job card, side by side in tmux.

  python3 scripts/batch.py start [test] CARD...   start one session for each card: it runs /apply CARD.
                                                  With the word test, each session fills the local test form.
  python3 scripts/batch.py sent CARD...           close the session of each of these cards. A session whose
                                                  card waits for the user is told first that its application
                                                  is sent: the user submitted that form.
  python3 scripts/batch.py loop [CYCLES]          CYCLES times: close each session whose card is moved, start
                                                  the next job cards (status todo, when now), and wait.

No command of this file submits a form. Each session runs /apply: it fills the form of the employer,
submits it and moves its card, as that command says. A card that /apply cannot finish is blocked and
waits for the user.

The applications of one week have no limit by default: each card gets its session. When the user set a
limit (profile.limits.applications_week, scripts/limits.py), it stops each start: a session that runs
and whose card is still todo or doing counts as one application. Exit 3: that limit is reached.

The values come from the settings: the model (computer.models.default), the programs
(computer.tools.tmux, computer.tools.claude; with no value: the plain name), and the sizes
computer.loops.batch_cycles, batch_sessions (the most new sessions of one cycle), batch_pause_seconds
(the wait of one cycle) and batch_wait_seconds (the longest wait for one session).
A session runs in the automatic permission mode, because no user sits at the screen of a batch. To
make each session ask before a command that no allow rule covers:
python3 scripts/settings.py set computer.batch.permissions ask
Each line that a command prints goes also to the log: batch.log in the folder logs of the personal folder.
Test: python3 scripts/test_batch.py
"""
import datetime as dt
import math
import os
import shlex
import subprocess
import sys
import time

sys.dont_write_bytecode = True
import board  # noqa: E402
import limits  # noqa: E402
import settings  # noqa: E402
import tracker  # noqa: E402
import update  # noqa: E402

SESSION = "apply"  # the name of the tmux session
OPTION = "@afmaj_card"  # the pane of a session holds the number of its card in this option
LOG = "batch.log"
POLL = 2  # seconds between two looks at a session
OPEN = ("todo", "doing")  # a card in one of these has no application yet
WAITS = ("blocked",)  # the form is ready, and the user submits it
SENT = "The application is sent."
EXIT = "/exit"
PERMISSIONS = {"ask": [], "auto": ["--permission-mode", "auto"]}


class BatchError(Exception):
    """tmux cannot run."""


def _tool(name):
    try:
        return settings.get(f"computer.tools.{name}")
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        return name


def tmux(*args):
    """The output of one tmux command, or None when tmux says no."""
    try:
        done = subprocess.run([_tool("tmux"), *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BatchError(f"tmux does not run ({type(error).__name__}): run /setup check") from None
    return done.stdout if done.returncode == 0 else None


def say(text):
    """Print one line and add it to the log."""
    print(text, flush=True)
    folder = settings.path("logs")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, LOG), "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now().isoformat(timespec='seconds')} {text}\n")


def panes():
    """The pane of each session of a batch that runs: the number of the card and its pane."""
    found = {}
    for line in (tmux("list-panes", "-a", "-F", f"#{{pane_id}} #{{{OPTION}}}") or "").splitlines():
        pane, _, card = line.partition(" ")
        if card.strip():
            found[card.strip()] = pane
    return found


def statuses():
    """The status of each card of the board, by its number."""
    return {str(task["id"]): task["status"] for task in board.cli("list")}


def free(cards=None, running=None):
    """How many applications may start in this week. With no limit of the user: no end (math.inf)."""
    most = limits.applications_limit()
    if most is None:
        return math.inf
    cards, running = statuses() if cards is None else cards, panes() if running is None else running
    pending = sum(cards.get(card) in OPEN for card in running)
    return most - limits.applications() - pending


def words(card, test=False):
    """What follows the agent program on the command line of one session."""
    try:
        mode = settings.get("computer.batch.permissions")
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        mode = "auto"  # the default: a batch has no user at its screen
    return ["-n", card, "--model", settings.get("computer.models.default"), *PERMISSIONS[mode],
            f"/apply {card}" + (" test" if test else "")]


def command(card, test=False):
    """The command line of one session, as one text for tmux."""
    variables = [f"{update.NO_LOOK}=1"]
    if os.environ.get(settings.VARIABLE):  # a pane gets the variables of the tmux server, not of this command
        variables.append(f"{settings.VARIABLE}={settings.path('my')}")
    return shlex.join(["env", *variables, _tool("claude"), *words(card, test)])


def choose(ids, cards, running):
    """The cards of ids that get a session, and True when the limit that the user set for the week left one out."""
    left, good, over = free(cards, running), [], False
    for card in ids:
        if card in running:
            say(f"#{card}: a session runs already, skipped")
        elif cards.get(card) not in OPEN:
            say(f"#{card}: the card is {cards.get(card, 'not on the board')}, skipped")
        elif len(good) >= left:
            over = True
            say(f"#{card}: not started, the limit of applications of this week is reached")
        else:
            good.append(card)
    return good, over


def over_limit():
    """Say that the limit of the week stopped a start. The exit code."""
    say(limits.application_stop() or "The limit of applications of this week is reached with the sessions that run.")
    return limits.STOP


def start(ids, test=False):
    """Start one session for each card. A limit that the user set for the week holds. Exit code."""
    good, over = choose(ids, statuses(), panes())
    first = None
    for card in good:
        place = ["-P", "-F", "#{pane_id}", "-c", settings.path("repo"), command(card, test)]
        if first:
            pane = tmux("split-window", "-d", "-t", first, *place)
            tmux("select-layout", "-t", first, "even-horizontal" if len(good) == 2 else "tiled")
        elif tmux("has-session", "-t", f"={SESSION}") is None:
            pane = tmux("new-session", "-d", "-s", SESSION, "-n", card, *place)
        else:
            pane = tmux("new-window", "-d", "-t", f"={SESSION}:", "-n", card, *place)
        if pane is None:
            say(f"#{card}: tmux did not start the session")
            continue
        pane = pane.strip()
        first = first or pane
        tmux("set-option", "-p", "-t", pane, OPTION, card)
        say(f"#{card}: session started")
    if good:
        say(f"To see the sessions: tmux attach -t {SESSION}")
    return over_limit() if over else 0


def send(pane, text):
    """Type one line into a session. What happens next shows that it arrived."""
    tmux("send-keys", "-t", pane, "C-u")
    tmux("send-keys", "-t", pane, "-l", text)
    tmux("send-keys", "-t", pane, "Enter")


def _wait(ready, limit):
    """True when ready() gave True two times in a row before the limit, in seconds."""
    end, row = time.monotonic() + limit, 0
    while True:
        row = row + 1 if ready() else 0
        if row >= 2:
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(POLL)


def _still(pane):
    """A test: True when the text of the pane is the same as at the call before, or when the pane is gone.
    A session that works changes its text."""
    seen = []

    def same():
        seen.append(tmux("capture-pane", "-p", "-t", pane))
        return seen[-1] is None or len(seen) > 1 and seen[-1] == seen[-2]
    return same


def sent(ids):
    """Close the session of each card. A session whose card waits for the user is told first that its application is sent."""
    limit, cards, running = settings.get("computer.loops.batch_wait_seconds"), statuses(), panes()
    told, closing = [], []
    for card in ids:
        if card not in running:
            say(f"#{card}: no session in tmux, skipped")
        elif cards.get(card) in OPEN:
            say(f"#{card}: the card is {cards[card]}, the application is not ready, skipped")
        elif cards.get(card) in WAITS:
            send(running[card], SENT)
            told.append(card)
        else:
            closing.append(card)
    for card in told:  # in the order of the cards: the others work while this one is waited for
        still = _still(running[card])
        if _wait(lambda: statuses().get(card) not in WAITS and still(), limit):
            closing.append(card)
        else:
            say(f"#{card}: the card is not moved after {limit} s, session left open")
    for card in closing:
        send(running[card], EXIT)
    for card in closing:
        if _wait(lambda: card not in panes(), limit):
            say(f"#{card}: session closed")
        else:
            say(f"#{card}: the session did not exit, look at its pane")
    return 0


def loop(cycles=None):
    """The apply loop. It stops at the limit of applications of the week, when the user set one."""
    cycles = settings.get("computer.loops.batch_cycles") if cycles is None else cycles
    most, pause = settings.get("computer.loops.batch_sessions"), settings.get("computer.loops.batch_pause_seconds")
    code = 0
    for cycle in range(cycles):
        cards = statuses()
        moved = [card for card in panes() if cards.get(card) not in OPEN + WAITS]
        if moved:  # a card that waits for the user keeps its session: the user did not say that it is sent
            sent(moved)
        reason = limits.application_stop()
        if reason or free() <= 0:
            code = over_limit()
            say("The loop stops.")
            return code
        ready = board.cli("list", "--status", "todo", "--when", "now", "--initiative", "application")
        code = start([str(task["id"]) for task in ready][:most])
        if code:
            say("The loop stops.")
            return code
        if cycle < cycles - 1:
            time.sleep(pause)
    return code


def main(args):
    name, rest = (args[0], args[1:]) if args else ("", [])
    test = name == "start" and rest[:1] == ["test"]
    ids = list(dict.fromkeys(rest[1:] if test else rest))  # a card that is named two times is one card
    usable = {"start": bool(ids), "sent": bool(ids), "loop": len(ids) <= 1}
    if not usable.get(name) or not all(word.isascii() and word.isdigit() and int(word) for word in ids):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        if name == "start":
            return start(ids, test)
        if name == "sent":
            return sent(ids)
        return loop(int(ids[0]) if ids else None)
    except (settings.SettingsError, tracker.TrackerError, BatchError, RuntimeError) as error:  # no count: no new work
        print(f"batch: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
