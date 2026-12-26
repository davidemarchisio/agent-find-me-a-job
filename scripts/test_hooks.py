#!/usr/bin/env python3
"""Tests of the tracked hooks: each test makes a commit in a new temporary repo.

The global git config of each test names another hooks folder, as on a computer
with hooks for all repos, so a hook that runs proves that the repo-local setting wins.
Run: python3 scripts/test_hooks.py
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = (".githooks/commit-msg", ".githooks/pre-commit", ".githooks/pre-push")
CHECK = "scripts/check_files.py"
SCAN = ("scripts/scan.py", "scripts/scan-exceptions.json", "scripts/public-names.json",
        "examples/invented-values.json")
APPROVED = "scripts/approved-files.txt"
RUN = "scripts/run_tests.py"  # the one command that runs all tests
BASE = (*HOOKS, CHECK, *SCAN, RUN, APPROVED)
# A script that the system dropped, and a place outside the repo: a hook names none of them.
DROPPED = ("check_role", "check_leads", "check_coverage", "check_tickets", "fetch_jd", "sync_tracker")
OUTSIDE = re.compile(r"\$\{?HOME|~|/(?:home|Users|mnt)/")
WORD = "Planted Word"
HIT = "search list, string.name"


class HooksTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        self.repo = os.path.join(self.home, "repo")
        os.makedirs(os.path.join(self.home, "other-hooks"))
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": self.home,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.path.join(self.home, "gitconfig"),
        }
        os.makedirs(self.repo)
        self.git("config", "--global", "core.hooksPath", os.path.join(self.home, "other-hooks"))
        self.git("config", "--global", "init.defaultBranch", "main")
        self.git("init", "-q")
        self.git("config", "user.name", "tester")
        self.git("config", "user.email", "tester@test.invalid")
        self.git("config", "core.hooksPath", ".githooks")
        for path in (*HOOKS, CHECK, *SCAN, RUN):
            os.makedirs(os.path.dirname(os.path.join(self.repo, path)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, path), os.path.join(self.repo, path))
        self.approve()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env,
                              capture_output=True, text=True)

    def write(self, path, data=b"text\n"):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)

    def plant(self):
        """Names a planted search list in the local git setting. Never the private list."""
        planted = os.path.join(self.home, "planted-list.txt")
        with open(planted, "w", encoding="utf-8") as f:
            f.write(f"string.name\t{WORD}\n")
        self.git("config", "afmaj.searchlist", planted)

    def approve(self, *paths):
        lines = [f"new\t{path}\n" for path in sorted((*BASE, *paths))]
        self.write(APPROVED, "".join(lines).encode())

    def commit(self, *paths, message="a change"):
        for path in (*BASE, *paths):
            self.assertEqual(self.git("add", "-f", path).returncode, 0, path)
        return self.git("commit", "-q", "-m", message)

    def assert_refused(self, result, text):
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn(text, result.stderr)
        self.assertNotEqual(self.git("rev-parse", "-q", "--verify", "HEAD").returncode, 0)

    def test_approved_text_file_is_committed(self):
        self.approve("README.md")
        self.write("README.md")
        result = self.commit("README.md")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("log", "--format=%an %ae").stdout, "tester tester@test.invalid\n")

    def test_file_of_the_personal_folder_is_refused(self):
        for folder in ("my", "My"):
            path = f"{folder}/notes.md"
            self.approve(path)
            self.write(path)
            self.assert_refused(self.commit(path), f"{path}: personal folder")
            self.git("rm", "-q", "--cached", path)

    def test_unlisted_file_is_refused(self):
        self.write("notes.md")
        self.assert_refused(self.commit("notes.md"), "notes.md: not on the approved list")

    def test_symlink_is_refused(self):
        self.approve("link.md")
        os.symlink("README.md", os.path.join(self.repo, "link.md"))
        self.assert_refused(self.commit("link.md"), "link.md: symlink")

    def test_binary_file_is_refused(self):
        self.approve("data.json")
        for data in (b'{"a": "\x00"}\n', b'{"a": "\xff"}\n'):
            self.write("data.json", data)
            self.assert_refused(self.commit("data.json"), "data.json: binary file")

    def test_file_type_that_is_not_named_is_refused(self):
        for path in ("pack.zip", "letter.docx", "photo.png", "cv.pdf"):
            self.approve(path)
            self.write(path)
            self.assert_refused(self.commit(path), f"{path}: file type is not named")
            self.git("rm", "-q", "--cached", path)

    def test_nested_repo_entry_is_refused(self):
        self.approve("sub")
        self.git("update-index", "--add", "--cacheinfo",
                 "160000,1234567890123456789012345678901234567890,sub")
        self.assert_refused(self.commit(), "sub: nested repo entry")

    def test_edit_of_the_list_that_is_not_staged_approves_nothing(self):
        self.commit()
        self.approve("notes.md")
        self.write("notes.md")
        self.git("add", "-f", "notes.md")
        result = self.git("commit", "-q", "-m", "a change")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("notes.md: not on the approved list", result.stderr)

    def test_hook_says_that_the_scan_is_skipped(self):
        result = self.commit()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("scan with the private search list is skipped", result.stderr)

    def test_commit_with_a_planted_word_in_its_message_is_refused(self):
        self.plant()
        result = self.commit(message="A change by PLANTED-W.o.r.d")
        self.assert_refused(result, f"refused: commit message: {HIT}")
        self.assertNotIn("lanted", result.stderr, "the output holds no value of the list")

    def test_commit_with_a_planted_word_in_a_file_or_in_the_author_is_refused(self):
        self.plant()
        self.approve("README.md")
        self.write("README.md", f"By {WORD}.\n".encode())
        self.assert_refused(self.commit("README.md"), f"refused: README.md: {HIT}")
        self.write("README.md")
        self.git("add", "-f", "README.md")
        result = self.git("commit", "-q", "-m", "a change", "--author", f"{WORD} <tester@test.invalid>")
        self.assert_refused(result, f"refused: author: {HIT}")
        self.assertEqual(self.commit("README.md").returncode, 0)

    def test_push_scans_each_sent_commit(self):
        self.plant()
        remote = os.path.join(self.home, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", remote], env=self.env, check=True)
        self.assertEqual(self.commit().returncode, 0)
        self.assertEqual(self.git("commit", "-q", "--allow-empty", "--no-verify", "-m",
                                  f"By {WORD}").returncode, 0)
        self.assertEqual(self.git("commit", "-q", "--allow-empty", "-m", "a change").returncode, 0)
        result = self.git("push", "-q", remote, "main")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"(message): {HIT}", result.stderr)

    def test_message_with_a_session_link_or_trailer_is_refused(self):
        for line in ("Co-Authored-By: Claude <x@test.invalid>", "Claude-Session: abc",
                     "see claude.ai/code/session_abc"):
            self.assert_refused(self.commit(message=f"a change\n\n{line}"), "commit message")

    def test_push_runs_the_same_check_and_the_tests(self):
        remote = os.path.join(self.home, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", remote], env=self.env, check=True)
        self.approve("scripts/test_ok.py")
        self.write("scripts/test_ok.py",
                   b"import unittest\n\n\nclass T(unittest.TestCase):\n"
                   b"    def test_ok(self):\n        pass\n")
        self.assertEqual(self.commit("scripts/test_ok.py").returncode, 0)
        self.write("notes.md")
        self.git("add", "-f", "notes.md")
        self.assertEqual(self.git("commit", "-q", "--no-verify", "-m", "no hook").returncode, 0)
        # A later commit removes the file: the push still holds the commit with it.
        self.git("rm", "-q", "-f", "notes.md")
        self.assertEqual(self.git("commit", "-q", "-m", "remove").returncode, 0)
        result = self.git("push", "-q", remote, "main")
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn("notes.md: not on the approved list", result.stderr)
        result = self.git("push", "-q", remote, "main~2:refs/heads/main")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 1 test", result.stderr)

    def test_hooks_work_from_the_repo_alone(self):
        named = set()
        for path in sorted(os.listdir(os.path.join(ROOT, ".githooks"))):
            with open(os.path.join(ROOT, ".githooks", path), encoding="utf-8") as f:
                text = f.read()
            for word in DROPPED:
                self.assertNotIn(word, text, path)
            self.assertIsNone(OUTSIDE.search(text), path)
            named.update(re.findall(r"scripts/[\w.-]+", text))
        self.assertIn(RUN, named)
        for path in sorted(named):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)
        with open(os.path.join(ROOT, ".githooks", "pre-push"), encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines()[-1], f"exec python3 -B {RUN} </dev/null")


if __name__ == "__main__":
    unittest.main()
