#!/usr/bin/env python3
"""Tests of the rules file of the user (scripts/setup_rules.py) and of its part in the targets step.

Each test works in an empty personal folder inside a new outer repo. Each rule is an invented text.

Run: python3 scripts/test_setup_rules.py
"""
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_rules  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402
import setup_targets  # noqa: E402

RULE = "Write each application in English."


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.outer = os.path.join(self.top, "outer")
        self.my = os.path.join(self.outer, "my")
        os.mkdir(self.outer)
        subprocess.run(["git", "-C", self.outer, "init", "--quiet"], check=True)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)

    def repo(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(setup_start.main(["repo"]), 0)

    def run_command(self, *args, tool=setup_rules):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = tool.main(list(args))
        self.out = out.getvalue()
        return code

    def text(self):
        with open(os.path.join(self.my, "rules.md"), encoding="utf-8") as f:
            return f.read()


class Rules(Case):
    def test_setup_makes_the_file_that_each_agent_reads_last(self):
        self.repo()
        self.assertEqual(self.run_command("check"), 1)
        self.assertIn("setup_rules.py make", self.out)
        self.assertEqual(self.run_command("make"), 0)
        self.assertIn("made", self.out)
        self.assertEqual(self.text(), setup_rules.HEAD)
        with open(os.path.join(ROOT, "examples", "person-uk", "rules.md"), encoding="utf-8") as f:
            self.assertTrue(f.read().startswith(setup_rules.HEAD))  # the form of the example people
        self.assertEqual(self.run_command("check"), 0)
        self.assertEqual(self.run_command("show"), 0)
        self.assertIn("no rule", self.out)
        self.assertEqual(self.run_command("edited", "rules.md", tool=setup_state), 0)  # the file is recorded

    def test_a_rule_is_added_in_the_words_of_the_user_and_recorded(self):
        self.repo()
        self.assertEqual(self.run_command("add", f"  {RULE}\n"), 0)  # with no file: the head comes first
        self.assertNotIn(RULE, self.out)
        self.assertEqual(self.run_command("add", "- Offer no job\twith night shifts only."), 0)
        self.assertIn("2 rule(s)", self.out)
        self.assertEqual(self.run_command("add", "*Never* name a pay below -5 percent"), 0)  # no sign of the user is lost
        rules = [f"- {RULE}", "- Offer no job with night shifts only.", "- *Never* name a pay below -5 percent"]
        self.assertEqual(self.text(), setup_rules.HEAD + "\n".join(rules) + "\n")
        self.assertEqual(self.run_command("show"), 0)
        self.assertEqual(self.out.splitlines(), rules)
        self.assertEqual(self.run_command("edited", "rules.md", tool=setup_state), 0)
        self.assertEqual([name for name in os.listdir(self.my) if name.endswith(".new")], [])

    def test_a_file_of_the_user_is_kept_and_no_line_of_it_changes(self):
        self.repo()
        own = "# What I want\n\n* Never name my last employer.\nA note with no mark"
        with open(os.path.join(self.my, "rules.md"), "w", encoding="utf-8") as f:
            f.write(own)
        self.assertEqual(self.run_command("make"), 0)
        self.assertIn("kept", self.out)
        self.assertEqual(self.text(), own)
        self.assertEqual(self.run_command("add", RULE), 0)
        self.assertEqual(self.text(), own + f"\n- {RULE}\n")
        self.assertIn("2 rule(s)", self.out)

    def test_an_empty_rule_and_a_wrong_call_change_nothing(self):
        self.repo()
        for text in ("", " \n", "- "):
            self.assertEqual(self.run_command("add", text), 1)
        for args in ([], ["make", "x"], ["add"], ["add", "a", "b"], ["other"]):
            self.assertEqual(self.run_command(*args), 2)
        self.assertFalse(os.path.exists(os.path.join(self.my, "rules.md")))

    def test_no_personal_folder_repo_saves_nothing(self):
        self.assertEqual(self.run_command("make"), 1)
        self.assertEqual(self.run_command("add", RULE), 1)
        self.assertFalse(os.path.exists(os.path.join(self.my, "rules.md")))


class Step(Case):
    def test_the_targets_step_is_not_done_with_no_rules_file(self):
        self.repo()
        self.assertIn("the rules file of the user: `python3 scripts/setup_rules.py make`", setup_targets.check())
        self.run_command("make")
        self.assertFalse([line for line in setup_targets.check() if "rules file" in line])

    def test_the_setup_command_makes_the_file_and_asks_for_rules_one_time(self):
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            text = f.read()
        step = text[text.index("## /setup targets"):text.index("## /setup sources")]
        for words in ("python3 scripts/setup_rules.py make", "python3 scripts/setup_rules.py add", "or type 'none'",
                      "Add no rule of your own", "a way around a block", "`my/rules.md`"):
            self.assertIn(words, step)
        self.assertLess(step.index("setup_rules.py make"), step.index("setup_targets.py check"))
        # the question is fixed: it says what an instruction is, it has three whole examples, and the agent adds none
        for words in ("Say the question word for word, and add no example of your own",
                      "Do you have an instruction of your own that I must follow each time I search for jobs or write an application?",
                      "'Write each application in English.'", "'Never apply to the employer that I name.'",
                      "'Never use the word motivated.'", "When the user asks what the question means"):
            self.assertIn(words, step)
        self.assertNotIn("Is there a rule that I must follow", text)
        for command in re.findall(r"python3 scripts/setup_rules\.py (\w+)", text):
            self.assertIn(f"setup_rules.py {command}", setup_rules.__doc__)


if __name__ == "__main__":
    unittest.main()
