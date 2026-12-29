#!/usr/bin/env python3
"""Tests of the block on a write to a file of the system in a session for a user.

Each test runs the hook as Claude Code runs it: the JSON of the tool call on stdin, in a small
copy of this folder with a new repo.
Run: python3 scripts/test_write_guard.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
SYSTEM = ("scripts/job_run.py", "latex/cv.tex", ".claude/commands/setup.md")  # a tool, a template, a command text


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


class WriteGuardTest(unittest.TestCase):
    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base)
        self.root = os.path.join(self.base, "copy")
        for name in (".gitignore", "scripts/write_guard.py", "scripts/settings.py", *SYSTEM):
            os.makedirs(os.path.dirname(os.path.join(self.root, name)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, name), os.path.join(self.root, name))
        subprocess.run(["git", "-C", self.root, "init", "--quiet"], check=True, capture_output=True)
        os.mkdir(os.path.join(self.root, "my"))  # the folder of a user: setup made the personal folder

    def hook(self, path, tool="Edit", key="file_path", cwd=None, text=None, **env):
        call = json.dumps({"tool_name": tool, "cwd": cwd or self.root, "tool_input": {key: path}})
        variables = {k: v for k, v in os.environ.items() if k not in ("AFMAJ_MY", "AFMAJ_DEVELOPER")}
        return subprocess.run([sys.executable, "-B", os.path.join(self.root, "scripts", "write_guard.py")],
                              input=call if text is None else text, capture_output=True, text=True,
                              env={**variables, **env})

    def test_a_write_to_a_tool_a_template_and_a_command_text_is_refused_with_one_line(self):
        for name in SYSTEM:
            for path, tool in ((os.path.join(self.root, name), "Write"), (name, "Edit")):
                done = self.hook(path, tool)
                self.assertEqual((done.returncode, done.stdout), (2, ""), name)
                self.assertEqual(done.stderr.count("\n"), 1, done.stderr)
                # The line says the cause and the next step.
                for words in ("writes the personal folder only", "setup_state.py fault"):
                    self.assertIn(words, done.stderr)
        # A new file in a shared folder and a notebook are files of the system too.
        self.assertEqual(self.hook("scripts/new_tool.py", "Write").returncode, 2)
        self.assertEqual(self.hook("docs/a.ipynb", "NotebookEdit", key="notebook_path").returncode, 2)
        # A path that leaves the personal folder with ".." does not pass.
        self.assertEqual(self.hook("my/../scripts/job_run.py").returncode, 2)

    def test_a_write_to_the_personal_folder_and_to_a_scratch_folder_passes(self):
        scratch = os.path.join(self.base, "scratch", "note.md")
        for path in ("my/profile.json", os.path.join(self.root, "my", "sections", "experience.tex"), scratch,
                     ".claude/settings.local.json"):  # the last one: git ignores it, the computer step writes it
            done = self.hook(path, "Write")
            self.assertEqual((done.returncode, done.stderr), (0, ""), path)
        # The personal folder at another place of the computer.
        other = os.path.join(self.base, "person")
        os.mkdir(other)
        self.assertEqual(self.hook(os.path.join(other, "rules.md"), AFMAJ_MY=other).returncode, 0)
        self.assertEqual(self.hook("scripts/job_run.py", AFMAJ_MY=other).returncode, 2)

    def test_a_developer_has_one_value_and_a_clone_with_no_personal_folder_has_no_block(self):
        self.assertEqual(self.hook("scripts/job_run.py", AFMAJ_DEVELOPER="1").returncode, 0)
        self.assertEqual(self.hook("scripts/job_run.py", AFMAJ_DEVELOPER="").returncode, 2)
        os.rmdir(os.path.join(self.root, "my"))
        self.assertEqual(self.hook("scripts/job_run.py").returncode, 0)

    def test_a_call_that_the_hook_cannot_read_is_not_stopped(self):
        for text in ("", "no json", "[]", json.dumps({"tool_input": {}}), json.dumps({"tool_input": {"file_path": 7}})):
            done = self.hook("", text=text)
            self.assertEqual((done.returncode, done.stderr), (0, ""), text)

    def test_the_settings_of_the_agent_program_call_the_hook_before_each_write_tool(self):
        entries = json.loads(read(".claude/settings.json"))["hooks"]["PreToolUse"]
        self.assertEqual([hook["command"] for entry in entries for hook in entry["hooks"]],
                         ['python3 -B "$CLAUDE_PROJECT_DIR/scripts/write_guard.py"'])
        self.assertEqual(entries[0]["matcher"].split("|"), ["Write", "Edit", "MultiEdit", "NotebookEdit"])

    def test_the_docs_name_the_value_of_the_developer_and_where_the_block_does_not_work(self):
        text = read("docs/developer.md")
        for words in ("AFMAJ_DEVELOPER=1", "scripts/write_guard.py", "a command of the shell", "OpenCode"):
            self.assertIn(words, text)
        self.assertIn("scripts/write_guard.py", read("docs/reference.md"))


if __name__ == "__main__":
    unittest.main()
