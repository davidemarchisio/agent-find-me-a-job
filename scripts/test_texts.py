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

    def test_the_place_with_no_path_names_its_setting_and_its_tool(self):
        with open(os.path.join(ROOT, "scripts", "write-places.json"), encoding="utf-8") as f:
            data = json.load(f)
        rule = next(line for line in data["rules"] if line.startswith("path null"))
        key = "computer.cowork.copy_folder"
        self.assertIn(key, rule)
        self.assertIn("scripts/setup_cowork.py", rule)
        self.assertNotIn("no tool writes there yet", rule)
        with open(os.path.join(ROOT, "scripts", "setup_cowork.py"), encoding="utf-8") as f:
            self.assertIn(f'"{key}"', f.read())
        self.assertEqual([entry["place"] for entry in data["places"] if entry["path"] is None],
                         ["the folder of the copy hook for Claude Desktop, when the user turned the hook on"])


class Examples(unittest.TestCase):
    def test_a_pack_with_no_convention_says_that_a_compile_needs_a_page_limit_and_the_script_says_so_too(self):
        person = os.path.join(ROOT, "examples", "person-br")
        with open(os.path.join(person, "region", "br", "region.json"), encoding="utf-8") as f:
            pack = json.load(f)
        self.assertNotIn("page_limits", pack)
        self.assertIn("--pages", pack["about"])
        self.assertNotIn("each value of a document is the default", pack["about"])
        folder = os.path.join(person, "applications")
        cv = os.path.join(folder, sorted(os.listdir(folder))[0], "cv.tex")
        done = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "latex_build.py"), "compile", cv],
                              env={**os.environ, settings.VARIABLE: person}, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("no page limit: give --pages", done.stderr)
        self.assertFalse(os.path.exists(cv[:-4] + ".pdf"))  # the problem comes before the compile: no file is made


if __name__ == "__main__":
    unittest.main()
