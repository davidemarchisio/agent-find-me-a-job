#!/usr/bin/env python3
"""Tests of the batch applications in Herdr (scripts/batch_herdr.py).

Each test works in a copy of the example person, with the real board, tracker and limits.
Two small programs stand in the place of Herdr and of the agent program. They write each call
to a log and keep their state as files in one folder of the test. No test starts Herdr, calls
a model or opens an address.

Run: python3 scripts/test_batch_herdr.py
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import batch  # noqa: E402
import batch_herdr  # noqa: E402
import board  # noqa: E402
import settings  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "person-de")
STEP = "Read the filled form and submit it"

# In the place of Herdr. The session of card 1 is in the pane w5:p3 of the workspace w5.
HERDR = r"""echo "herdr $*" >>"$STUB/log"
case "$1 $2" in
  "workspace list") cat "$STUB/workspaces" ;;
  "workspace create") echo '{"result":{"workspace":{"workspace_id":"w9"},"tab":{"tab_id":"w9:t1"},"root_pane":{"pane_id":"w9:p1"}}}' ;;
  "tab create") echo '{"result":{"tab":{"tab_id":"w1:t2"},"root_pane":{"pane_id":"w1:p1"}}}' ;;
  "pane split") n=$(($(cat "$STUB/n" 2>/dev/null || echo 1) + 1)); echo $n >"$STUB/n"; echo "{\"result\":{\"pane\":{\"pane_id\":\"w:p$n\"}}}" ;;
  "agent list") echo '{"result":{"agents":[{"pane_id":"w5:p3","workspace_id":"w5","agent_session":{"value":"sid-1"}}]}}' ;;
  "agent get") [ -e "$STUB/gone" ] && exit 1; echo "{\"result\":{\"agent\":{\"agent_status\":\"$(cat "$STUB/status")\"}}}" ;;
  "agent prompt")
    case "$4" in
      "The application is sent.") "$PYTHON" -B "$SCRIPTS/board.py" move 1 applied >/dev/null ;;
      /exit) kill "$(cat "$STUB/pid")"; touch "$STUB/gone" ;;
    esac ;;
  "agent read") echo "" ;;
esac
exit 0
"""
AGENTS = 'cat "$STUB/agents"\n'
TOLD = '"$PYTHON" -B "$SCRIPTS/board.py" move 1 applied >/dev/null'  # what the session does when it is told
CASE = 'case "$1 $2" in'


@unittest.skipUnless(shutil.which("node") and shutil.which("bash"), "needs each of: node, bash")
def clock(sleep):
    """The time of the herdr tool with another sleep. Only the name in that file is replaced: the module
    subprocess waits with time.sleep too, and more often on a computer with much work."""
    return mock.patch.object(batch_herdr, "time", types.SimpleNamespace(monotonic=time.monotonic, sleep=sleep))


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.my, self.stub = os.path.join(self.top, "my"), os.path.join(self.top, "stub")
        shutil.copytree(EXAMPLE, self.my)
        os.mkdir(self.stub)
        patches = [mock.patch.dict(os.environ, {settings.VARIABLE: self.my, "STUB": self.stub, "PYTHON": sys.executable,
                                                "SCRIPTS": os.path.join(ROOT, "scripts")}),
                   mock.patch.object(batch, "POLL", 0)]
        patches += [mock.patch.object(batch_herdr, name, 0) for name in ("RETRY", "DIALOG_PAUSE", "PASS_PAUSE")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        settings.set("computer.tools.node", shutil.which("node"))
        settings.set("computer.batch.program", "herdr")
        settings.set("computer.models.default", "a-model")
        settings.set("computer.loops.batch_wait_seconds", 5)
        self.program("herdr", HERDR)
        self.program("claude", AGENTS)
        self.state(workspaces='{"result":{"workspaces":[]}}', status="idle", agents="[]", log="")

    def program(self, name, text):
        path = os.path.join(self.top, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"#!{shutil.which('bash')}\n{text}")
        os.chmod(path, 0o755)
        settings.set(f"computer.tools.{name}", path)

    def state(self, **files):
        for name, text in files.items():
            with open(os.path.join(self.stub, name), "w", encoding="utf-8") as f:
                f.write(text)

    def log(self, start="herdr "):
        with open(os.path.join(self.stub, "log"), encoding="utf-8") as f:
            return [line for line in f.read().splitlines() if line.startswith(start)]

    def cards(self, count):
        for number in range(count):
            board.cli("add", f"Beispiel {number} AG application: Lagerleiter (German) 80%",
                      "--initiative", "application", "--when", "now")

    def session(self, status="blocked"):
        """Card 1 with the given status, and its session: a process that the exit command of the test ends."""
        self.cards(1)
        if status == "blocked":
            board.cli("block", "1", STEP)
        elif status != "todo":
            board.cli("move", "1", status)
        # detached, so that the process is gone from the table when it is ended
        pid = int(subprocess.check_output(["bash", "-c", "sleep 60 >/dev/null 2>&1 & echo $!"], text=True))
        self.addCleanup(subprocess.run, ["kill", str(pid)], stderr=subprocess.DEVNULL)
        self.state(pid=str(pid), agents=json.dumps([{"name": "1", "pid": pid, "sessionId": "sid-1"}]))
        return pid

    def call(self, function, *args, pause=None):
        """The exit code of a command. Its printed text is in self.out. With pause: each wait of the command
        calls it and takes no time. A wait of a thread that another test left behind does not count."""
        def wait(seconds):
            if threading.current_thread() is threading.main_thread():
                pause()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            with clock(wait) if pause else contextlib.nullcontext():
                code = function(*args)
        self.out = out.getvalue()
        return code


class StartTest(Case):
    def test_start_makes_the_workspace_and_one_session_for_each_card(self):
        self.cards(3)
        self.assertEqual(self.call(batch_herdr.start, ["1", "2", "3"]), 0)
        log = self.log()
        self.assertIn(f"herdr workspace create --label apply --cwd {ROOT} --env {batch.update.NO_LOOK}=1 "
                      f"--env {settings.VARIABLE}={self.my} --no-focus", log)
        self.assertIn("herdr tab rename w9:t1 1", log)
        self.assertEqual(len(self.log("herdr pane split")), 2)
        self.assertIn("herdr agent start card1 --kind claude --pane w9:p1 -- -n 1 --model a-model --permission-mode auto /apply 1", log)
        self.assertIn("herdr agent start card3 --kind claude --pane w:p2 -- -n 3 --model a-model --permission-mode auto /apply 3", log)
        self.assertEqual(self.log("herdr agent prompt"), [])
        self.assertEqual(log[-1], "herdr tab focus w9:t1")
        self.assertIn("#2: session started", self.out)

    def test_start_lays_out_five_panes_as_an_even_grid(self):
        # 5 cards: 3 columns of the same width (1/3, then 1/2 of the rest), then the first two columns in two rows
        self.cards(5)
        self.assertEqual(self.call(batch_herdr.start, ["1", "2", "3", "4", "5"]), 0)
        self.assertEqual([line.split(" --cwd")[0] for line in self.log("herdr pane split")],
                         ["herdr pane split w9:p1 --direction right --ratio 0.333333",
                          "herdr pane split w:p2 --direction right --ratio 0.5",
                          "herdr pane split w9:p1 --direction down --ratio 0.5",
                          "herdr pane split w:p2 --direction down --ratio 0.5"])
        self.assertEqual([line.split()[7] for line in self.log("herdr agent start")], ["w9:p1", "w:p4", "w:p2", "w:p5", "w:p3"])

    def refuse(self, code):
        """Herdr refuses each start of the session of card 1 with this code."""
        self.program("herdr", HERDR.replace(CASE, 'case "$1 $2 $3" in\n  "agent start card1") echo \'{"error":{"code":"%s"}}\'; '
                                                  'exit 1 ;;\nesac\n%s' % (code, CASE), 1))

    def test_a_failed_start_is_tried_again_and_the_next_card_starts(self):
        self.cards(2)
        self.refuse("not_ready")
        self.assertEqual(self.call(batch_herdr.start, ["1", "2"]), 0)
        self.assertEqual(len(self.log("herdr agent start card1")), 2)
        self.assertEqual(len(self.log("herdr agent start card2")), 1)
        with open(os.path.join(self.my, "logs", batch.LOG), encoding="utf-8") as f:
            lines = [line for line in f.read().splitlines() if "did not start" in line]
        self.assertEqual(len(lines), 2)
        self.assertIn('#1: the session did not start (try 2): {"error":{"code":"not_ready"}}', lines[1])

    def test_a_start_that_ran_into_a_timeout_is_not_tried_again(self):
        self.cards(2)
        self.refuse("timeout")
        self.assertEqual(self.call(batch_herdr.start, ["1", "2"]), 0)
        self.assertEqual(len(self.log("herdr agent start card1")), 1)
        self.assertEqual(len(self.log("herdr agent start card2")), 1)

    def test_a_pane_that_herdr_did_not_make_gets_no_session_and_the_other_cards_start(self):
        self.cards(3)
        self.program("herdr", HERDR.replace(CASE, 'case "$1 $2" in\n  "pane split") exit 1 ;;\nesac\n' + CASE, 1))
        self.assertEqual(self.call(batch_herdr.start, ["1", "2", "3"]), 0)
        self.assertEqual([line.split()[3] for line in self.log("herdr agent start")], ["card1"])
        self.assertIn("#2: the session did not start (try 1): Herdr made no pane", self.out)

    def test_with_no_limit_in_the_profile_each_card_starts_also_after_many_applications(self):
        self.assertIsNone(batch.limits.applications_limit())  # the example person set no limit
        for number in range(6):  # six applications of this week
            with contextlib.redirect_stdout(io.StringIO()):
                batch.tracker.main(["add", "--company", f"Beispiel {number} AG", "--role", "Lagerleiter",
                                    "--stage", batch.tracker.NOT_SENT])
        self.cards(2)
        self.assertEqual(self.call(batch_herdr.start, ["1", "2"]), 0)
        self.assertEqual([line.split()[3] for line in self.log("herdr agent start")], ["card1", "card2"])
        self.assertNotIn("limit of applications", self.out)

    def test_a_start_over_the_limit_that_the_user_set_gives_exit_3(self):
        self.cards(2)
        settings.set("profile.limits.applications_week", 1)
        self.assertEqual(self.call(batch_herdr.start, ["1", "2"]), batch.limits.STOP)
        self.assertEqual([line.split()[3] for line in self.log("herdr agent start")], ["card1"])

    def test_start_uses_the_workspace_that_is_there(self):
        self.cards(1)
        self.state(workspaces='{"result":{"workspaces":[{"workspace_id":"w1","label":"apply"}]}}')
        self.assertEqual(self.call(batch_herdr.start, ["1"]), 0)
        self.assertEqual(self.log("herdr workspace create"), [])
        self.assertIn("herdr agent start card1 --kind claude --pane w1:p1 -- -n 1 --model a-model --permission-mode auto /apply 1", self.log())


class SentTest(Case):
    def test_sent_tells_the_session_and_closes_it_with_no_other_line(self):
        self.session()
        self.assertEqual(self.call(batch_herdr.sent, ["1"]), 0)
        self.assertIn("#1: session closed", self.out)
        self.assertEqual(self.log("herdr agent prompt"), [f"herdr agent prompt w5:p3 {batch.SENT}",
                                                          f"herdr agent prompt w5:p3 {batch.EXIT}"])
        self.assertEqual(self.log("herdr pane close"), [])  # not in the workspace of the batches: the pane stays
        self.assertEqual(batch.statuses()["1"], "applied")

    def test_sent_closes_a_pane_of_the_workspace_of_the_batches(self):
        self.session()
        self.state(workspaces='{"result":{"workspaces":[{"workspace_id":"w5","label":"apply"}]}}')
        self.call(batch_herdr.sent, ["1"])
        self.assertIn("#1: session closed", self.out)
        self.assertEqual(self.log()[-1], "herdr pane close w5:p3")

    def test_sent_stops_the_wait_when_the_session_is_gone(self):
        self.session()
        self.program("herdr", HERDR.replace(TOLD, 'touch "$STUB/gone"'))
        settings.set("computer.loops.batch_wait_seconds", 600)
        self.assertEqual(self.call(batch_herdr.main, ["sent", "1", "1"]), 0)
        self.assertIn("#1: the session is gone and the card is not moved", self.out)
        self.assertEqual(len(self.log("herdr agent prompt")), 1)

    def test_sent_closes_the_pane_of_a_session_that_moved_its_card_and_left(self):
        self.session()
        self.state(workspaces='{"result":{"workspaces":[{"workspace_id":"w5","label":"apply"}]}}')
        self.program("herdr", HERDR.replace(TOLD, TOLD + '; touch "$STUB/gone"'))
        self.call(batch_herdr.sent, ["1"])
        self.assertIn("#1: session closed", self.out)
        self.assertEqual(self.log("herdr agent prompt"), [f"herdr agent prompt w5:p3 {batch.SENT}"])
        self.assertEqual(self.log("herdr pane close"), ["herdr pane close w5:p3"])

    def test_sent_skips_a_card_that_is_not_ready(self):
        self.session("todo")
        self.call(batch_herdr.sent, ["1", "9"])
        self.assertIn("#1: the card is todo, the application is not ready, skipped", self.out)
        self.assertIn("#9: the card is not on the board, skipped", self.out)
        self.assertEqual(self.log("herdr agent prompt"), [])

    def test_sent_skips_a_session_that_is_not_in_herdr(self):
        self.session()
        self.state(agents=json.dumps([{"name": "1", "pid": 1, "sessionId": "another"}]))
        self.call(batch_herdr.sent, ["1"])
        self.assertIn("#1: the session is not in a pane of Herdr, skipped", self.out)

    def test_sent_leaves_a_session_that_asks_a_question(self):
        self.session()
        self.program("herdr", HERDR.replace(TOLD, 'echo blocked >"$STUB/status"'))
        self.call(batch_herdr.sent, ["1"])
        self.assertIn("#1: the session asks a question, session left open", self.out)
        self.assertEqual(len(self.log("herdr agent prompt")), 1)


class WaitingTest(Case):
    def test_waiting_closes_the_session_with_one_line_and_leaves_the_card(self):
        self.session()
        self.state(workspaces='{"result":{"workspaces":[{"workspace_id":"w5","label":"apply"}]}}')
        self.assertEqual(self.call(batch_herdr.waiting, ["1"]), 0)
        self.assertIn("#1: session closed", self.out)
        self.assertEqual(self.log("herdr agent prompt"), [f"herdr agent prompt w5:p3 {batch.EXIT}"])  # no line before it
        self.assertEqual(self.log()[-1], "herdr pane close w5:p3")
        self.assertEqual(batch.statuses()["1"], "blocked")

    def test_waiting_leaves_a_pane_of_another_workspace(self):
        self.session()
        self.call(batch_herdr.waiting, ["1"])
        self.assertIn("#1: session closed", self.out)
        self.assertEqual(self.log("herdr pane close"), [])

    def test_waiting_skips_a_card_that_does_not_wait(self):
        self.session("doing")
        self.call(batch_herdr.waiting, ["1"])
        self.assertIn("#1: the card does not wait for the user, skipped", self.out)
        self.assertEqual(self.log("herdr agent prompt"), [])

    def test_waiting_skips_a_session_that_works_on_the_second_look(self):
        self.session()
        self.call(batch_herdr.waiting, ["1"], pause=lambda: self.state(status="working"))
        self.assertIn("#1: the session is not idle on the second look, skipped", self.out)
        self.assertEqual(self.log("herdr agent prompt"), [])

    def test_waiting_skips_a_card_that_moved_before_the_second_look(self):
        self.session()
        self.call(batch_herdr.waiting, ["1"], pause=lambda: board.cli("move", "1", "applied"))
        self.assertIn("#1: the card does not wait for the user on the second look, skipped", self.out)
        self.assertEqual(self.log("herdr agent prompt"), [])

    def test_waiting_leaves_the_session_when_herdr_does_not_take_the_exit_command(self):
        pid = self.session()
        self.program("herdr", HERDR.replace(CASE, 'case "$1 $2" in\n  "agent prompt") exit 1 ;;\nesac\n' + CASE, 1))
        self.call(batch_herdr.waiting, ["1"])
        self.assertIn("#1: Herdr did not take the exit command, session left open", self.out)
        self.assertTrue(batch_herdr.alive(pid))
        self.assertEqual(self.log("herdr pane close"), [])


class LoopTest(Case):
    def test_the_loop_writes_each_cycle_with_its_cards_and_stops_at_a_limit_that_the_user_set(self):
        self.cards(3)
        settings.set("computer.loops.herdr_sessions", 2)

        def pause():  # the two sessions claim their cards; one of them is seen from now on
            if batch.statuses()["1"] == "todo":
                board.cli("claim", "1")
                board.cli("claim", "2")
                board.cli("move", "3", "done")
                self.state(agents=json.dumps([{"name": "1", "pid": os.getpid(), "sessionId": "sid-1"}]), status="working")
        self.assertEqual(self.call(batch_herdr.loop, 2, pause=pause), 0)
        self.assertEqual([line.split()[3] for line in self.log("herdr agent start")], ["card1", "card2"])
        with open(os.path.join(self.my, "logs", batch.LOG), encoding="utf-8") as f:
            log = [line.split(" ", 1)[1] for line in f.read().splitlines()]
        self.assertRegex(self.log_line(0), r"^[0-9T:-]{19} run started, 2 cycles$")
        self.assertIn("cycle 1 of 2: 1 2 to start", log)
        self.assertIn("cycle 2 of 2: no card to start", log)
        self.assertEqual(log[-4:], ["closing look 1 of 3 done", "closing look 2 of 3 done", "closing look 3 of 3 done",
                                    "run finished"])
        self.assertEqual(self.log("herdr agent prompt"), [])  # a session that works is left alone
        # A limit that the user set: one session runs with no row in the tracker, so a week of one application is full.
        settings.set("profile.limits.applications_week", 1)
        self.cards(1)
        self.assertEqual(self.call(batch_herdr.loop, 2, pause=pause), batch.limits.STOP)
        self.assertIn("The loop stops.", self.out)
        self.assertNotIn("cycle 2 of 2", self.out)
        self.assertEqual(len(self.log("herdr agent start")), 2)

    def test_the_loop_of_herdr_takes_nine_cards_of_each_horizon_and_waits_ten_minutes(self):
        self.assertEqual(settings.get("computer.loops.herdr_sessions"), 9)
        self.assertEqual(settings.get("computer.loops.herdr_pause_seconds"), 600)
        self.assertEqual(settings.get("computer.loops.batch_sessions"), 5)  # the loop of tmux keeps its sizes
        for number, when in enumerate(["later", "next", "now"] * 4):  # 12 cards, in the order of the board
            board.cli("add", f"Beispiel {number} AG application: Lagerleiter (German) 80%",
                      "--initiative", "application", "--when", when)
        waits = []
        with clock(waits.append):
            self.assertEqual(self.call(batch_herdr.loop, 2), 0)
        self.assertEqual([line.split()[3] for line in self.log("herdr agent start")][:9], [f"card{n}" for n in range(1, 10)])
        self.assertEqual(waits[0], 600)

    def log_line(self, number):
        with open(os.path.join(self.my, "logs", batch.LOG), encoding="utf-8") as f:
            return f.read().splitlines()[number]


class ChoiceTest(Case):
    def test_the_tool_runs_only_after_the_user_chose_herdr(self):
        self.cards(1)
        for value in ("tmux", None):
            settings.set("computer.batch.program", value) if value else self.forget()
            self.assertEqual(self.call(batch_herdr.main, ["start", "1"]), 1)
            self.assertIn("Herdr is not chosen", self.out)
        self.assertEqual(self.log(), [])
        with self.assertRaises(settings.SettingsError):
            settings.set("computer.batch.program", "screen")
        for args in ([], ["start"], ["waiting"], ["sent", "one"], ["loop", "1", "2"], ["close", "1"]):
            self.assertEqual(self.call(batch_herdr.main, args), 2, args)

    def forget(self):
        path = os.path.join(self.my, "computer.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        del data["batch"]["program"]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_the_tool_names_no_fixed_folder_and_no_tool_of_one_person(self):
        with open(os.path.join(ROOT, "scripts", "batch_herdr.py"), encoding="utf-8") as f:
            text = f.read()
        for word in ("~/", "/" + "home/", "projects/", ".local", ".cache", "memory tool"):
            self.assertNotIn(word, text.lower(), word)
        self.assertIn('settings.path("repo")', text)


if __name__ == "__main__":
    unittest.main()
