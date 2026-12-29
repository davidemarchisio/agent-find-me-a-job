#!/usr/bin/env python3
"""Batch applications in Herdr: one agent session for each job card, each in a pane of Herdr.

This tool is for a user who works in Herdr. It runs only after the user chose Herdr:
  python3 scripts/settings.py set computer.batch.program herdr
The default is tmux (scripts/batch.py). State: built, not tested by a user.

  python3 scripts/batch_herdr.py start [test] CARD...  one new tab in the workspace "apply", with one pane and one
                                                       session for each card: it runs /apply CARD.
                                                       With the word test, each session fills the local test form.
  python3 scripts/batch_herdr.py sent CARD...          close the session of each of these cards. A session whose
                                                       card waits for the user is told first that its application
                                                       is sent: the user submitted that form.
  python3 scripts/batch_herdr.py waiting CARD...       close the session of each card that waits for the user, when
                                                       the session is idle on two looks. The card is not changed.
  python3 scripts/batch_herdr.py loop [CYCLES]         CYCLES times: close each session whose card is moved or waits
                                                       for the user, start the next job cards (status todo, each
                                                       horizon, in the order of the board), and wait. Then up to
                                                       three more looks at the sessions.

No command of this file submits a form. Each session runs /apply: it fills the form of the employer,
submits it and moves its card, as that command says. A card that /apply cannot finish is blocked and
waits for the user. A session that is closed while its card waits frees its memory. After the user did
the step of that card, the user starts the card again or tells a new session that its application is sent.

A session is found by its name, the number of its card, in the list of sessions of the agent program,
and by its pane in the list of Herdr. So a session that the user started by hand in Herdr with that
name is found too. A pane of the workspace "apply" is closed after its session. A pane of another
workspace stays.

The applications of one week have no limit by default. A limit that the user set stops each start, as in
scripts/batch.py. Exit 3: that limit is reached.
The values come from the settings: the model, the permission mode, the cycles and the longest wait of
scripts/batch.py, and the program computer.tools.herdr (with no value: the plain name). The loop of Herdr has
two sizes of its own: computer.loops.herdr_sessions (the most new sessions of one cycle) and
computer.loops.herdr_pause_seconds (the wait of one cycle). Herdr starts the agent program by its plain name.
Each line that a command prints goes also to the log: batch.log in the folder logs of the personal folder.
Test: python3 scripts/test_batch_herdr.py
"""
import collections
import json
import os
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
import batch  # noqa: E402
import board  # noqa: E402
import limits  # noqa: E402
import settings  # noqa: E402
import tracker  # noqa: E402

WORKSPACE = "apply"  # the label of the workspace of Herdr
QUIET = ("idle", "done")  # Herdr says that a session waits for its next line
DIALOG = re.compile("Background work is running|Exit and stop tasks")  # the agent program asks before it exits
NAME = re.compile(r"(\d+)|#(\d+)(?: .*)?")  # the name of a session: the number of its card
RETRY = 3  # seconds before the second try of a start
TAKEN = 5000  # milliseconds: Herdr shows the old state for a moment after a line was sent
DIALOG_PAUSE = 15  # seconds for the background work of a session, before the exit command is sent again
EXTRA = 60  # seconds more than the longest wait, before a session that does not exit is left
PASSES = 3  # the looks at the sessions after the last cycle of the loop
PASS_PAUSE = 30  # seconds before each of them

Session = collections.namedtuple("Session", "pid pane workspace")


def _run(program, *args):
    try:
        return subprocess.run([batch._tool(program), *args], capture_output=True, text=True)
    except OSError as error:
        raise batch.BatchError(f"{program} does not run ({type(error).__name__}): run /setup check") from None


def herdr(*args):
    """The result of one Herdr command, or None when Herdr says no."""
    done = _run("herdr", *args)
    if done.returncode:
        return None
    try:
        result = json.loads(done.stdout).get("result")
    except (ValueError, AttributeError):
        result = None
    return result if isinstance(result, dict) else {}


def workspace():
    """The ID of the workspace of the batches, or None."""
    for found in (herdr("workspace", "list") or {}).get("workspaces", []):
        if found.get("label") == WORKSPACE:
            return found.get("workspace_id")
    return None


def sessions():
    """The sessions of each card, by the number of the card. A session outside Herdr has no pane."""
    done = _run("claude", "agents", "--json")
    try:
        agents = json.loads(done.stdout) if done.returncode == 0 else None
    except ValueError:
        agents = None
    if not isinstance(agents, list):
        raise batch.BatchError("the agent program gave no list of its sessions")
    where = {}
    for agent in (herdr("agent", "list") or {}).get("agents", []):
        if (agent.get("agent_session") or {}).get("value"):  # with no value, a session with no ID would get this pane
            where[agent["agent_session"]["value"]] = (agent.get("pane_id"), agent.get("workspace_id"))
    found = {}
    for agent in agents:
        name = NAME.fullmatch(str(agent.get("name", "")))
        if name and agent.get("pid"):
            pane, place = where.get(agent.get("sessionId") or "", (None, None))
            found.setdefault(name.group(1) or name.group(2), []).append(Session(agent["pid"], pane, place))
    return found


def one(card, found):
    """The one session of a card in a pane of Herdr, or None with the reason said."""
    if len(found.get(card, [])) > 1:
        batch.say(f"#{card}: several sessions with this name, skipped")
    elif card not in found:
        batch.say(f"#{card}: no session found, skipped")
    elif not found[card][0].pane:
        batch.say(f"#{card}: the session is not in a pane of Herdr, skipped")
    else:
        return found[card][0]
    return None


def status(pane):
    got = herdr("agent", "get", pane)
    return ((got or {}).get("agent") or {}).get("agent_status") or "gone"


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def tell(pane, text):
    """Send one line to a session. False when Herdr did not take it."""
    if herdr("agent", "prompt", pane, text) is None:
        return False
    herdr("agent", "wait", pane, "--until", "working", "--until", "blocked", "--timeout", str(TAKEN))
    return True


def split(pane, direction, parts, place):
    """Split a pane so that the new pane gets all parts but one. The ID of the new pane, or None when Herdr made none."""
    got = herdr("pane", "split", pane, "--direction", direction, "--ratio", f"{1 / parts:g}", *place) if pane else None
    return ((got or {}).get("pane") or {}).get("pane_id")


def grid(pane, count, place):
    """Split one pane into count panes of the same size: columns first, then the rows of each column."""
    columns = 1
    while columns * columns < count:
        columns += 1
    tops, panes = [pane], []
    for column in range(1, columns):
        tops.append(split(tops[-1], "right", columns - column + 1, place))
    for column, top in enumerate(tops):
        rows = (count - column + columns - 1) // columns
        panes.append(top)
        for row in range(1, rows):
            top = split(top, "down", rows - row + 1, place)
            panes.append(top)
    return panes


def start(ids, test=False):
    """Start one session for each card. A limit that the user set for the week holds. Exit code."""
    good, over = batch.choose(ids, batch.statuses(), sessions())
    if good:
        place = ["--cwd", settings.path("repo"), "--env", f"{batch.update.NO_LOOK}=1", "--no-focus"]
        if os.environ.get(settings.VARIABLE):  # a pane gets the variables of the Herdr server, not of this command
            place[-1:-1] = ["--env", f"{settings.VARIABLE}={settings.path('my')}"]
        home = workspace()
        if home:
            new = herdr("tab", "create", "--workspace", home, "--label", good[0], *place)
        else:
            new = herdr("workspace", "create", "--label", WORKSPACE, *place)
        tab, pane = ((new or {}).get("tab") or {}).get("tab_id"), ((new or {}).get("root_pane") or {}).get("pane_id")
        if not tab or not pane:
            batch.say("Herdr made no tab: no session started")
            return 1
        if not home:
            herdr("tab", "rename", tab, good[0])
        for card, pane in zip(good, grid(pane, len(good), place)):
            # The first line of a session is an argument of its start: a line that is sent later can be lost.
            call = ["agent", "start", f"card{card}", "--kind", "claude", "--pane", str(pane), "--", *batch.words(card, test)]
            for attempt in (1, 2):
                done = _run("herdr", *call) if pane else None
                if done and done.returncode == 0:
                    batch.say(f"#{card}: session started")
                    break
                answer = " ".join((done.stdout + done.stderr).split()) if done else "Herdr made no pane"
                batch.say(f"#{card}: the session did not start (try {attempt}): {answer}")
                if not done or '"timeout"' in answer or attempt == 2:  # after a timeout the session can run: no second start
                    break
                time.sleep(RETRY)
        herdr("tab", "focus", tab)
    return batch.over_limit() if over else 0


def settled(session, since, limit, ready):
    """Wait for a session after a line: "ready" when it is quiet and ready() is true, "asks" when it asks
    a question, "gone" when it is closed, "late" after the limit in seconds."""
    while True:
        left = limit - (time.monotonic() - since)
        if left > 0:
            herdr("agent", "wait", session.pane, "--timeout", str(int(left * 1000)))
        now = status(session.pane)
        if now in ("blocked", "gone"):
            return "asks" if now == "blocked" else "gone"
        if now in QUIET and ready():
            return "ready"
        if time.monotonic() - since >= limit:
            return "late"
        time.sleep(batch.POLL)


def shut(session, home=None):
    """Close the pane of a session that is gone, when it is a pane of the workspace of the batches."""
    if session.workspace and session.workspace == (workspace() if home is None else home):
        herdr("pane", "close", session.pane)


def close(cards, found, limit):
    """Send the exit command to the session of each card and wait until its process is gone."""
    home, since = workspace() or "", {}
    for card in cards:
        if herdr("agent", "prompt", found[card].pane, batch.EXIT) is None:
            batch.say(f"#{card}: Herdr did not take the exit command, session left open")
        else:
            since[card] = time.monotonic()
    for card, sent_at in since.items():
        session, forced = found[card], ""
        while alive(session.pid):
            waited = time.monotonic() - sent_at
            read = _run("herdr", "agent", "read", session.pane, "--source", "visible")
            if not forced and read.returncode == 0 and DIALOG.search(read.stdout):
                if waited >= limit:  # the background work of the session is stopped
                    herdr("pane", "send-keys", session.pane, "enter")
                    forced = ", background work stopped"
                else:  # the background work gets time, then the exit command again
                    herdr("pane", "send-keys", session.pane, "esc")
                    time.sleep(DIALOG_PAUSE)
                    herdr("agent", "prompt", session.pane, batch.EXIT)
            elif waited >= limit + EXTRA:
                batch.say(f"#{card}: the session did not exit, look at its pane")
                break
            time.sleep(batch.POLL)
        else:
            batch.say(f"#{card}: session closed{forced}")
            shut(session, home)


def sent(ids):
    """Close the session of each card. A session whose card waits for the user is told first that its application is sent."""
    limit, cards, found = settings.get("computer.loops.batch_wait_seconds"), batch.statuses(), sessions()
    told, closing, since = [], [], {}
    for card in ids:
        if cards.get(card) in batch.OPEN or card not in cards:
            reason = f"is {cards[card]}, the application is not ready" if card in cards else "is not on the board"
            batch.say(f"#{card}: the card {reason}, skipped")
            continue
        session = one(card, found)
        if not session:
            continue
        found[card] = session
        if status(session.pane) not in QUIET:
            batch.say(f"#{card}: the session is not idle, skipped")
        elif cards[card] not in batch.WAITS:
            closing.append(card)
        elif tell(session.pane, batch.SENT):
            told.append(card)
            since[card] = time.monotonic()
        else:
            batch.say(f"#{card}: Herdr did not take the line, session left open")
    for card in told:  # in the order of the cards: the others work while this one is waited for
        end = settled(found[card], since[card], limit, lambda: batch.statuses().get(card) not in batch.WAITS)
        moved = batch.statuses().get(card) not in batch.WAITS
        if end == "ready":
            closing.append(card)
        elif end == "asks":
            batch.say(f"#{card}: the session asks a question, session left open")
        elif end == "gone" and moved:  # the session closed by itself
            batch.say(f"#{card}: session closed")
            shut(found[card])
        elif end == "gone":
            batch.say(f"#{card}: the session is gone and the card is not moved")
        elif moved:
            batch.say(f"#{card}: the session still works after {limit} s, session left open")
        else:
            batch.say(f"#{card}: the card is not moved after {limit} s, session left open")
    close([card for card in ids if card in closing], found, limit)
    return 0


def waiting(ids):
    """Close the idle session of each card that waits for the user. The card is not changed."""
    def parked(card, when=""):
        if batch.statuses().get(card) in batch.WAITS:
            return True
        batch.say(f"#{card}: the card does not wait for the user{when}, skipped")
        return False
    found, first = sessions(), []
    for card in ids:
        if parked(card) and card in found:  # no session: nothing to close
            session = one(card, found)
            if session:
                found[card] = session
                if status(session.pane) in QUIET:
                    first.append(card)
    if not first:
        return 0
    time.sleep(batch.POLL)
    second = []
    for card in first:
        if parked(card, " on the second look"):
            if status(found[card].pane) in QUIET:
                second.append(card)
            else:
                batch.say(f"#{card}: the session is not idle on the second look, skipped")
    close(second, found, settings.get("computer.loops.batch_wait_seconds"))
    return 0


def tidy():
    """One look at the sessions: close those whose card is moved, then the idle ones whose card waits."""
    cards, found = batch.statuses(), sessions()
    moved = [card for card in found if card in cards and cards[card] not in batch.OPEN + batch.WAITS]
    parked = [card for card in found if cards.get(card) in batch.WAITS]
    if moved:
        sent(moved)
    if parked:
        waiting(parked)
    return bool(found)


def loop(cycles=None):
    """The apply loop. It stops at the limit of applications of the week, when the user set one."""
    cycles = settings.get("computer.loops.batch_cycles") if cycles is None else cycles
    most, pause = settings.get("computer.loops.herdr_sessions"), settings.get("computer.loops.herdr_pause_seconds")
    code = 0
    batch.say(f"run started, {cycles} cycles")
    for cycle in range(1, cycles + 1):
        tidy()
        reason = limits.application_stop()
        if reason or batch.free(running=sessions()) <= 0:
            code = batch.over_limit()
            batch.say("The loop stops.")
            break
        # each horizon: the list has the order of the board, and that order is the priority
        ready = [str(task["id"]) for task in board.cli("list", "--status", "todo", "--initiative", "application")]
        batch.say(f"cycle {cycle} of {cycles}: {' '.join(ready[:most]) or 'no card'} to start")
        code = start(ready[:most])
        if code:
            batch.say("The loop stops.")
            break
        if cycle < cycles:
            time.sleep(pause)
    for look in range(1, PASSES + 1):  # a look skips a session that works, so the last sessions get more looks
        if not sessions():
            break
        time.sleep(PASS_PAUSE)
        tidy()
        batch.say(f"closing look {look} of {PASSES} done")
    batch.say("run finished")
    return code


def main(args):
    name, rest = (args[0], args[1:]) if args else ("", [])
    test = name == "start" and rest[:1] == ["test"]
    ids = list(dict.fromkeys(rest[1:] if test else rest))  # a card that is named two times is one card
    usable = {"start": bool(ids), "sent": bool(ids), "waiting": bool(ids), "loop": len(ids) <= 1}
    if not usable.get(name) or not all(word.isascii() and word.isdigit() and int(word) for word in ids):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        try:
            chosen = settings.get("computer.batch.program")
        except settings.SettingsError as error:
            if not str(error).startswith("missing"):
                raise
            chosen = "tmux"
        if chosen != "herdr":
            print("batch_herdr: Herdr is not chosen. To choose it: python3 scripts/settings.py set computer.batch.program herdr",
                  file=sys.stderr)
            return 1
        if name == "start":
            return start(ids, test)
        if name == "sent":
            return sent(ids)
        if name == "waiting":
            return waiting(ids)
        return loop(int(ids[0]) if ids else None)
    except (settings.SettingsError, tracker.TrackerError, batch.BatchError, RuntimeError) as error:  # no count: no new work
        print(f"batch_herdr: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
