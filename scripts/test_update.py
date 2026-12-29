#!/usr/bin/env python3
"""Tests of the update: scripts/update.py and CHANGELOG.md.

Each test makes two repos in a temporary folder: a source repo with the files of
this folder as its first version, and a clone of it with an example person as its
personal folder. The source repo then gets a second version, and the update runs
in the clone. No repo of the test has a remote on another computer.

Run: python3 scripts/test_update.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import writes  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
UPDATE = [sys.executable, "-B", os.path.join("scripts", "update.py")]
ENTRY = "\n## 2099-01-01\n\n- A change of the test.\n\nWhat you must do: nothing.\n"
# The git settings of the computer must not reach the repos of the test.
QUIET = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(folder, *args):
    done = subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
                          cwd=folder, env=QUIET, capture_output=True, text=True)
    if done.returncode:
        raise AssertionError(f"git {args[0]} failed: {done.stderr}")
    return done.stdout.strip()


class UpdateTest(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.source = os.path.join(base.name, "source")
        self.clone = os.path.join(base.name, "clone")
        # The files of this folder as they are now: tracked, or new and not ignored.
        names = subprocess.run(["git", "ls-files", "-z", "-c", "-o", "--exclude-standard"], cwd=ROOT,
                               capture_output=True, text=True).stdout.split("\0")
        for name in filter(None, names):
            if os.path.isfile(os.path.join(ROOT, name)):
                os.makedirs(os.path.dirname(os.path.join(self.source, name)), exist_ok=True)
                shutil.copy(os.path.join(ROOT, name), os.path.join(self.source, name))
        git(self.source, "init", "-q", "-b", "main")
        git(self.source, "add", "-A")
        git(self.source, "commit", "-q", "-m", "first version")
        git(os.path.dirname(self.source), "clone", "-q", self.source, self.clone)
        self.my = os.path.join(self.clone, "my")
        shutil.copytree(PERSON, self.my)
        self.first = git(self.clone, "rev-parse", "HEAD")

    def release(self, notice=None):
        """The second version in the source repo: one more entry, and a notice file if a text is given."""
        with open(os.path.join(self.source, "CHANGELOG.md"), "a", encoding="utf-8") as f:
            f.write(ENTRY)
        if notice:
            with open(os.path.join(self.source, "scripts", "update-notice.md"), "w", encoding="utf-8") as f:
                f.write(notice)
        git(self.source, "add", "-A")
        git(self.source, "commit", "-q", "-m", "second version")
        return git(self.source, "rev-parse", "HEAD")

    def update(self):
        done = subprocess.run(UPDATE, cwd=self.clone, env={**QUIET, writes.VARIABLE: self.my},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def personal(self):
        """Each file of the personal folder with its bytes."""
        found = {}
        for base, _, names in os.walk(self.my):
            for name in names:
                with open(os.path.join(base, name), "rb") as f:
                    found[os.path.join(base, name)] = f.read()
        return found

    def test_one_update_passes_and_writes_only_what_git_pulls(self):
        second = self.release()
        code, found = writes.run(UPDATE, self.my, repo=self.clone)
        self.assertEqual(code, 0)
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), second)
        self.assertEqual([path for root, path in found if root == "my"], [])
        # The git folder of the clone is a place of the update only; the file is the change of the version.
        named = writes.places() + [("repo", ".git/")]
        self.assertEqual(writes.outside(found, named), [("repo", "CHANGELOG.md")])

    def test_an_update_keeps_each_own_file_and_names_a_shared_file_that_the_user_replaced_and_that_changed(self):
        before = self.personal()
        code, text = self.update()  # no new version: no shared file changed
        self.assertNotIn("has a new version", text)
        for name in (os.path.join("latex", "cv.tex"), os.path.join(".claude", "commands", "apply.md"),
                     os.path.join("latex", "cover-letter.tex")):
            with open(os.path.join(self.source, name), "a", encoding="utf-8") as f:
                f.write("% a line of the second version\n" if name.endswith(".tex") else "\nA line of the second version.\n")
        self.release()
        code, text = self.update()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.personal(), before)  # the own template and the own steps are as they were
        self.assertIn("latex/cv.tex has a new version. Your own file latex/cv.tex of the personal folder is still used: "
                      "compare the two files", text)
        self.assertIn(".claude/commands/apply.md has a new version. Your own steps steps/apply.md of the personal folder "
                      "still hold: read them beside the new text", text)
        self.assertNotIn("cover-letter.tex has a new version", text)  # the user did not replace this file

    def test_no_new_version_passes(self):
        code, text = self.update()
        self.assertEqual(code, 0, text)
        self.assertIn("no new version", text)
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), self.first)

    def test_a_local_change_in_a_tracked_file_stops_the_update(self):
        self.release()
        with open(os.path.join(self.clone, "GLOSSARY.md"), "a", encoding="utf-8") as f:
            f.write("a local change\n")
        git(self.clone, "rm", "-q", "--cached", "THIRD-PARTY.md")  # a staged change counts too
        code, text = self.update()
        self.assertEqual(code, 1)
        self.assertIn("GLOSSARY.md", text)
        self.assertIn("THIRD-PARTY.md", text)
        self.assertIn('Move the change to its place in the personal folder (docs/daily-use.md, "Your own changes")', text)
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), self.first)
        with open(os.path.join(self.clone, "GLOSSARY.md"), encoding="utf-8") as f:
            self.assertTrue(f.read().endswith("a local change\n"))

    def test_a_failed_check_shows_the_command_and_returns_nothing(self):
        second = self.release()
        with open(os.path.join(self.my, "profile.json"), "w", encoding="utf-8") as f:
            f.write("{}")  # no format number: the check of the settings fails
        before = self.personal()
        code, text = self.update()
        self.assertEqual(code, 1)
        self.assertIn("format: profile", text)
        self.assertIn(f"git reset --hard {self.first}", text)
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), second, "no automatic return")
        self.assertEqual(self.personal(), before)
        git(self.clone, "reset", "-q", "--hard", self.first)  # the shown command
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), self.first)
        self.assertEqual(self.personal(), before)

    def test_a_version_with_a_tracked_file_of_the_personal_folder_fails(self):
        os.mkdir(os.path.join(self.source, "my"))
        with open(os.path.join(self.source, "my", "planted.md"), "w", encoding="utf-8") as f:
            f.write("x")
        git(self.source, "add", "-f", "my/planted.md")
        self.release()
        code, text = self.update()
        self.assertEqual(code, 1)
        self.assertIn("failed: the tests of the personal folder", text)
        self.assertNotIn("failed: the check of the settings", text)
        self.assertIn(f"git reset --hard {self.first}", text)

    def test_a_pull_that_is_no_fast_forward_changes_nothing(self):
        self.release()
        git(self.clone, "commit", "-q", "--allow-empty", "-m", "a commit of the user")
        own = git(self.clone, "rev-parse", "HEAD")
        code, text = self.update()
        self.assertEqual(code, 1)
        self.assertIn("the pull failed", text)
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), own)

    def test_the_notice_file_of_a_version_is_printed(self):
        self.release(notice="The repo moves. Clone the new repo.\n")
        code, text = self.update()
        self.assertEqual(code, 0, text)
        self.assertIn("The repo moves. Clone the new repo.", text)

    def test_the_tool_has_no_git_command_that_can_touch_the_personal_folder(self):
        with open(os.path.join(ROOT, "scripts", "update.py"), encoding="utf-8") as f:
            calls = re.findall(r'git\("([a-z-]+)"', f.read())
        self.assertEqual(sorted(set(calls)), ["diff", "pull", "rev-parse", "status"])  # diff only reads: the names of changed files


class ChangelogTest(unittest.TestCase):
    def test_each_version_has_a_date_its_changes_and_what_you_must_do(self):
        with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
            parts = re.split(r"(?m)^## ", f.read())[1:]
        self.assertTrue(parts, "no version")
        dates = [part.split("\n", 1)[0] for part in parts]
        for date, part in zip(dates, parts):
            self.assertRegex(date, r"^\d{4}-\d{2}-\d{2}$")
            self.assertRegex(part, r"(?m)^- \S", date)
            self.assertEqual(len(re.findall(r"(?m)^What you must do: \S", part)), 1, date)
        self.assertEqual(dates, sorted(set(dates), reverse=True), "the newest version first, each date one time")


if __name__ == "__main__":
    unittest.main()
