#!/usr/bin/env python3
"""Tests of the texts against the code: the head of each tool, the lists, and one example text.

- The head of a tool names each option that its own argument reader knows.
- The dependency list names each program that a tool looks for in the computer file, and the
  request program of the two browser scripts.
- The approved list has no line for a file that is gone.
- The list of the write places says who writes to the one place with no path.
- The example pack with no convention says that a compile needs a page limit, and the compile
  script says the same.

Run: python3 scripts/test_texts.py
"""
import ast
import concurrent.futures
import glob
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402

FOLDERS = ("scripts", os.path.join("optional", "restricted-sources"))
COPIED = ("posting_guard.py", "page_decode.py")  # unchanged copies: their heads are not texts of this repo
# A key of computer.tools that is no program of the dependency list: the agent program itself, which the
# user installs before setup, and the two values that switch the login helper on.
NO_PROGRAM = {"claude", "password_manager", "password_vault"}
OPTION = re.compile(r"""add_argument\(\s*["'](--[a-z][a-z0-9-]*)["']""")


def tools():
    """(path under the repo, text) of each Python tool that is no test."""
    for folder in FOLDERS:
        full = os.path.join(ROOT, folder)
        for name in sorted(os.listdir(full)) if os.path.isdir(full) else ():
            if name.endswith(".py") and not name.startswith("test_") and name not in COPIED:
                with open(os.path.join(full, name), encoding="utf-8") as f:
                    yield os.path.join(folder, name), f.read()


def missing_options(text):
    """The options of the argument reader of a tool that its head does not name."""
    head = ast.get_docstring(ast.parse(text)) or ""
    return sorted(option for option in set(OPTION.findall(text))
                  if not re.search(re.escape(option) + r"(?![a-z0-9-])", head))


def listed_programs():
    with open(os.path.join(ROOT, "scripts", "dependencies.json"), encoding="utf-8") as f:
        data = json.load(f)
    return {entry["program"]: entry["when"] for entry in data["programs"] + data["user"]}


class Heads(unittest.TestCase):
    def test_the_head_of_a_tool_names_each_option_of_its_argument_reader(self):
        found = {path: missing_options(text) for path, text in tools()}
        self.assertEqual({path: options for path, options in found.items() if options}, {})

    def test_an_option_that_the_head_does_not_name_is_found(self):
        tool = '"""A tool.\n\n  tool.py run [--days N]\n"""\np.add_argument("--days")\np.add_argument("--day")\n'
        self.assertEqual(missing_options(tool), ["--day"])

    def test_the_score_check_makes_the_cards_last_and_asks_before_it_names_a_gap(self):
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            text = f.read().split("### The score check")[1].split("\n## ")[0]
        places = [text.index(part) for part in ("job_run.py daily --no-cards", "setup_scores.py ads PACK", "that is not on your CV?",
                                                "setup_scores.py list PACK", "job_rescore.py", "job_run.py cards")]
        self.assertEqual(places, sorted(places))
        self.assertIn("Propose to close no job with a score of 50% or more", text)
        self.assertIn("in the background", text)

    def test_the_read_test_of_the_alerts_compares_their_places_with_the_places_of_the_user(self):
        with open(os.path.join(ROOT, ".claude", "commands", "setup-accounts.md"), encoding="utf-8") as f:
            step = f.read().split("## Step 5. The read test")[1].split("\n## ")[0]
        for part in ("python3 scripts/job_alerts.py read", "setup_state.py fault accounts", "Change no tool and do not offer to change one",
                     "python3 scripts/settings.py get profile.places", "less than half of the jobs"):
            self.assertIn(part, step)

    def test_each_tool_that_setup_calls_answers_help_with_the_form_of_its_input(self):
        files = [os.path.join(ROOT, ".claude", "setup-text.md"), *glob.glob(os.path.join(ROOT, ".claude", "commands", "setup*.md"))]
        named = set()
        for file in files:
            with open(file, encoding="utf-8") as f:
                named |= set(re.findall(r"scripts/([a-z_]+\.py)", f.read()))
        self.assertGreater(len(named), 20)

        def ask(name):
            return name, subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", name), "--help"],
                                        capture_output=True, text=True, stdin=subprocess.DEVNULL)
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            for name, done in pool.map(ask, sorted(named)):
                self.assertEqual((name, done.returncode, done.stderr), (name, 0, ""))
                self.assertIn(name.removesuffix(".py"), done.stdout)
                # each command form that the head of the tool names is in its help
                with open(os.path.join(ROOT, "scripts", name), encoding="utf-8") as f:
                    head = f.read().split('"""')[1]
                for form in (line.strip() for line in head.splitlines() if line.strip().startswith(name + " ")):
                    self.assertIn(form, done.stdout, name)

    def test_no_agent_proposes_a_close_or_a_skip_on_a_judgement_with_no_quote(self):
        for file in ("setup-text.md", os.path.join("skills", "job-search", "SKILL.md")):
            with open(os.path.join(ROOT, ".claude", file), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("Propose no close, no skip and no lower score on a judgement with no quote", text)

    def test_no_step_of_an_agent_reads_the_search_database(self):
        for file in glob.glob(os.path.join(ROOT, ".claude", "**", "*.md"), recursive=True):
            with open(file, encoding="utf-8") as f:
                text = f.read()
            self.assertNotRegex(text, r"sqlite3|job-search\.db|(?i:select \S+ from jobs)", file)

    def test_each_tool_has_a_head(self):
        self.assertEqual([path for path, text in tools() if not ast.get_docstring(ast.parse(text))], [])


class Lists(unittest.TestCase):
    def test_the_dependency_list_names_each_program_that_a_tool_reads_from_the_computer_file(self):
        programs = listed_programs()
        for path, text in tools():
            for name in set(re.findall(r"""["']computer\.tools\.([a-z][\w-]*)["']""", text)) - NO_PROGRAM:
                self.assertIn(name, programs, path)

    def test_the_program_of_the_small_documents_and_the_request_program_are_always_installed(self):
        programs = listed_programs()
        self.assertEqual(programs.get("gs"), "always")  # scripts/documents.py small
        for script in ("browser.sh", "form_browser.sh"):  # each asks its port with this program
            with open(os.path.join(ROOT, "scripts", script), encoding="utf-8") as f:
                self.assertRegex(f.read(), r"(?m)^\s*(answers\(\) \{ )?curl ")
        self.assertEqual(programs.get("curl"), "always")

    def test_the_approved_list_has_no_line_for_a_file_that_is_gone(self):
        with open(os.path.join(ROOT, "scripts", "approved-files.txt"), encoding="utf-8") as f:
            paths = [line.rstrip("\n").split("\t", 1)[1] for line in f if "\t" in line and not line.startswith("#")]
        self.assertEqual(len(paths), len(set(paths)))
        optional = os.path.isdir(os.path.join(ROOT, "optional"))  # the base install passes with this folder deleted
        gone = [path for path in paths if not os.path.isfile(os.path.join(ROOT, path))
                and (optional or not path.startswith("optional/"))]
        self.assertEqual(gone, [])

    def test_each_place_with_no_path_names_its_setting_and_its_tool(self):
        with open(os.path.join(ROOT, "scripts", "write-places.json"), encoding="utf-8") as f:
            data = json.load(f)
        rule = next(line for line in data["rules"] if line.startswith("path null"))
        for key, tool in (("computer.cowork.copy_folder", "setup_cowork.py"), ("computer.backup_folder", "backup.py")):
            self.assertIn(key, rule)
            self.assertIn(f"scripts/{tool}", rule)
            with open(os.path.join(ROOT, "scripts", tool), encoding="utf-8") as f:
                self.assertIn(f'"{key}"', f.read())
        self.assertNotIn("no tool writes there yet", rule)
        self.assertEqual([entry["place"] for entry in data["places"] if entry["path"] is None],
                         ["the folder of the copy hook for Claude Desktop, when the user turned the hook on",
                          "the backup folder, when the user named one"])


class Examples(unittest.TestCase):
    def test_a_pack_with_no_convention_says_that_a_compile_needs_a_page_limit_and_the_script_says_so_too(self):
        person = os.path.join(ROOT, "examples", "person-br")
        with open(os.path.join(person, "region", "br", "region.json"), encoding="utf-8") as f:
            pack = json.load(f)
        self.assertNotIn("page_limits", pack)
        self.assertIn("--pages", pack["about"])
        self.assertNotIn("each value of a document is the default", pack["about"])
        folder = os.path.join(person, "applications")
        cv = os.path.join(folder, sorted(os.listdir(folder))[0], "cover-letter.tex")  # a CV has no limit with no value
        done = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "latex_build.py"), "compile", cv],
                              env={**os.environ, settings.VARIABLE: person}, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("no page limit: give --pages", done.stderr)
        self.assertFalse(os.path.exists(cv[:-4] + ".pdf"))  # the problem comes before the compile: no file is made


if __name__ == "__main__":
    unittest.main()
