#!/usr/bin/env python3
"""Tests of the start step of setup (scripts/setup_start.py) and of the script of a text (scripts/text_script.py).

Each test works in an empty personal folder inside a new outer repo, so the guard is tested as a
user has it: the personal folder is a folder of the repo.

Run: python3 scripts/test_setup_start.py
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402
import text_script  # noqa: E402
import writes  # noqa: E402

COMMAND_FILE = os.path.join(ROOT, ".claude", "commands", "setup.md")
TOOL = [sys.executable, "-B", os.path.join(ROOT, "scripts", "setup_start.py")]
RUSSIAN = "Руководитель склада в Москве, опыт работы пять лет"
JAPANESE = "倉庫の管理者を募集しています"
GERMAN = "Lagerleiter in Musterstadt, fünf Jahre Erfahrung"


def answer(method, **status):
    """A stand-in for the program claude: its status names this method."""
    return lambda *args, **more: subprocess.CompletedProcess(args, 0, json.dumps({"authMethod": method, "email": "x", **status}), "")


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.outer = os.path.join(self.top, "outer")
        self.my = os.path.join(self.outer, "my")
        os.mkdir(self.outer)
        self.git(self.outer, "init", "--quiet")
        old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if old is None else os.environ.update({settings.VARIABLE: old}))

    def git(self, folder, *args, **more):
        return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, **more)

    def run_command(self, *args):
        """The exit code of one command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = setup_start.main(list(args))
        self.out = out.getvalue()
        return code

    def write(self, name, text="x\n"):
        with open(os.path.join(self.my, name), "w", encoding="utf-8") as f:
            f.write(text)
        return os.path.join(self.my, name)


class Login(Case):
    def test_a_key_in_the_environment_stops_setup(self):
        for name in setup_start.KEY_VARIABLES:
            self.assertEqual(setup_start.login({name: "x"}, answer("claude.ai")), "key")

    def test_the_method_of_the_program_decides(self):
        self.assertEqual(setup_start.login({}, answer("claude.ai")), "plan")
        self.assertEqual(setup_start.login({}, answer("api_key")), "key")

    def test_no_answer_of_the_program_is_not_known(self):
        def missing(*args, **more):
            raise FileNotFoundError
        self.assertEqual(setup_start.login({}, missing), "not known")
        self.assertEqual(setup_start.login({}, answer(None)), "not known")
        self.assertEqual(setup_start.login({}, answer("none", loggedIn=False)), "not known")
        self.assertEqual(setup_start.login({}, lambda *a, **m: subprocess.CompletedProcess(a, 1, "no JSON", "")), "not known")

    def test_a_session_with_an_api_key_stops_with_the_message_and_writes_nothing(self):
        for name in setup_start.KEY_VARIABLES:
            code, written = writes.run([*TOOL, "login"], self.my, env={name: "x"})
            self.assertEqual((code, written), (1, []))
        with mock.patch.object(setup_start, "login", lambda: "key"):
            self.assertEqual(self.run_command("login"), 1)
        self.assertEqual(self.out, setup_start.STOP + "\n")
        self.assertFalse(os.path.exists(self.my))

    def test_a_plan_and_an_unknown_login_go_on(self):
        for kind in ("plan", "not known"):
            with mock.patch.object(setup_start, "login", lambda: kind):
                self.assertEqual(self.run_command("login"), 0)


class Guard(Case):
    def test_under_an_empty_home_folder_a_commit_in_the_personal_folder_ends_with_exit_0(self):
        code, written = writes.run([*TOOL, "repo"], self.my)
        self.assertEqual((code, writes.outside(written)), (0, []))
        self.write("profile.json")
        home = os.path.join(self.top, "home")
        os.mkdir(home)
        empty = {"PATH": os.environ["PATH"], "HOME": home, "GIT_CONFIG_NOSYSTEM": "1"}
        self.assertEqual(self.git(self.my, "add", "profile.json", env=empty).returncode, 0)
        self.assertEqual(self.git(self.my, "commit", "--quiet", "-m", "a record", env=empty).returncode, 0)
        self.assertEqual(self.git(self.my, "log", "--format=%an %ae", env=empty).stdout, "setup setup@localhost\n")

    def test_a_forced_add_from_the_outer_repo_stages_nothing(self):
        self.assertEqual(self.run_command("repo"), 0)
        self.write("profile.json")
        self.git(self.outer, "add", "-f", "my/profile.json")  # before the first record
        self.assertEqual(self.git(self.outer, "ls-files", "--stage").stdout, "")
        self.git(self.my, "add", "profile.json")
        self.assertEqual(self.git(self.my, "commit", "--quiet", "-m", "a record").returncode, 0)
        self.write("facts.md")
        self.git(self.outer, "add", "-f", "my/profile.json", "my/facts.md")  # and after it
        self.assertEqual(self.git(self.outer, "ls-files", "--stage").stdout, "")
        self.assertEqual(self.git(self.outer, "status", "--porcelain", "--", "my/profile.json").stdout, "")

    def test_the_identity_is_local_and_the_outer_repo_gets_none(self):
        self.run_command("repo")
        for name, value in setup_start.IDENTITY.items():
            self.assertEqual(self.git(self.my, "config", "--local", name).stdout.strip(), value)
            self.assertEqual(self.git(self.outer, "config", "--local", name).stdout, "")

    def test_a_repo_that_is_there_is_kept_with_its_records(self):
        self.run_command("repo")
        self.write("profile.json")
        self.git(self.my, "add", "profile.json")
        self.git(self.my, "commit", "--quiet", "-m", "a record")
        self.assertEqual(self.run_command("repo"), 0)
        self.assertEqual(self.git(self.my, "rev-list", "--count", "HEAD").stdout, "1\n")

    def test_when_git_makes_no_repo_the_outer_repo_gets_no_identity(self):
        failed = subprocess.CompletedProcess([], 1, b"", b"")
        with mock.patch.object(setup_start.subprocess, "run", lambda *a, **m: failed):
            self.assertEqual(self.run_command("repo"), 1)
        self.assertEqual(self.git(self.outer, "config", "--local", "user.name").stdout, "")

    def test_no_answer_is_saved_before_the_repo_exists(self):
        for args in (("system",), ("script", "cv", GERMAN), ("off", "CYRILLIC")):
            self.assertEqual(self.run_command(*args), 1)
            self.assertIn("setup_start.py repo", self.out)
        self.assertFalse(os.path.exists(self.my))

    def test_linux_under_windows_is_its_own_system(self):
        for name, release, found in (("Linux", "6.1 Microsoft", "wsl"), ("Linux", "6.1.0", "linux"),
                                     ("Darwin", "23.0", "macos"), ("Windows", "11", "windows")):
            with mock.patch.object(setup_start.platform, "system", lambda: name), \
                    mock.patch.object(setup_start.platform, "release", lambda: release):
                self.assertEqual(setup_start.system(), found)

    def test_the_start_step_is_done_with_its_seven_parts(self):
        self.run_command("repo")
        self.assertEqual(self.run_command("system"), 0)
        self.assertIn(settings.get("computer.system"), ("linux", "wsl", "macos", "windows"))
        self.run_command("script", "cv", GERMAN)
        settings.set("profile.person.country", "DE")
        settings.set("profile.places", "Musterstadt, remote")
        settings.set("profile.document_language", "German")
        self.assertEqual(next(state for step, state, _, _ in setup_state.steps() if step == "start"), "started")
        settings.set("profile.chat_language", "German")  # the last part: a session after a restart reads it
        self.assertEqual(next(state for step, state, _, _ in setup_state.steps() if step == "start"), "done")


class Script(Case):
    def setUp(self):
        super().setUp()
        self.run_command("repo")

    def test_the_script_of_most_letters_is_the_script_of_the_text(self):
        for text, name in ((GERMAN, "LATIN"), (RUSSIAN, "CYRILLIC"), (JAPANESE, "CJK"), ("Ελληνικά", "GREEK"),
                           ("العربية", "ARABIC"), ("한국어", "HANGUL"), ("中文", "CJK"), ("Ｄｅｕｔｓｃｈ", "LATIN"),
                           (RUSSIAN + " SAP", "CYRILLIC"), ("2030 - 12", None), ("", None)):
            self.assertEqual(text_script.main_script(text), name)

    def test_the_script_of_the_cv_is_saved_and_another_script_gives_exit_3(self):
        self.assertEqual(self.run_command("script", "cv", self.write("cv.txt", GERMAN)), 0)
        self.assertEqual((self.out, settings.get("profile.document_script")), ("script: LATIN\n", "LATIN"))
        self.assertEqual(self.run_command("script", "cv", RUSSIAN), 3)
        self.assertEqual(settings.get("profile.document_script"), "CYRILLIC")
        self.assertNotIn(RUSSIAN[:10], self.out)

    def test_the_script_of_a_language_is_found_and_not_saved(self):
        self.assertEqual(self.run_command("script", "language", "日本語"), 3)
        self.assertIn("script: CJK\n", self.out)
        self.assertEqual(self.run_command("script", "language", "Português"), 0)
        self.assertFalse(os.path.exists(settings.path("profile")))

    def test_a_docx_file_is_read_and_a_file_with_no_text_is_refused(self):
        path = os.path.join(self.my, "cv.docx")
        with zipfile.ZipFile(path, "w") as f:
            f.writestr("word/document.xml", f"<w:document><w:t>{RUSSIAN}</w:t></w:document>")
        self.assertEqual(self.run_command("script", "cv", path), 3)
        self.assertEqual(self.run_command("script", "cv", self.write("bad.docx", "no archive")), 1)
        self.assertEqual(self.run_command("script", "cv", "2030"), 1)
        self.assertNotIn(self.my, self.out)

    def test_a_pdf_with_no_reader_asks_for_the_text(self):
        with mock.patch.object(setup_start.shutil, "which", lambda name: None):
            self.assertEqual(self.run_command("script", "cv", self.write("cv.pdf")), 1)
        self.assertIn("in place of the file", self.out)

    def test_the_switch_is_a_list_and_latin_is_never_off(self):
        self.assertIsNone(text_script.off(RUSSIAN))  # with no switch, nothing is refused
        self.assertEqual(self.run_command("off", "CYRILLIC"), 0)
        self.run_command("off", "CJK")
        self.run_command("off", "CJK")
        self.assertEqual(settings.get(text_script.FIELD), ["CYRILLIC", "CJK"])
        for name in ("LATIN", "cyrillic", "A B", ""):
            self.assertEqual(self.run_command("off", name), 1)
        self.assertEqual(settings.check().count("invalid: profile.scripts_off"), 0)

    def test_an_ad_mainly_in_a_script_that_is_off_has_a_reason(self):
        self.run_command("off", "CYRILLIC")
        self.assertIn("CYRILLIC", text_script.off(RUSSIAN))
        self.assertIn("CYRILLIC", text_script.off(RUSSIAN + " SAP, Excel"))
        self.assertIsNone(text_script.off(GERMAN))
        self.assertIsNone(text_script.off(GERMAN + " (Москва)"))  # some words only: the ad is not mainly in the script
        self.assertIsNone(text_script.off(JAPANESE))  # another script, and it is not off
        self.assertIsNone(text_script.off(""))
        markup = '<div class="job-description-text"><p style="margin: 0">' + RUSSIAN + "&nbsp;</p></div>"
        self.assertIn("CYRILLIC", text_script.off(markup))  # the names of the tags are no words of the ad
        self.assertEqual(text_script.main_script("カー"), "CJK")  # the long vowel mark of Japanese


class CommandFile(unittest.TestCase):
    def setUp(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            self.text = f.read()

    def test_the_login_check_is_the_first_act_of_setup(self):
        first = self.text.index("python3 scripts/setup_start.py login")
        self.assertLess(first, self.text.index("python3 scripts/setup_state.py status"))

    def test_the_repo_is_made_before_the_first_answer_is_saved(self):
        start = self.text[self.text.index("## /setup start"):self.text.index("## /setup computer")]
        made = start.index("python3 scripts/setup_start.py repo")
        for command in ("setup_start.py system", "setup_start.py script cv", "settings.py set", "my/documents"):
            self.assertLess(made, start.index(command), command)

    def test_each_command_of_the_command_file_is_a_command_of_the_script(self):
        for command in ("login", "repo", "system", "script cv", "script language", "off"):
            self.assertIn(f"python3 scripts/setup_start.py {command}", self.text)
            self.assertIn(f"setup_start.py {command}", setup_start.__doc__)


if __name__ == "__main__":
    unittest.main()
