#!/usr/bin/env python3
"""Tests of the session name hook, of the command that runs all tests, and of the editor files.

Each employer and each title is invented.
Run: python3 scripts/test_session_title.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import run_tests  # noqa: E402
import session_title  # noqa: E402
from test_board import NODE, TITLE, with_node  # noqa: E402
from test_job_flags import make_person  # noqa: E402

HOOK = os.path.join(ROOT, "scripts", "session_title.py")
PASS = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        self.assertTrue(%s)\n"


def read_json(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return json.load(f)


class SessionTitleTest(unittest.TestCase):
    def test_apply_prompt_names_the_session_after_the_card(self):
        make_person(self)  # the languages of a card title come from the settings
        for prompt in ("/apply 7", "apply #7 test", "/APPLY 7\nmore text"):
            self.assertEqual(session_title.session_title(prompt, lambda number: TITLE),
                             "#7 - Lagerleiter, Musterlager GmbH", prompt)

    def test_role_with_brackets_stays_whole(self):
        make_person(self)
        title = "Musterlager GmbH application: (Senior) Lagerleiter (m/w/d) (German) 75%"
        self.assertEqual(session_title.session_title("/apply 3", lambda number: title),
                         "#3 - (Senior) Lagerleiter (m/w/d), Musterlager GmbH")

    def test_no_card_gives_the_number_alone(self):
        def fails(number):
            raise RuntimeError("no board")
        for show in (lambda number: None, lambda number: "a card of another kind", fails):
            self.assertEqual(session_title.session_title("/apply 7", show), "#7")

    def test_other_prompt_gets_no_name(self):
        for prompt in ("", None, 7, "please apply 7", "/apply", "/apply ad.txt", "/apply 7abc", "/setup"):
            self.assertIsNone(session_title.session_title(prompt, lambda number: TITLE), prompt)

    def run_hook(self, text, **env):
        return subprocess.run([sys.executable, "-B", HOOK], input=text, capture_output=True, text=True,
                              env={**os.environ, **env})

    @unittest.skipUnless(NODE, "Node.js is not on this computer")
    def test_hook_reads_the_card_of_the_board(self):
        import board
        folder = with_node(self)
        number = board.cli("add", TITLE)["id"]
        done = self.run_hook(json.dumps({"prompt": f"/apply {number}"}), AFMAJ_MY=folder)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit", "sessionTitle": f"#{number} - Lagerleiter, Musterlager GmbH"}})

    def test_hook_never_stops_a_prompt(self):
        empty = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, empty)
        for text in ("", "no json", "[]", json.dumps({"prompt": "a question"})):
            done = self.run_hook(text, AFMAJ_MY=empty)
            self.assertEqual((done.returncode, done.stdout), (0, ""), text)
        done = self.run_hook(json.dumps({"prompt": "/apply 7"}), AFMAJ_MY=empty)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["sessionTitle"], "#7")

    def test_board_that_does_not_load_gives_the_number_alone(self):
        broken = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, broken)
        shutil.copy(HOOK, broken)
        with open(os.path.join(broken, "board.py"), "w", encoding="utf-8") as f:
            f.write("raise RuntimeError('broken')\n")
        done = subprocess.run([sys.executable, "-B", os.path.join(broken, "session_title.py")],
                              input=json.dumps({"prompt": "/apply 7"}), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["sessionTitle"], "#7")

    def test_settings_of_the_agent_program_call_the_hook(self):
        hooks = read_json(".claude/settings.json")["hooks"]["UserPromptSubmit"]
        commands = [hook["command"] for entry in hooks for hook in entry["hooks"]]
        self.assertEqual(commands, ['python3 -B "$CLAUDE_PROJECT_DIR/scripts/session_title.py"'])


class RunTestsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)

    def write(self, path, passes=True):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(PASS % passes)

    def run_all(self, *more):
        code = "import sys, run_tests; sys.exit(run_tests.main(sys.argv[1], *map(eval, sys.argv[2:])))"
        return subprocess.run([sys.executable, "-B", "-c", code, self.root, *map(repr, more)], capture_output=True, text=True,
                              cwd=os.path.join(ROOT, "scripts"))

    def test_runs_scripts_and_each_optional_part(self):
        self.write("scripts/test_a.py")
        self.write("optional/part/test_b.py")
        os.makedirs(os.path.join(self.root, "optional", "no-tests"))
        self.assertEqual(run_tests.folders(self.root), ["scripts", os.path.join("optional", "part")])
        done = self.run_all()
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = done.stderr.splitlines()
        self.assertRegex(lines[0], r"^scripts/test_a\.py: 1 tests, [\d.]+ s, OK$")
        self.assertRegex(lines[1], r"^optional/part/test_b\.py: 1 tests, [\d.]+ s, OK$")
        self.assertRegex(lines[-2], r"^Ran 2 tests of 2 files in \d+ s$")
        self.assertEqual(lines[-1], "OK")

    def test_the_files_run_side_by_side_and_a_file_of_alone_runs_after_them(self):
        # test_a and test_z wait for the mark of each other. test_batch needs the mark that test_z makes last.
        exists, sleep = "__import__('os').path.exists", "__import__('time').sleep"
        for jobs, tries, code in ((2, 300, 0), (1, 5, 1)):
            meet = f"[open('%s', 'w').close(), any({exists}('%s') or {sleep}(0.1) for _ in range({tries})), {sleep}(0.5), open('%s', 'w').close()][1]"
            self.write("scripts/test_a.py", passes=meet % ("a", "z", "a-end"))
            self.write("scripts/test_batch.py", passes=f"{exists}('z-end')")
            self.write("scripts/test_z.py", passes=meet % ("z", "a", "z-end"))
            done = self.run_all(False, jobs)
            self.assertEqual(done.returncode, code, done.stderr)
            self.assertRegex(done.stderr.splitlines()[-4], r"^scripts/test_batch\.py: 1 tests, [\d.]+ s, OK$")
            for mark in ("a", "z", "a-end", "z-end"):
                os.remove(os.path.join(self.root, mark))

    def test_a_failed_file_shows_its_report_and_its_name(self):
        self.write("scripts/test_a.py", passes=False)
        self.write("scripts/test_b.py")
        done = self.run_all()
        self.assertEqual(done.returncode, 1)
        self.assertIn("AssertionError: False is not true", done.stderr)
        self.assertEqual(done.stderr.splitlines()[-1], "FAILED: scripts/test_a.py")
        self.assertIn("test_it", self.run_all(True).stderr)  # -v: each test has its line

    def test_failed_test_of_any_folder_fails_the_command(self):
        self.write("scripts/test_a.py")
        self.assertEqual(self.run_all().returncode, 0)
        self.write("optional/part/test_b.py", passes=False)
        self.assertEqual(self.run_all().returncode, 1)
        self.write("optional/part/test_b.py")
        self.write("scripts/test_a.py", passes=False)
        self.assertEqual(self.run_all().returncode, 1)

    def test_no_optional_folder_is_no_fault(self):
        self.assertEqual(run_tests.folders(self.root), ["scripts"])


class EditorFilesTest(unittest.TestCase):
    def tracked(self, *paths):
        listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "--", *paths], cwd=ROOT,
                                capture_output=True, text=True, check=True)
        return listed.stdout.split()

    def test_the_two_editor_files_are_shared_and_no_copy_for_another_editor(self):
        self.assertEqual(self.tracked(".vscode"), [".vscode/extensions.json", ".vscode/settings.json"])
        self.assertEqual(self.tracked(".cursor"), [])
        self.assertEqual(read_json(".vscode/extensions.json"), {"recommendations": ["james-yu.latex-workshop"]})

    def test_the_editor_builds_with_the_compile_script(self):
        """The compile script gives LaTeX the search path, so the editor needs no path of its own."""
        settings = read_json(".vscode/settings.json")
        self.assertEqual(settings["latex-workshop.latex.external.build.command"], "python3")
        self.assertEqual(settings["latex-workshop.latex.external.build.args"],
                         ["scripts/latex_build.py", "compile", "%DOC_EXT%"])
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "scripts", "latex_build.py")))
        self.assertNotIn("home", json.dumps(settings).lower())


if __name__ == "__main__":
    unittest.main()
