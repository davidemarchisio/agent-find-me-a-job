#!/usr/bin/env python3
"""Tests of the batch applications (scripts/batch.py).

Each test works in a copy of the example person, with the real board, tracker and limits.
The first class has a table in the place of tmux. The second class runs a batch of two job
cards in a real tmux server of its own, under the write test (scripts/writes.py): a program
stands in the place of the agent program. It does what a session of the application command
does with the word test, except the documents and the browser: it opens the local test form,
writes the card and waits. No test calls a model and no test opens another address.

Run: python3 scripts/test_batch.py
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import batch  # noqa: E402
import board  # noqa: E402
import settings  # noqa: E402
import tracker  # noqa: E402
import writes  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "person-de")
TMUX = batch.tmux  # the real one


class Tmux:
    """In the place of tmux: the panes and the keys that they got. A session does what it is told at once."""

    def __init__(self):
        self.panes, self.made, self.typed = {}, [], []

    def __call__(self, *args):
        if args[0] == "has-session":
            return "" if self.made else None
        if args[0] in ("new-session", "new-window", "split-window"):
            self.made.append(args)
            return f"%{len(self.made)}\n"
        if args[0] == "set-option":
            self.panes[args[3]] = args[5]
        if args[0] == "list-panes":
            return "".join(f"{pane} {card}\n" for pane, card in self.panes.items())
        if args[0] == "capture-pane":
            return "a session that waits"
        if args[0] == "send-keys" and args[3] == "-l":
            self.typed.append((self.panes[args[2]], args[4]))
            if args[4] == batch.SENT:
                board.cli("move", self.panes[args[2]], "applied")
            if args[4] == batch.EXIT:
                del self.panes[args[2]]
        return ""


@contextlib.contextmanager
def no_pause():
    """The pauses of the batch tool, with no wait. Only the name in that file is replaced: the module subprocess
    waits with time.sleep too, and more often on a computer with much work."""
    with mock.patch.object(batch, "time", types.SimpleNamespace(monotonic=time.monotonic, sleep=mock.Mock())) as clock:
        yield clock.sleep


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.my = os.path.join(self.top, "my")
        shutil.copytree(EXAMPLE, self.my)
        for patch in (mock.patch.dict(os.environ, {settings.VARIABLE: self.my}), mock.patch.object(batch, "POLL", 0)):
            patch.start()
            self.addCleanup(patch.stop)
        if shutil.which("node"):
            settings.set("computer.tools.node", shutil.which("node"))

    def cards(self, count):
        for number in range(count):
            board.cli("add", f"Beispiel {number} AG application: Lagerleiter (German) 80%",
                      "--initiative", "application", "--when", "now")

    def call(self, function, *args):
        """The exit code of a command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = function(*args)
        self.out = out.getvalue()
        return code


@unittest.skipUnless(shutil.which("node"), "needs node")
class BatchTest(Case):
    def setUp(self):
        super().setUp()
        self.tmux = Tmux()
        patch = mock.patch.object(batch, "tmux", self.tmux)
        patch.start()
        self.addCleanup(patch.stop)

    def row(self, company):
        with contextlib.redirect_stdout(io.StringIO()):
            tracker.main(["add", "--company", company, "--role", "Lagerleiter", "--stage", tracker.NOT_SENT])

    def test_with_no_limit_in_the_profile_the_loop_starts_each_card_also_after_many_applications(self):
        self.assertIsNone(batch.limits.applications_limit())  # the example person set no limit
        for number in range(6):
            self.row(f"Beispiel {number} AG")  # six applications of this week
        self.cards(3)
        with no_pause():
            self.assertEqual(self.call(batch.loop, 2), 0)
        self.assertEqual(sorted(self.tmux.panes.values()), ["1", "2", "3"])
        self.assertNotIn("limit of applications", self.out)
        self.assertNotIn("The loop stops.", self.out)
        self.assertEqual(batch.free(), batch.math.inf)

    def test_the_loop_stops_at_the_limit_of_the_week_that_the_user_set(self):
        settings.set("profile.limits.applications_week", 2)
        self.row("Beispiel Logistik AG")  # one application of this week
        self.cards(3)
        with no_pause() as pause:
            self.assertEqual(self.call(batch.loop, 3), batch.limits.STOP)
        pause.assert_not_called()  # no second cycle
        self.assertEqual(list(self.tmux.panes.values()), ["1"])
        self.assertIn("#2: not started, the limit of applications of this week is reached", self.out)
        self.assertIn("The loop stops.", self.out)
        with open(os.path.join(self.my, "logs", batch.LOG), encoding="utf-8") as f:
            self.assertIn("The loop stops.", f.read())

    def test_a_full_week_of_a_limit_of_the_user_starts_no_session(self):
        settings.set("profile.limits.applications_week", 1)
        self.row("Beispiel Logistik AG")
        self.cards(1)
        self.assertEqual(self.call(batch.loop, 2), batch.limits.STOP)
        self.assertEqual(self.tmux.made, [])
        self.assertIn("The limit of applications is reached: 1 of 1", self.out)
        self.assertEqual(self.call(batch.start, ["1"]), batch.limits.STOP)
        self.assertEqual(self.tmux.made, [])

    def test_a_session_with_no_row_counts_as_one_application(self):
        settings.set("profile.limits.applications_week", 2)
        self.cards(3)
        self.assertEqual(self.call(batch.start, ["1", "2"]), 0)
        self.assertEqual(self.call(batch.start, ["3"]), batch.limits.STOP)
        self.assertEqual(sorted(self.tmux.panes.values()), ["1", "2"])
        self.assertEqual(self.call(batch.loop, 1), batch.limits.STOP)  # the tracker is empty, and the week is full
        self.assertEqual(len(self.tmux.made), 2)

    def test_the_loop_runs_its_cycles_with_the_sizes_of_the_computer_file(self):
        settings.set("computer.loops.batch_sessions", 1)
        settings.set("computer.loops.batch_cycles", 2)
        settings.set("computer.loops.batch_pause_seconds", 7)
        self.cards(3)
        with no_pause() as pause:
            self.assertEqual(self.call(batch.loop), 0)
        pause.assert_called_once_with(7)
        self.assertEqual(list(self.tmux.panes.values()), ["1"])  # the card of a session that runs is not started again
        board.cli("claim", "1")
        self.assertEqual(self.call(batch.loop, 1), 0)
        self.assertEqual(list(self.tmux.panes.values()), ["1", "2"])

    def test_the_loop_closes_a_moved_card_and_leaves_a_card_that_waits(self):
        self.cards(2)
        self.call(batch.start, ["1", "2"])
        board.cli("block", "1", "Read the filled form and submit it")
        board.cli("move", "2", "applied")
        self.assertEqual(self.call(batch.loop, 1), 0)
        self.assertEqual(self.tmux.typed, [("2", batch.EXIT)])
        self.assertEqual(list(self.tmux.panes.values()), ["1"])
        self.assertIn("#2: session closed", self.out)

    def test_sent_tells_the_session_and_closes_it_after_the_card_is_moved(self):
        self.cards(3)
        self.call(batch.start, ["1", "2"])
        board.cli("block", "1", "Read the filled form and submit it")
        self.assertEqual(self.call(batch.sent, ["1", "2", "3"]), 0)
        self.assertEqual(self.tmux.typed, [("1", batch.SENT), ("1", batch.EXIT)])
        self.assertIn("#1: session closed", self.out)
        self.assertIn("#2: the card is todo, the application is not ready, skipped", self.out)
        self.assertIn("#3: no session in tmux, skipped", self.out)
        self.assertEqual(batch.statuses()["1"], "applied")

    def test_a_card_that_is_not_moved_keeps_its_session(self):
        settings.set("computer.loops.batch_wait_seconds", 0)
        self.cards(1)
        self.call(batch.start, ["1"])
        board.cli("block", "1", "Read the filled form and submit it")
        with mock.patch.object(batch, "SENT", "a line that the session does not know"):
            self.call(batch.sent, ["1"])
        self.assertIn("#1: the card is not moved after 0 s, session left open", self.out)
        self.assertEqual(list(self.tmux.panes.values()), ["1"])

    def test_start_skips_a_card_that_is_not_open_and_a_card_with_a_session(self):
        self.cards(2)
        board.cli("done", "2")
        self.assertEqual(self.call(batch.start, ["1"]), 0)
        self.assertEqual(self.call(batch.start, ["1", "2", "9"]), 0)
        self.assertEqual(len(self.tmux.made), 1)
        for line in ("#1: a session runs already, skipped", "#2: the card is done, skipped",
                     "#9: the card is not on the board, skipped"):
            self.assertIn(line, self.out)

    def test_the_command_of_a_session_comes_from_the_settings(self):
        settings.set("computer.models.default", "a-model")
        settings.set("computer.tools.claude", "an agent program")
        self.assertEqual(batch.command("7"), f"env {batch.update.NO_LOOK}=1 {settings.VARIABLE}={self.my} 'an agent program' -n 7 "
                                             "--model a-model --permission-mode auto '/apply 7'")
        self.assertTrue(batch.command("7", test=True).endswith("'/apply 7 test'"))

    def test_the_sessions_of_one_start_share_a_window_of_the_one_tmux_session(self):
        self.cards(4)
        self.call(batch.start, ["1", "2", "3"])
        self.call(batch.start, ["4"])
        self.assertEqual([args[0] for args in self.tmux.made], ["new-session", "split-window", "split-window", "new-window"])
        self.assertEqual({args[args.index("-c") + 1] for args in self.tmux.made}, {ROOT})  # a session works in this folder
        self.assertIn(f"tmux attach -t {batch.SESSION}", self.out)

    def test_a_session_runs_in_the_automatic_permission_mode_until_the_user_sets_ask(self):
        self.assertIn(" --permission-mode auto ", batch.command("7"))  # no value: a batch has no user at its screen
        with self.assertRaises(settings.SettingsError):
            settings.set("computer.batch.permissions", "yes")
        settings.set("computer.batch.permissions", "ask")
        self.assertNotIn("--permission-mode", batch.command("7"))
        settings.set("computer.batch.permissions", "auto")
        self.assertIn(" --permission-mode auto ", batch.command("7"))

    def test_a_session_submits_with_the_application_command_and_nothing_starts_the_command_for_left_forms(self):
        folder = os.path.join(ROOT, ".claude", "commands")
        for name in ("setup.md", os.path.join("..", "setup-text.md"), "apply.md"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn("apply-submit", text, name)  # only the user starts the command for the forms that were left open
        self.assertIn("It submits the form itself", text)  # the application command, which each session runs
        with open(os.path.join(folder, "apply-submit.md"), encoding="utf-8") as f:
            self.assertIn("yes, submit", f.read())
        self.assertNotIn("apply-submit", batch.command("7"))
        self.assertIn("/apply 7", batch.command("7"))
        self.assertIn("it fills the form of the employer,\nsubmits it and moves its card", batch.__doc__)

    def test_a_card_that_is_named_two_times_gets_one_session(self):
        self.cards(1)
        self.assertEqual(self.call(batch.main, ["start", "1", "1"]), 0)
        self.assertEqual(len(self.tmux.made), 1)
        board.cli("block", "1", "Read the filled form and submit it")
        self.assertEqual(self.call(batch.main, ["sent", "1", "1"]), 0)
        self.assertEqual(self.tmux.typed, [("1", batch.SENT), ("1", batch.EXIT)])

    def test_a_session_that_is_gone_after_its_card_moved_is_closed_with_no_wait(self):
        self.cards(1)
        self.call(batch.start, ["1"])
        board.cli("block", "1", "Read the filled form and submit it")
        real = self.tmux.__call__

        def tmux(*args):  # the session moves its card and exits by itself
            if args[0] in ("capture-pane", "send-keys") and args[2 + (args[0] == "capture-pane")] not in self.tmux.panes:
                return None  # as tmux answers for a pane that is gone
            got = real(*args)
            if args[0] == "send-keys" and args[-1] == batch.SENT:
                del self.tmux.panes[args[2]]
            return got
        with mock.patch.object(batch, "tmux", tmux), no_pause() as pause:
            self.call(batch.sent, ["1"])
        self.assertIn("#1: session closed", self.out)
        self.assertNotIn("not moved", self.out)
        self.assertLess(pause.call_count, 5)

    def test_a_wrong_call_prints_the_usage(self):
        for args in ([], ["start"], ["start", "test"], ["sent"], ["start", "one"], ["loop", "1", "2"], ["loop", "0"],
                     ["submit", "1"], ["start", "\u0661"]):
            self.assertEqual(self.call(batch.main, args), 2, args)
        self.assertEqual(self.tmux.made, [])

    def test_no_tmux_is_one_line_and_exit_1(self):
        self.cards(1)
        settings.set("computer.tools.tmux", os.path.join(self.top, "no-such-program"))
        with mock.patch.object(batch, "tmux", TMUX):
            self.assertEqual(self.call(batch.main, ["start", "1"]), 1)
        self.assertIn("batch: tmux does not run", self.out)
        self.assertNotIn(self.top, self.out)


# In the place of the agent program: one session of the application command with the word test.
AGENT = """
import os, subprocess, sys, urllib.request
scripts, card = os.environ["SCRIPTS"], sys.argv[-1].split()[1]
assert sys.argv[-1] == f"/apply {card} test", sys.argv

def tool(name, *args):
    subprocess.run([sys.executable, "-B", os.path.join(scripts, name), *args], check=True, stdout=subprocess.DEVNULL)

tool("board.py", "claim", card)
page = subprocess.Popen([sys.executable, "-B", os.path.join(scripts, "apply_form.py"), "page"],
                        stdout=subprocess.PIPE, text=True)
address = page.stdout.readline().strip()
assert b"<form" in urllib.request.urlopen(address).read()
tool("board.py", "note", card, "The test form is filled and not submitted.")
with open(os.path.join(os.environ["FORMS"], card), "w") as f:  # before the block: the batch reads it as soon as each card is blocked
    f.write(address)
tool("board.py", "block", card, "Read the filled form and submit it")
for line in sys.stdin:
    if line.strip() == "The application is sent.":
        tool("board.py", "move", card, "applied")
    if line.strip() == "/exit":
        break
page.terminate()
"""

# One batch: start two sessions, wait for the two forms, read their counts, say that they are sent, close.
BATCH = """
import json, os, sys, time, urllib.request
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import batch
code = [batch.main(["start", "test", "1", "2"])]
end = time.monotonic() + 60
while list(batch.statuses().values()) != ["blocked", "blocked"] and time.monotonic() < end:
    time.sleep(0.5)
forms = {}
for card in os.listdir(os.environ["FORMS"]):
    with open(os.path.join(os.environ["FORMS"], card)) as f:
        forms[card] = json.load(urllib.request.urlopen(f.read() + "state"))["submissions"]
panes = len(batch.panes())
code.append(batch.main(["sent", "1", "2"]))
batch.tmux("kill-server")
with open(os.environ["RESULT"], "w") as f:
    json.dump({"codes": code, "forms": forms, "panes": panes, "statuses": batch.statuses()}, f)
"""


@unittest.skipUnless(shutil.which("node") and shutil.which("tmux"), "needs each of: node, tmux")
class RealTmuxTest(Case):
    def test_a_batch_of_two_cards_runs_to_two_stopped_forms_and_writes_only_in_the_personal_folder(self):
        agent = os.path.join(self.top, "agent")
        with open(agent, "w", encoding="utf-8") as f:
            f.write(f"#!{sys.executable}{AGENT}")
        os.chmod(agent, 0o755)
        settings.set("computer.tools.claude", agent)
        settings.set("computer.loops.batch_wait_seconds", 30)
        self.cards(2)
        # A tmux server of this test only: not the one of the user, and its socket is in no watched folder.
        env = {"TMUX": "", "TMUX_TMPDIR": self.top, "FORMS": os.path.join(self.top, "forms"),
               "RESULT": os.path.join(self.top, "result.json"), "SCRIPTS": os.path.join(ROOT, "scripts")}
        os.mkdir(env["FORMS"])
        self.addCleanup(subprocess.run, ["tmux", "kill-server"], env={**os.environ, **env}, capture_output=True)
        code, found = writes.run([sys.executable, "-B", "-c", BATCH, env["SCRIPTS"]], self.my, env=env)
        self.assertEqual(code, 0)
        with open(env["RESULT"], encoding="utf-8") as f:
            result = json.load(f)
        self.assertEqual(result["codes"], [0, 0])
        self.assertEqual(result["panes"], 2)
        self.assertEqual(result["forms"], {"1": 0, "2": 0})  # two forms are open, and none was submitted
        self.assertEqual(result["statuses"], {"1": "applied", "2": "applied"})
        # The log and each other write of the batch and of its sessions: in the personal folder only.
        self.assertEqual([(root, path) for root, path in found if root != "my"], [])
        self.assertIn(("my", "logs/" + batch.LOG), found)
        with open(os.path.join(self.my, "logs", batch.LOG), encoding="utf-8") as f:
            log = f.read()
        for line in ("#1: session started", "#2: session started", "#1: session closed", "#2: session closed"):
            self.assertIn(line, log)

if __name__ == "__main__":
    unittest.main()
