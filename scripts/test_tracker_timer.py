#!/usr/bin/env python3
"""Tests of the scheduled tracker update: scripts/tracker_timer.py.

No test starts a timer, calls a model or reads a mail: the home folder and the personal
folder are temporary, and a stand-in takes each command of systemd and each model call.
Run: python3 scripts/test_tracker_timer.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import tracker  # noqa: E402
import tracker_timer  # noqa: E402

MODULE = os.path.join(ROOT, "scripts", "tracker_timer.py")
COMMAND = os.path.join(ROOT, ".claude", "commands", "setup-timer.md")
WRITE_TOOL = "mcp__claude_ai_Gmail__create_draft"  # a tool of the mail connection that writes
FIRST = {"subtype": "init", "tools": ["ToolSearch", *tracker_timer.READ, WRITE_TOOL, "mcp__other__tool"],
         "mcp_servers": [{"name": "claude.ai Gmail"}, {"name": "claude.ai Google Calendar"}, {"name": "other"},
                         {"name": "plugin:one:two"}]}
FINDINGS = json.dumps({"updates": [], "unclear": []})


class Commands:
    """Stands for subprocess.run: it keeps each command and gives the planted exit code."""

    def __init__(self, fail=()):
        self.seen, self.fail = [], fail

    def __call__(self, command, **options):
        self.seen.append(command)
        code = 1 if any(word in command for word in self.fail) else 0
        return subprocess.CompletedProcess(command, code, stdout="", stderr="")


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home, self.my = os.path.join(folder.name, "home"), os.path.join(folder.name, "my")
        os.makedirs(self.home)
        os.makedirs(self.my)
        patch = mock.patch.dict(os.environ, {"HOME": self.home, settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        # the model program and systemd are found on each test computer
        which = mock.patch.object(tracker_timer.shutil, "which", lambda program: os.path.join(self.home, program))
        which.start()
        self.addCleanup(which.stop)
        system = mock.patch.object(tracker_timer.sys, "platform", "linux")  # the tests run on each system
        system.start()
        self.addCleanup(system.stop)
        settings.set("profile.alerts.reader", "on")

    def texts(self):
        found = []
        for path in tracker_timer.units():
            found.append(None)
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    found[-1] = f.read()
        return found


class TimerTest(Base):
    def test_on_writes_the_two_units_with_the_real_paths_and_off_removes_them(self):
        commands = Commands()
        tracker_timer.on("friday", 18, call=commands)
        service, timer = self.texts()
        self.assertIn(f'ExecStart="{os.path.realpath(sys.executable)}" -B "{MODULE}" run', service)
        self.assertIn(f'Environment="AFMAJ_MY={self.my}"', service)
        self.assertIn("OnCalendar=Fri *-*-* 18:00:00", timer)
        self.assertIn(["systemctl", "--user", "enable", "--now", tracker_timer.UNIT + ".timer"], commands.seen)
        for path in tracker_timer.units():
            self.assertTrue(path.startswith(self.home + os.sep))
        tracker_timer.off(call=commands)
        self.assertEqual(self.texts(), [None, None])
        self.assertIn(["systemctl", "--user", "disable", "--now", tracker_timer.UNIT + ".timer"], commands.seen)

    def test_no_unit_updates_the_repo_and_the_script_makes_no_commit_and_no_push(self):
        tracker_timer.on("monday", 7, call=Commands())
        with open(MODULE, encoding="utf-8") as f:
            texts = self.texts() + [f.read()]
        for text in texts:
            self.assertIsNone(re.search(r"\b(git|pull|ExecStartPre)\b", text))

    def test_the_timer_is_off_until_the_user_turns_it_on(self):
        with mock.patch("builtins.print") as printed:
            tracker_timer.status()
            tracker_timer.on("sunday", 0, call=Commands())
            tracker_timer.status()
        self.assertEqual(printed.call_args_list[0].args, ("off",))
        self.assertEqual(printed.call_args_list[-1].args, ("on: Sun *-*-* 00:00:00",))

    def test_a_timer_that_systemd_refuses_leaves_no_unit(self):
        with self.assertRaises(tracker_timer.TimerError):
            tracker_timer.on("friday", 18, call=Commands(fail=("enable",)))
        self.assertEqual(self.texts(), [None, None])

    def test_on_refuses_a_wrong_day_a_wrong_hour_and_a_user_who_gave_no_yes(self):
        for day, hour in (("fri", 18), ("friday", 24)):
            with self.assertRaises(tracker_timer.TimerError):
                tracker_timer.on(day, hour, call=Commands())
        settings.set("profile.alerts.reader", "off")
        with self.assertRaises(tracker_timer.TimerError):
            tracker_timer.on("friday", 18, call=Commands())
        self.assertEqual(self.texts(), [None, None])

    def test_another_system_than_linux_gets_no_timer(self):
        with mock.patch.object(tracker_timer.sys, "platform", "darwin"):
            for act in (lambda: tracker_timer.on("friday", 18, call=Commands()), lambda: tracker_timer.off(Commands())):
                with self.assertRaisesRegex(tracker_timer.TimerError, "macOS"):
                    act()
        self.assertEqual(self.texts(), [None, None])

    def test_the_command_file_names_the_tool_and_proposes_the_timer_as_on(self):
        with open(COMMAND, encoding="utf-8") as f:
            text = f.read()
        for words in ("scripts/tracker_timer.py on --day", "scripts/tracker_timer.py off", "The proposal is: on",
                      "The timer for the tracker update: on, each friday at 18. (ok / change / later)",
                      "Write no unit before the \"ok\" of step 3"):
            self.assertIn(words, text)
        self.assertNotIn("The timer is off until the user runs this command", text)


class RunTest(Base):
    def setUp(self):
        super().setUp()
        self.work = settings.path("tracker-files")
        self.commands = Commands()
        self.asked = []

    def run_once(self, answer=FINDINGS, first=FIRST, commands=None):
        def ask(prompt, **options):
            self.asked.append((prompt, options))
            return answer, {}

        def prepare(command, **options):  # the stand-in of prepare-update writes the context of the run
            if "prepare-update" in command:
                with open(os.path.join(self.work, tracker.CONTEXT), "w", encoding="utf-8") as f:
                    f.write('{"applications": "the planted context"}')
            return (commands or self.commands)(command, **options)

        return tracker_timer.run(ask=ask, first_event=lambda **options: first, call=prepare)

    def test_a_run_makes_no_commit_and_no_push(self):
        self.assertEqual(self.run_once(), 0)
        steps = [command[-1] for command in self.commands.seen]
        self.assertEqual(steps, ["prepare-update", "finish-update"])
        for command in self.commands.seen:
            self.assertEqual(command[:3], [sys.executable, "-B", tracker.__file__])
        with open(os.path.join(self.work, tracker.UPDATES), encoding="utf-8") as f:
            self.assertEqual(f.read(), FINDINGS)

    def test_the_call_gets_four_read_only_tools_and_no_shell(self):
        self.run_once()
        prompt, options = self.asked[0]
        self.assertEqual(options["tools"], "ToolSearch")
        self.assertEqual(options["allowed"].split(","), list(tracker_timer.READ))
        self.assertEqual(len(tracker_timer.READ), 4)
        for name in tracker_timer.READ:
            self.assertRegex(name, r"__(search|get|list)_")
        denied = options["denied"].split(",")
        self.assertEqual(denied, sorted([WRITE_TOOL, "mcp__other__tool", "mcp__other", "mcp__plugin_one_two"]))
        self.assertTrue(options["connections"])
        self.assertEqual((options["source"], options["seconds"]), ("tracker-timer", tracker_timer.SECONDS))
        self.assertIn("the planted context", prompt)
        self.assertIn("# Update the tracker", prompt)

    def test_no_mail_connection_stops_the_run_before_the_call(self):
        self.assertEqual(self.run_once(first={"tools": ["ToolSearch"], "mcp_servers": []}), tracker_timer.STOP)
        self.assertEqual(self.asked, [])
        self.assertEqual([command[-1] for command in self.commands.seen], ["prepare-update"])

    def test_no_yes_of_the_user_stops_the_run_before_each_step(self):
        settings.set("profile.alerts.reader", "off")
        self.assertEqual(self.run_once(), tracker_timer.STOP)
        self.assertEqual((self.asked, self.commands.seen), ([], []))

    def test_an_answer_with_no_findings_changes_nothing(self):
        self.assertEqual(self.run_once(answer="FAILED"), 1)
        self.assertFalse(os.path.exists(os.path.join(self.work, tracker.UPDATES)))
        self.assertEqual([command[-1] for command in self.commands.seen], ["prepare-update"])

    def test_a_failed_model_call_changes_nothing_and_is_a_line_of_the_log(self):
        def first(**options):
            raise tracker_timer.model_call.ModelCallError("planted")

        self.assertEqual(tracker_timer.run(ask=None, first_event=first, call=self.commands), 1)
        self.assertFalse(os.path.exists(os.path.join(self.work, tracker.UPDATES)))
        with open(os.path.join(settings.path("logs"), tracker_timer.LOG), encoding="utf-8") as f:
            self.assertIn("stopped: planted", f.read())

    def test_a_unit_that_cannot_be_written_leaves_no_unit(self):
        real = open

        def refuse(path, *args, **options):
            if str(path).endswith(".timer") and "w" in args:
                raise OSError("planted")
            return real(path, *args, **options)

        with mock.patch("builtins.open", refuse), self.assertRaises(OSError):
            tracker_timer.on("friday", 18, call=Commands())
        self.assertEqual([os.path.exists(path) for path in tracker_timer.units()], [False, False])

    def test_a_failed_step_of_the_tracker_is_the_exit_code_and_a_line_of_the_log(self):
        self.assertEqual(self.run_once(commands=Commands(fail=("finish-update",))), 1)
        with open(os.path.join(settings.path("logs"), tracker_timer.LOG), encoding="utf-8") as f:
            self.assertIn("finish-update: exit 1", f.read())


if __name__ == "__main__":
    unittest.main()
