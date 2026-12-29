#!/usr/bin/env python3
"""Tests of the update and of the look for a new version: scripts/update.py and CHANGELOG.md.

Each test makes two repos in a temporary folder: a source repo with the files of
this folder as its first version, and a clone of it with an example person as its
personal folder. The source repo then gets a second version, and the update runs
in the clone. The look asks a bare repo in the temporary folder, or a server of the
test on this computer. No repo of the test has a remote on another computer.

Run: python3 scripts/test_update.py
"""
import datetime as dt
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import update  # noqa: E402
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


class Case(unittest.TestCase):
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

    def update(self, *args, **env):
        done = subprocess.run([*UPDATE, *args], cwd=self.clone, env={**QUIET, writes.VARIABLE: self.my, **env},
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


class UpdateTest(Case):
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
        # Each command but pull only reads this folder. init and --git-dir are for the repo of the look in the temporary folder.
        self.assertEqual(sorted(set(calls)), ["--git-dir", "diff", "for-each-ref", "init", "merge-base", "pull", "remote",
                                              "rev-parse", "status"])

    def test_an_argument_that_the_tool_does_not_know_starts_no_update(self):
        self.release()
        self.assertEqual(self.update("lok")[0], 2)
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), self.first)


class LookTest(Case):
    """The look for a new version. The remote of the clone is a bare repo in the temporary folder."""

    LINE = 'A new version is there: "second version". Type /update to take it.\n'

    def setUp(self):
        super().setUp()
        self.bare = os.path.join(os.path.dirname(self.source), "remote.git")
        git(self.source, "clone", "-q", "--bare", self.source, self.bare)
        git(self.clone, "remote", "set-url", "origin", self.bare)

    def release(self):
        super().release()
        git(self.source, "push", "-q", self.bare, "main")

    def state(self):
        with open(os.path.join(self.my, "setup-state.json"), encoding="utf-8") as f:
            return json.load(f)

    def files(self):
        """Each file of the clone with its bytes, its git folder included, and the personal folder left out."""
        found = {}
        for base, folders, names in os.walk(self.clone):
            if base == self.clone:
                folders.remove("my")
            for name in names:
                with open(os.path.join(base, name), "rb") as f:
                    found[os.path.join(base, name)] = f.read()
        return found

    def test_a_clone_that_is_behind_gets_one_line_a_day_and_no_file_of_the_repo_changes(self):
        self.release()
        before, state = self.files(), self.state()
        self.assertEqual(self.update("look"), (0, self.LINE))
        self.assertEqual(self.files(), before)
        self.assertEqual(self.state(), {**state, "update_looked": dt.date.today().isoformat()})
        self.assertEqual(self.update("look"), (0, ""))  # the second look of the day
        with mock.patch.dict(os.environ, {writes.VARIABLE: self.my}):
            settings.set("setup-state.update_looked", "2030-06-01")
        self.assertEqual(self.update("look"), (0, self.LINE))  # the next day

    def test_the_look_writes_only_its_day(self):
        self.release()
        code, found = writes.run([*UPDATE, "look"], self.my, repo=self.clone)
        self.assertEqual((code, found), (0, [("my", "setup-state.json")]))

    def test_a_clone_with_the_newest_version_or_with_a_commit_on_top_of_it_gets_no_line(self):
        self.assertEqual(self.update("look"), (0, ""))
        self.assertIn("update_looked", self.state())  # it asked
        with mock.patch.dict(os.environ, {writes.VARIABLE: self.my}):
            settings.clear("setup-state.update_looked")
        git(self.clone, "commit", "-q", "--allow-empty", "-m", "a commit of the user")
        self.assertEqual(self.update("look"), (0, ""))

    def test_with_nothing_to_ask_there_is_no_line_and_no_day(self):
        self.release()
        state = self.state()
        git(self.clone, "checkout", "-q", "--detach")
        self.assertEqual(self.update("look"), (0, ""))  # no branch
        git(self.clone, "checkout", "-q", "-b", "own")
        self.assertEqual(self.update("look"), (0, ""))  # a branch with no upstream
        git(self.clone, "checkout", "-q", "main")
        git(self.clone, "remote", "remove", "origin")
        self.assertEqual(self.update("look"), (0, ""))  # no remote
        self.assertEqual(self.state(), state)

    def test_no_personal_folder_and_a_file_that_cannot_be_read_give_no_line(self):
        self.release()
        gone = os.path.join(self.clone, "no-such-folder")
        self.assertEqual(self.update("look", **{writes.VARIABLE: gone}), (0, ""))
        self.assertFalse(os.path.exists(gone))
        for name in ("setup-state.json", "profile.json"):
            with open(os.path.join(self.my, name), "w", encoding="utf-8") as f:
                f.write("no json")
            self.assertEqual(self.update("look"), (0, ""), name)

    def test_the_user_switches_the_look_off_and_a_session_of_a_script_has_none(self):
        self.release()
        state = self.state()
        self.assertEqual(self.update("look", **{update.NO_LOOK: "1"}), (0, ""))
        with mock.patch.dict(os.environ, {writes.VARIABLE: self.my}):
            settings.set("profile.update_look", "off")
        self.assertEqual(self.update("look"), (0, ""))
        self.assertEqual(self.state(), state)

    def test_a_remote_that_is_gone_or_does_not_answer_gives_no_line_in_time_and_the_day_counts(self):
        with socket.create_server(("127.0.0.1", 0)) as silent:  # it takes the connection and never answers
            git(self.clone, "remote", "set-url", "origin", f"git://127.0.0.1:{silent.getsockname()[1]}/repo")
            start = time.monotonic()
            self.assertEqual(self.update("look"), (0, ""))
            took = time.monotonic() - start
            self.assertGreater(took, update.SECONDS - 1)
            self.assertLess(took, update.SECONDS + 2)
        start = time.monotonic()
        self.assertEqual(self.update("look"), (0, ""))  # the look of this day is done
        self.assertLess(time.monotonic() - start, 2)
        with mock.patch.dict(os.environ, {writes.VARIABLE: self.my}):
            settings.clear("setup-state.update_looked")
        git(self.clone, "remote", "set-url", "origin", self.bare + "-gone")
        self.assertEqual(self.update("look"), (0, ""))

    def test_a_remote_that_wants_a_login_asks_the_user_for_nothing(self):
        asked = []

        class Login(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.headers.get("Authorization"))
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="test"')
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Login)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        git(self.clone, "remote", "set-url", "origin", f"http://127.0.0.1:{server.server_port}/repo.git")
        mark, window = os.path.join(self.my, "asked"), os.path.join(os.path.dirname(self.clone), "window")
        with open(window, "w", encoding="utf-8") as f:
            f.write(f"#!{sys.executable}\nopen({mark!r}, 'w').close()\nprint('x')\n")
        os.chmod(window, 0o700)
        self.assertEqual(self.update("look", GIT_ASKPASS=window, SSH_ASKPASS=window), (0, ""))
        self.assertNotIn("update_looked", self.state())  # no answer: the next session looks again
        self.assertEqual(asked, [None])  # one request, and no second one with a login
        self.assertFalse(os.path.exists(mark))

    def test_the_hook_shows_the_line_on_the_screen_of_the_user_and_gives_it_to_the_assistant(self):
        self.release()
        code, out = self.update("look", "--hook")
        line = self.LINE.strip()  # the program shows systemMessage to the user itself
        self.assertEqual((code, json.loads(out)), (0, {
            "systemMessage": line, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": line}}))
        self.assertEqual(self.update("look", "--hook"), (0, ""))  # the second look of the day

    def test_the_settings_of_the_agent_program_run_the_look_at_the_start_of_a_session(self):
        with open(os.path.join(ROOT, ".claude", "settings.json"), encoding="utf-8") as f:
            entry, = json.load(f)["hooks"]["SessionStart"]
        hook, = entry["hooks"]
        self.assertEqual(hook["command"], 'python3 -B "$CLAUDE_PROJECT_DIR/scripts/update.py" look --hook')
        self.assertGreater(hook["timeout"], update.SECONDS)  # the look ends by itself before the program stops it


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
