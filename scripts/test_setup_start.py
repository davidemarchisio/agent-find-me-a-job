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
import run_metrics  # noqa: E402
import settings  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402
import text_script  # noqa: E402
import writes  # noqa: E402

COMMAND_FILE = os.path.join(ROOT, ".claude", "setup-text.md")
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
        away = mock.patch.dict(os.environ)  # no test reads the record of the session that runs it
        away.start()
        self.addCleanup(away.stop)
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)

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

    def test_the_measure_of_setup_starts_with_the_message_of_the_user_that_started_it(self):
        logs = os.path.join(self.top, "projects")
        os.makedirs(os.path.join(logs, "a-folder"))
        rows = [("user", "2030-06-01T07:00:00Z", "another work of this session"),
                ("user", "2030-06-01T08:00:00Z", "<command-name>/setup</command-name>"),
                ("user", "2030-06-01T08:05:00Z", "<command-name>/setup</command-name>")]
        for sid, some in (("one", rows), ("two", rows[:1])):  # with no command, the first message counts
            with open(os.path.join(logs, "a-folder", f"{sid}.jsonl"), "w", encoding="utf-8") as f:
                f.write('{"type": "summary"}\nno JSON\n')
                f.writelines(json.dumps({"type": kind, "timestamp": when, "message": {"content": text}}) + "\n" for kind, when, text in some)
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.top, "CLAUDE_CODE_SESSION_ID": "two"}):
            self.assertEqual(run_metrics.began(), "2030-06-01T07:00:00Z")
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.top, "CLAUDE_CODE_SESSION_ID": "one"}):
            self.assertEqual(self.run_command("repo"), 0)
            self.assertEqual(run_metrics.local(settings.get("setup-state.started")), run_metrics.local("2030-06-01T08:00:00Z"))
            settings.set("setup-state.started", "2030-05-01T08:00:00Z")
            self.assertEqual(self.run_command("repo"), 0)  # a repo that is there keeps its start
        self.assertEqual(setup_state.since(), "2030-05-01T08:00:00Z")

    def test_with_no_record_of_a_session_the_measure_starts_with_the_first_record(self):
        self.assertEqual(self.run_command("repo"), 0)
        self.assertIsNone(setup_state.since())
        self.write("profile.json")
        self.git(self.my, "add", "profile.json")
        self.git(self.my, "commit", "--quiet", "-m", "a record")
        self.assertEqual(setup_state.since(), self.git(self.my, "log", "--format=%cI").stdout.strip())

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
        self.assertEqual((self.out.splitlines()[0], settings.get("profile.document_script")), ("script: LATIN", "LATIN"))
        self.assertEqual(self.run_command("script", "cv", RUSSIAN), 3)
        self.assertEqual(settings.get("profile.document_script"), "CYRILLIC")
        self.assertNotIn(RUSSIAN[:10], self.out)

    def test_the_language_of_the_cv_is_named_or_said_to_be_not_known(self):
        for text, name in (
                ("Leitung des Lagers mit zwei Schichten. Verantwortlich für die Planung und den Bestand der Kunden.", "German"),
                ("Led the warehouse with two shifts. Responsible for the planning and the stock of all customers.", "English"),
                ("Responsável pela logística da empresa. Gestão dos pedidos e das entregas para os clientes.", "Portuguese"),
                ("Responsabile della logistica in azienda. Gestione degli ordini e delle consegne per i clienti.", "Italian"),
                ("Responsable de logística en la empresa. Gestión de los pedidos y de las entregas para clientes.", None),
                ("Leiding over het magazijn met twee ploegen. Verantwoordelijk voor de planning en de voorraad.", None),
                ("Responsable logistique dans une entreprise de transport, avec la gestion des commandes.", None),
                # a short CV of lists has few common words: a clear lead over the next language decides
                (open(os.path.join(ROOT, "examples", "person-de", "documents", "cv.txt"), encoding="utf-8").read(), "German"),
                ("Como jefe de almacén dirijo un equipo de 25 personas en dos turnos. Soy responsable de la planificación y "
                 "del control de las existencias en el almacén. Con un sistema nuevo se han reducido los errores.", None),
                ("Som lagerchef leder jeg et team på 25 medarbejdere i to skift. Jeg har ansvar for planlægning og for "
                 "lageret. Uddannelse i logistik på skolen i Aarhus. Det er en god arbejdsplads.", None),
                ("Lagerleiter, Musterstadt. Schichtplanung, Inventur.", None)):
            self.assertEqual(setup_start.language(text), name, text)
        self.assertEqual(self.run_command("script", "cv", "Lagerleiter"), 0)
        self.assertEqual(self.out.splitlines()[1], "language: not known. Read the first lines of the text to name it")
        self.assertEqual(self.run_command("script", "language", "Deutsch"), 0)
        self.assertEqual(self.out, "script: LATIN\n")  # the name of a language needs no line for its language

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


class TakeFile(Case):
    """The CV file of the user goes into the folder of the documents with one command."""
    def test_the_file_is_copied_for_the_user_only_and_the_source_stays(self):
        source = os.path.join(self.top, "Lebenslauf alt.pdf")
        with open(source, "wb") as f:
            f.write(b"%PDF the old CV")
        self.assertEqual(self.run_command("take", source), 1)  # no repo of the personal folder yet: nothing is saved
        self.assertFalse(os.path.exists(self.my))
        self.run_command("repo")
        self.assertEqual(self.run_command("take", source), 0)
        target = os.path.join(self.my, "documents", "Lebenslauf alt.pdf")
        self.assertEqual(self.out, f"copied: {target}\nthe personal folder is here: {self.my}\n")
        with open(target, "rb") as f:
            self.assertEqual(f.read(), b"%PDF the old CV")
        self.assertEqual(os.stat(target).st_mode & 0o777, 0o600)
        self.assertTrue(os.path.exists(source))
        self.assertEqual(self.run_command("take", source), 0)  # the same file a second time changes nothing
        with open(source, "wb") as f:
            f.write(b"another file with the same name")
        self.assertEqual(self.run_command("take", source), 1)
        self.assertIn("a file with this name is in the folder of the documents already", self.out)
        with open(target, "rb") as f:
            self.assertEqual(f.read(), b"%PDF the old CV")

    def test_a_path_with_no_file_is_refused_and_a_path_of_windows_is_changed_on_wsl(self):
        self.run_command("repo")
        self.assertEqual(self.run_command("take", os.path.join(self.top, "nothing.pdf")), 1)
        self.assertIn("no file at this path", self.out)
        with mock.patch("builtins.open", side_effect=PermissionError("no")):  # a file that this user cannot read
            self.assertEqual(self.run_command("take", __file__), 1)
        self.assertIn("the file cannot be copied", self.out)
        source = os.path.join(self.top, "cv.txt")
        with open(source, "w", encoding="utf-8") as f:
            f.write(GERMAN)
        windows = "\\".join(("C:", "Users", "x", "cv.txt"))
        done = subprocess.CompletedProcess([], 0, stdout=source + "\n")
        with mock.patch.object(setup_start.shutil, "which", lambda name: name), \
                mock.patch.object(setup_start.subprocess, "run", lambda *args, **more: done):
            self.assertEqual(self.run_command("take", windows), 0)
        self.assertTrue(os.path.isfile(os.path.join(self.my, "documents", "cv.txt")))

    def test_the_start_step_names_the_command(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            text = f.read()
        start = text[text.index("## /setup start"):text.index("## /setup computer")]
        self.assertIn("python3 scripts/setup_start.py take", start)
        self.assertNotIn("Copy the file into the folder", start)


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class AgentProgram(Case):
    """The hooks and the plugins of the user's own agent program that run in this folder too."""
    def files(self, user=None, local=None):
        home, root = os.path.join(self.top, "home"), os.path.join(self.top, "root")
        for folder, name, data in ((home, "settings.json", user), (root, "settings.local.json", local)):
            os.makedirs(os.path.join(folder, ".claude"), exist_ok=True)
            if data is not None:
                with open(os.path.join(folder, ".claude", name), "w", encoding="utf-8") as f:
                    f.write(data if isinstance(data, str) else json.dumps(data))
        return home, root

    def test_two_lines_give_the_counts_and_say_that_the_user_does_nothing(self):
        hook = [{"hooks": [{"type": "command", "command": "true"}]}]
        home, root = self.files({"hooks": {"Stop": hook, "SessionStart": hook}, "enabledPlugins": {"notes@shop": True}})
        first, second = setup_start.agent(home, root).split("\n")
        self.assertIn("hooks for 2 events and 1 plugin of your own", first)
        self.assertIn("a hook is a command that your agent program starts by itself", first)
        self.assertTrue(second.startswith("You need to do nothing."), second)
        self.assertIn('"show my hooks"', second)
        for word in ("SessionStart", "notes@shop", "enabledPlugins", "disableAllHooks", "settings.local.json"):
            self.assertNotIn(word, first + second)  # the names and the switch come only when the user asks

    def test_the_names_of_the_hooks_and_the_plugins_come_on_request_and_nothing_is_changed(self):
        hook = [{"hooks": [{"type": "command", "command": "true"}]}]
        user = {"hooks": {"Stop": hook, "SessionStart": hook, "PreToolUse": []},
                "enabledPlugins": {"notes@shop": True, "old@shop": False, "draw@shop": True}}
        home, root = self.files(user, {"enabledPlugins": {"draw@shop": False}})
        before = [_read(os.path.join(folder, ".claude", name))
                  for folder, name in ((home, "settings.json"), (root, "settings.local.json"))]
        line = setup_start.agent(home, root, names=True)
        self.assertNotIn("\n", line)
        self.assertIn("2 hook events (SessionStart, Stop)", line)
        self.assertIn("1 plugin (notes@shop)", line)  # a plugin that is off for this folder is not named
        for part in ("Setup changes none of them", "costs context", '"enabledPlugins": {"NAME": false}',
                     '"disableAllHooks": true', ".claude/settings.local.json", "write guard"):
            self.assertIn(part, line)
        self.assertEqual(before, [_read(os.path.join(folder, ".claude", name))
                                  for folder, name in ((home, "settings.json"), (root, "settings.local.json"))])

    def test_no_hook_and_no_plugin_is_one_short_line(self):
        for user, local in ((None, None), ({"hooks": {"Stop": []}, "enabledPlugins": {"old@shop": False}}, None),
                            ({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "true"}]}]}}, {"disableAllHooks": True}),
                            ({"hooks": {"Stop": "no list"}, "enabledPlugins": ["no", "mapping"]}, {"hooks": 3})):
            home, root = self.files(user, local)
            self.assertEqual(setup_start.agent(home, root), setup_start.NO_AGENT_PARTS)
            shutil.rmtree(home)
            shutil.rmtree(root)

    def test_a_hook_of_the_local_settings_file_of_this_folder_is_named_too(self):
        hook = [{"hooks": [{"type": "command", "command": "true"}]}]
        home, root = self.files({"hooks": {"Stop": hook}}, {"hooks": {"Stop": hook, "PreToolUse": hook}})
        self.assertIn("2 hook events (PreToolUse, Stop)", setup_start.agent(home, root, names=True))

    def test_a_settings_file_that_cannot_be_read_is_said_and_setup_goes_on(self):
        home, root = self.files("{not json")
        self.assertIn("not checked", setup_start.agent(home, root))
        with mock.patch.object(setup_start, "agent", lambda names=False: "the names" if names else "the line"):
            self.assertEqual(self.run_command("agent"), 0)
            self.assertEqual(self.out, "the line\n")
            self.assertEqual(self.run_command("agent", "names"), 0)
            self.assertEqual(self.out, "the names\n")
        self.assertFalse(os.path.exists(self.my))  # the command needs no personal folder and makes none

    def test_the_start_step_says_the_line_and_the_docs_name_the_cost(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            text = f.read()
        start = text[text.index("## /setup start"):text.index("## /setup computer")]
        self.assertIn("python3 scripts/setup_start.py agent`", start)
        self.assertIn('When the user types "show my hooks", run `python3 scripts/setup_start.py agent names`', start)
        self.assertIn("Switch none of them off yourself", start)
        with open(os.path.join(ROOT, "docs", "limits-cost-privacy.md"), encoding="utf-8") as f:
            self.assertIn("A hook or a plugin of your own agent program runs in this folder too", f.read())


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
        for command in ("login", "repo", "system", "agent", "take", "script cv", "script language", "off"):
            self.assertIn(f"python3 scripts/setup_start.py {command}", self.text)
            self.assertIn(f"setup_start.py {command}", setup_start.__doc__)


if __name__ == "__main__":
    unittest.main()
