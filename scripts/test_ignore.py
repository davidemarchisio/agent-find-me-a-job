#!/usr/bin/env python3
"""Leak tests of the personal folder: the ignore file is an allow-list.

Each test copies the real .gitignore into a new temporary repo, so no personal
folder is made in the build folder. Run: python3 scripts/test_ignore.py
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IGNORE_FILE = os.path.join(ROOT, ".gitignore")

SHARED = [
    ".gitignore", "AGENTS.md", "CLAUDE.md", "GEMINI.md", "GLOSSARY.md", "INSTALL-FOR-AGENTS.md", "README.md",
    "README-de.md", "README-it.md",
    "LICENSE", "CONTRIBUTING.md", "THIRD-PARTY.md", "CHANGELOG.md",
    ".githooks/x", ".github/x", ".claude/x", ".vscode/x", "docs/x", "latex/x", "regions/x", "scripts/x",
    "examples/x", "optional/restricted-sources/x",
]
PERSONAL = ["my/x", "My/x", "MY/x", "my.bak/x", "my.zip"]


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


class IgnoreTest(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo)
        self.assertEqual(git(self.repo, "init", "-q").returncode, 0)
        shutil.copy(IGNORE_FILE, self.repo)

    def make(self, path):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, "a").close()  # "a": never empty the copied .gitignore

    def ignored(self, path):
        code = git(self.repo, "check-ignore", "-q", path).returncode
        self.assertIn(code, (0, 1), f"git check-ignore failed for {path}")
        return code == 0

    def test_personal_names_are_ignored(self):
        for path in PERSONAL:
            self.make(path)
        for case in ("false", "true"):
            git(self.repo, "config", "core.ignorecase", case)
            for path in PERSONAL:
                self.assertTrue(self.ignored(path), f"{path}, ignorecase={case}")

    def test_no_place_of_an_own_change_is_tracked(self):
        """The own styles, rules, words, answers and steps of a user are below the personal folder: git ignores each
        one, also with the flag that adds an ignored file by name, and this repo tracks no file there."""
        places = ["my/latex/cvstyle_v2.sty", "my/latex/cv.tex", "my/rules.md", "my/words.md", "my/profile.json", "my/steps/apply.md"]
        for path in places:
            self.make(path)
            self.assertTrue(self.ignored(path), path)
        git(self.repo, "add", "-A")
        self.assertEqual(git(self.repo, "ls-files").stdout.split(), [".gitignore"])
        self.assertEqual(git(ROOT, "ls-files", "--", "my").stdout, "")

    def test_personal_folder_as_symlink_is_ignored(self):
        target = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, target)
        open(os.path.join(target, "x"), "w").close()
        os.symlink(target, os.path.join(self.repo, "my"))
        self.assertTrue(self.ignored("my"))
        git(self.repo, "add", "-A")
        self.assertEqual(git(self.repo, "ls-files").stdout.split(), [".gitignore"])

    def test_folder_that_is_not_named_is_ignored(self):
        for path in ("other/x", "notes.txt", "optional/other/x", "optional/x"):
            self.make(path)
            self.assertTrue(self.ignored(path), path)

    def test_the_cache_of_python_is_ignored_in_each_shared_folder(self):
        for path in ("scripts/__pycache__/settings.cpython-312.pyc", "optional/restricted-sources/__pycache__/x.pyc"):
            self.make(path)
            self.assertTrue(self.ignored(path), path)

    def test_shared_paths_are_not_ignored(self):
        for path in SHARED:
            self.make(path)
            self.assertFalse(self.ignored(path), path)

    def test_add_all_stages_only_shared_paths(self):
        for path in SHARED + PERSONAL + ["other/x"]:
            self.make(path)
        git(self.repo, "add", "-A")
        self.assertEqual(sorted(git(self.repo, "ls-files").stdout.split()), sorted(SHARED))

    def test_ignore_file_never_names_the_personal_folder(self):
        with open(IGNORE_FILE) as f:
            text = f.read()
        self.assertIsNone(re.search(r"(?i)\bmy\b", text))
        self.assertEqual(text.split("\n")[0], "/*")

    def test_no_file_of_the_personal_folder_is_tracked(self):
        result = git(ROOT, "ls-files", "my")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
