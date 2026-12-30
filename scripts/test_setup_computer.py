#!/usr/bin/env python3
"""Tests of the computer step of setup (scripts/setup_computer.py) and of its two lists.

Each test works in an empty personal folder inside a new outer repo. A test that changes the
hooks or the allow rules gives the tool that new repo as its folder. No test installs a program,
and no test makes a request.

Run: python3 scripts/test_setup_computer.py
"""
import contextlib
import io
import json
import os
import re
import shlex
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
import setup_check  # noqa: E402
import setup_computer  # noqa: E402
import setup_state  # noqa: E402

COMMAND_FILE = os.path.join(ROOT, ".claude", "setup-text.md")
ALWAYS = ("jq", "pandoc", "pdfinfo", "playwright", "agent-browser", "crwl", "tmux", "node", "chktex", "latexmk")
HOOK_FILES = (".githooks/commit-msg", ".githooks/pre-commit", ".githooks/pre-push", "scripts/check_files.py",
              "scripts/scan.py", "scripts/scan-exceptions.json", "scripts/public-names.json",
              "examples/invented-values.json")


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.outer = os.path.join(self.top, "outer")
        self.my = os.path.join(self.outer, "my")
        os.makedirs(self.my)
        self.env = {**os.environ, "HOME": self.top, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": os.path.join(self.top, "gitconfig")}
        for folder in (self.outer, self.my):
            self.git(folder, "init", "--quiet")
        for name, value in (("user.name", "tester"), ("user.email", "tester@test.invalid")):
            self.git(self.outer, "config", name, value)
        for patch in (mock.patch.dict(os.environ, {**self.env, settings.VARIABLE: self.my}),
                      mock.patch.object(settings, "ROOT", self.outer)):
            patch.start()
            self.addCleanup(patch.stop)
        settings.set("computer.system", "linux")

    def git(self, folder, *args):
        return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, env=self.env)

    def run_command(self, *args):
        """The exit code of one command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = setup_computer.main(list(args))
        self.out = out.getvalue()
        return code

    def programs(self, *missing):
        """Each program of the list is there, but the named ones."""
        patch = mock.patch.object(setup_computer, "_there",
                                  lambda entry: None if entry["program"] in missing else "tool-" + entry["program"])
        patch.start()
        self.addCleanup(patch.stop)


class TheList(unittest.TestCase):
    def setUp(self):
        self.listed = setup_computer._data("dependencies.json")

    def test_it_holds_each_program_that_the_system_always_needs(self):
        always = [entry["program"] for group in ("programs", "user") for entry in self.listed[group] if entry["when"] == "always"]
        self.assertFalse(set(ALWAYS) - set(always))
        conditions = {entry["program"]: entry["when"] for group in ("programs", "user") for entry in self.listed[group]}
        self.assertEqual([conditions[name] for name in ("flock", "systemctl", "PyJWT", "pass-cli", "herdr")],
                         ["timer", "timer", "sheet", "pass-cli", "herdr"])

    def test_each_install_for_the_user_has_a_fixed_version_and_no_admin_rights(self):
        for entry in self.listed["user"]:
            packages = [word for command in entry["commands"] if "install" in command[1:] for word in command[command.index("install") + 1:]
                        if not word.startswith("-")]
            self.assertTrue(packages, entry["program"])
            for package in packages:
                self.assertRegex(package, r"(==|@)\d+\.\d+\.\d+$")
            for command in entry["commands"]:
                setup_computer._no_admin_rights(command)
        for line in self.listed["texlive_user"]["lines"]:
            setup_computer._no_admin_rights(line)

    def test_the_version_that_is_installed_is_new_enough_for_the_system(self):
        entry = next(entry for entry in self.listed["user"] if entry["program"] == "agent-browser")
        self.assertIn(f"agent-browser@{entry['at_least']}", entry["commands"][0])

    def test_a_command_with_admin_rights_is_refused(self):
        for command in (["sudo", "apt-get", "install", "x"], "cd x && sudo make install", "doas pkg_add x",
                        "sh -c 'sudo make install'", ["/" "usr/bin/sudo", "make"]):
            with self.assertRaises(setup_computer.ComputerError):
                setup_computer._no_admin_rights(command)

    def test_lualatex_is_there_only_with_the_file_of_its_package(self):
        # The program can be there with no font loader: the guide of an interview then gives no PDF.
        entry = next(entry for entry in self.listed["programs"] if entry["program"] == "lualatex")
        self.assertEqual((entry["apt"], entry["file"], entry.get("tex")), ("texlive-luatex", "luaotfload.sty", True))
        with mock.patch.object(setup_computer, "find", lambda name: "place-" + name):
            with mock.patch.object(setup_computer, "_has_language", lambda entry: False):
                self.assertIsNone(setup_computer._there(entry))
            with mock.patch.object(setup_computer, "_has_language", lambda entry: True):
                self.assertEqual(setup_computer._there(entry), "place-lualatex")

    def test_each_language_has_the_parts_that_the_tool_reads(self):
        for entry in self.listed["languages"]:
            self.assertEqual(sorted(entry), ["apt", "babel", "collection", "file", "names", "sample"])


class Help(unittest.TestCase):
    def test_each_example_of_the_help_has_the_form_that_its_command_takes(self):
        lines = setup_computer.__doc__.split("\nExamples:\n")[1].split("\n\n")[0].splitlines()
        commands = [shlex.split(line.split("  ", 2)[1])[1:] for line in lines]
        self.assertEqual([words[0] for words in commands], ["look", "install", "backup", "backup", "pdf", "pdf", "pdf"])
        for words in commands[:2]:
            self.assertEqual(setup_computer._options(words[1:]), (["timer"], True))
        self.assertTrue(setup_computer.language(commands[5][1]))
        self.assertFalse(setup_computer.language(commands[6][1]))  # it needs a line of text


class Look(Case):
    def test_all_there_saves_each_place_and_names_no_approval(self):
        self.programs()
        self.assertEqual(self.run_command("look"), 0)
        self.assertIn("missing: none", self.out)
        self.assertNotIn("approval", self.out)
        self.assertEqual(settings.get("computer.tools.pdflatex"), "tool-pdflatex")
        self.assertEqual(settings.get("computer.tools.crwl"), "tool-crwl")
        with self.assertRaises(settings.SettingsError):
            settings.get("computer.tools.flock")  # a program of a feature that was not chosen

    def test_missing_programs_give_one_admin_line_and_one_list_and_nothing_runs(self):
        self.programs("jq", "pdflatex", "crwl", "playwright")
        settings.set("profile.document_language", "Deutsch")
        with mock.patch.object(shutil, "which", lambda name, path=None: "x" if name == "apt-get" else None), \
                mock.patch.object(subprocess, "run", side_effect=AssertionError("look runs no command")):
            lines = setup_computer.look()
        admin = [line.strip() for line in lines if "apt-get" in line]
        self.assertEqual(len(admin), 1)
        self.assertRegex(admin[0], r"^sudo apt-get install -y jq texlive-latex-base .* texlive-lang-german$")
        text = "\n".join(lines)
        self.assertIn("approval 1", text)
        self.assertIn("approval 2", text)
        self.assertEqual(text.count("python3 -m venv .venv"), 1)
        self.assertEqual(text.count("playwright=="), 1)  # the install of the page reader holds it: no second line installs it
        self.assertIn("crawl4ai==", text)
        self.assertIn("look --no-admin", text)

    def test_with_no_admin_rights_tex_live_is_an_install_for_the_user(self):
        self.programs("pdflatex", "latexmk", "chktex")
        settings.set("profile.document_language", "German")
        with mock.patch.object(shutil, "which", lambda name, path=None: "x" if name == "apt-get" else None):
            text = "\n".join(setup_computer.look(no_admin=True))
        self.assertNotIn("sudo", text)
        self.assertIn("approval 1, the admin line: not needed", text)
        self.assertIn("install-tl", text)
        self.assertIn("collection-langgerman", text)

    def test_a_missing_part_of_latex_is_never_named_as_missing_none(self):
        settings.set("profile.document_language", "Deutsch")
        which = {"apt-get": lambda name, path=None: "x" if name in ("apt-get", "pdflatex") else None,
                 "brew": lambda name, path=None: "x" if name in ("brew", "pdflatex") else None}
        with mock.patch.object(setup_computer, "_has_language", lambda entry: False):
            self.programs()  # LaTeX is there, the package of the language is not
            for manager, words in (("apt-get", "apt-get install -y texlive-lang-german"), ("brew", "collection-langgerman of TeX Live")):
                with mock.patch.object(shutil, "which", which[manager]):
                    for no_admin in (False, True):
                        text = "\n".join(setup_computer.look(no_admin=no_admin))
                        self.assertIn(words, text, (manager, no_admin))
                        self.assertNotIn("missing: none", text)
        self.programs("latexmk")  # with no admin rights and with LaTeX there, the missing program is still named
        with mock.patch.object(shutil, "which", which["apt-get"]):
            text = "\n".join(setup_computer.look(no_admin=True))
        self.assertIn("apt-get install -y latexmk", text)
        self.assertNotIn("install-tl", text)

    def test_a_feature_adds_its_programs(self):
        self.programs("flock")
        with mock.patch.object(shutil, "which", lambda name, path=None: "x" if name == "apt-get" else None):
            self.assertNotIn("util-linux", "\n".join(setup_computer.look()))
            self.assertIn("util-linux", "\n".join(setup_computer.look(["timer"])))
        self.assertEqual(self.run_command("look", "no-such-feature"), 2)

    def test_an_older_browser_tool_of_the_user_does_not_count_and_stays_as_it_is(self):
        def program(version, *folder):
            path = os.path.join(self.top, *folder, "agent-browser")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write("#!/" f"bin/sh\necho 'agent-browser {version}'\n")
            os.chmod(path, 0o755)
            return path
        listed = setup_computer._data("dependencies.json")
        listed["programs"], listed["user"] = [], [entry for entry in listed["user"] if entry["program"] == "agent-browser"]
        own = program("0.34.0", "bin")
        with mock.patch.object(setup_computer, "_data", lambda name: listed), \
                mock.patch.dict(os.environ, {"PATH": os.path.dirname(own) + os.pathsep + os.defpath}):
            text = "\n".join(setup_computer.look())
            self.assertIn("a program of the user stays as it is", text)
            self.assertIn("npm install", text)
            self.assertNotIn("missing: none", text)
            with self.assertRaises(settings.SettingsError):
                settings.get("computer.tools.agent-browser")
            ours = program("99.0.0", "outer", "node_modules", ".bin")  # the install ran
            self.assertIn("missing: none", "\n".join(setup_computer.look()))
            self.assertEqual(settings.get("computer.tools.agent-browser"), ours)
            program("99.0.0", "bin")  # a program of the user that is new enough is taken
            setup_computer.look()
            self.assertEqual(settings.get("computer.tools.agent-browser"), own)

    def test_windows_stops_and_macos_says_not_tested(self):
        self.programs()
        settings.set("computer.system", "windows")
        for command in (["look"], ["install"], ["hooks"], ["rules"], ["backup", "none"], ["pdf"], ["browser"]):
            self.assertEqual(self.run_command(*command), 1, command)
            self.assertIn("Windows with no WSL is not supported", self.out)
        settings.set("computer.system", "macos")
        self.assertEqual(self.run_command("look"), 0)
        self.assertIn("built, not tested", self.out.splitlines()[0])

    def test_no_place_is_saved_before_the_personal_folder_has_its_repo(self):
        self.programs()
        shutil.rmtree(os.path.join(self.my, ".git"))
        self.assertEqual(self.run_command("look"), 1)
        self.assertIn("no repo of its own", self.out)


class Install(Case):
    def test_it_runs_the_installs_for_the_user_and_no_other_command(self):
        self.programs("crwl", "agent-browser")
        ran, given = [], []
        lines, failed = setup_computer.install(
            run=lambda argv, **more: ran.append(argv) or given.append(more) or subprocess.CompletedProcess(argv, 0))
        self.assertEqual((lines, failed), (["installed: crwl", "installed: agent-browser"], 0))
        self.assertEqual({more["env"]["NODE_DISABLE_COMPILE_CACHE"] for more in given}, {"1"})  # no cache in the temporary folder
        self.assertEqual(ran[0], ["python3", "-m", "venv", ".venv"])
        self.assertEqual(len(ran), 5)
        self.assertFalse([argv for argv in ran if set(argv) & set(setup_computer.ADMIN_WORDS)])

    def test_the_raw_output_of_an_installer_goes_to_the_log_and_a_warning_is_one_line(self):
        def noisy(argv, stdout, **more):
            stdout.write(b"Collecting a package\n" * 500)
            if argv[-1:] == ["install"]:  # the browser of the page reader, on a system with no library for it
                stdout.write(b"Host validation warning:\n    Host system is missing dependencies to run browsers.\n"
                             b"    at validateDependencies (index.js:1)\n")
            return subprocess.CompletedProcess(argv, 0)
        self.programs("crwl", "agent-browser")
        lines, failed = setup_computer.install(run=noisy)
        self.assertEqual(failed, 0)
        self.assertEqual(lines, [
            "installed: crwl",
            "  a warning of the installer: Host system is missing dependencies to run browsers.",
            "installed: agent-browser",
            "  a warning of the installer: Host system is missing dependencies to run browsers.",
            "You need to do nothing about a warning. A later part of this step starts the search browser: if a library is missing, "
            "that part names the one line to run. The whole output is in the file install.log of the folder my/logs/"])
        with open(os.path.join(settings.path("logs"), "install.log"), "rb") as f:
            self.assertGreater(len(f.read()), 1000)

    def test_the_output_of_a_real_command_does_not_reach_the_screen(self):
        listed = setup_computer._data("dependencies.json")
        listed["user"] = [{"program": "no-such-program", "when": "always", "commands": ["echo RAW; echo RAW >&2"]}]
        with mock.patch.object(setup_computer, "_data", lambda name: listed):
            self.assertEqual(setup_computer.install(), (["installed: no-such-program"], 0))
        with open(os.path.join(settings.path("logs"), "install.log"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("RAW\n"), 2)

    def test_a_failed_install_is_named_and_the_others_go_on(self):
        self.programs("crwl", "agent-browser")
        lines, failed = setup_computer.install(run=lambda argv, **more: subprocess.CompletedProcess(argv, argv[0] == "npm"))
        self.assertEqual((lines, failed), (["installed: crwl", "FAILED: agent-browser. The whole output is in the "
                                            "file install.log of the folder my/logs/"], 1))
        with mock.patch.object(subprocess, "run", lambda argv, **more: subprocess.CompletedProcess(argv, 1)):
            self.assertEqual(self.run_command("install"), 1)
        self.assertIn("FAILED: crwl", self.out)

    def test_a_failed_install_names_the_line_of_its_cause(self):
        for said, cause, network in (("Collecting\nERROR: Could not resolve host: files.example\nsee the log", "Could not resolve host", True),
                                     ("npm ERR! disk is full\nbye", "disk is full", False),
                                     ("using the proxy of the network\nerror: no space left", "no space left", False), ("only this", "only this", False), ("", "", False)):
            self.programs("crwl")

            def run(argv, stdout=None, **more):
                stdout.write(said.encode())
                return subprocess.CompletedProcess(argv, 1)
            text = "\n".join(setup_computer.install(run=run)[0])
            self.assertIn("FAILED: crwl", text)
            self.assertEqual("  the installer said: " in text, bool(cause))
            self.assertIn(cause, text)
            self.assertEqual("a fault of the network" in text, network, said)

    def test_with_no_admin_rights_it_runs_the_lines_of_tex_live_in_a_shell(self):
        self.programs()
        ran = []
        with mock.patch.object(setup_computer, "find", lambda program: None):
            lines, failed = setup_computer.install(no_admin=True, run=lambda argv, **more: ran.append(argv) or subprocess.CompletedProcess(argv, 0))
        self.assertEqual((lines, failed), (["installed: TeX Live for the user only"], 0))
        self.assertEqual(len(ran), 4)
        self.assertTrue(all(argv[:2] == ["sh", "-c"] for argv in ran))

    def test_an_admin_line_in_the_list_is_never_run(self):
        self.programs("crwl")
        listed = setup_computer._data("dependencies.json")
        listed["user"][0]["commands"] = [["sudo", "pip", "install", "x"]]
        with mock.patch.object(setup_computer, "_data", lambda name: listed):
            self.assertRaises(setup_computer.ComputerError, setup_computer.install, run=self.fail)


class Hooks(Case):
    def setUp(self):
        super().setUp()
        for path in HOOK_FILES:
            os.makedirs(os.path.dirname(os.path.join(self.outer, path)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, path), os.path.join(self.outer, path))
        with open(os.path.join(self.outer, "scripts", "approved-files.txt"), "w", encoding="utf-8") as f:
            f.write("".join(f"new\t{path}\n" for path in (*HOOK_FILES, "scripts/approved-files.txt")))

    def commit(self, message):
        self.git(self.outer, "add", "-f", *HOOK_FILES, "scripts/approved-files.txt")
        return self.git(self.outer, "commit", "--quiet", "-m", message)

    def test_the_hooks_are_turned_on_and_a_test_commit_is_refused(self):
        self.git(self.outer, "config", "--global", "core.hooksPath", os.path.join(self.top, "other-hooks"))
        self.assertEqual(self.run_command("hooks"), 0)
        for name in setup_computer.HOOKS:
            self.assertIn(f"hook {name}: on", self.out)
        self.assertIn("proven: git refused", self.out)
        self.assertEqual(self.git(self.outer, "config", "--local", "core.hooksPath").stdout.strip(), ".githooks")
        self.assertFalse([line for line in setup_check.guard() if "hook" in line])  # the check of setup agrees
        refused = self.commit(setup_computer.TRAILER)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("commit message refused", refused.stderr)
        self.assertNotEqual(self.git(self.outer, "rev-parse", "HEAD").returncode, 0)  # no commit was made
        self.assertEqual(self.commit("a change").returncode, 0)

    def test_a_hook_that_cannot_run_fails_the_command(self):
        os.chmod(os.path.join(self.outer, ".githooks", "pre-push"), 0o644)
        self.assertEqual(self.run_command("hooks"), 1)
        self.assertIn("the hook pre-push is missing or cannot run", self.out)

    def test_a_hook_that_refuses_nothing_fails_the_command(self):
        with open(os.path.join(self.outer, ".githooks", "commit-msg"), "w", encoding="utf-8") as f:
            f.write("#!/" "bin/sh\nexit 0\n")
        self.assertEqual(self.run_command("hooks"), 1)
        self.assertIn("did not refuse", self.out)


class Rules(Case):
    def local(self):
        target = os.path.join(self.outer, ".claude", "settings.local.json")
        if not os.path.exists(target):
            return None
        with open(target, encoding="utf-8") as f:
            return json.load(f)

    def test_the_list_never_holds_a_forbidden_act_and_no_wide_rule(self):
        purposes, shipped = setup_computer._rules()
        self.assertTrue(all(purpose["purpose"] and purpose["rules"] for purpose in purposes))
        self.assertEqual(len(shipped), len(set(shipped)))
        for rule in shipped:
            self.assertFalse([word for word in setup_computer.NEVER if word in rule.lower()], rule)
            self.assertRegex(rule, r"^(WebSearch|Bash\(python3 scripts[/][a-z_]+\.py( [a-z*]+)*\))$")
            for act in ("python3 scripts/setup_computer.py install", "python3 scripts/setup_computer.py rules write",
                        "python3 scripts/setup_computer.py rules off", "git push", "pip install x"):
                self.assertFalse(setup_check._covers(rule, act), rule)
        for script in re.findall(r"scripts[/][a-z_]+\.py", " ".join(shipped)):
            self.assertTrue(os.path.exists(os.path.join(ROOT, script)), script)

    def test_the_list_covers_each_command_of_a_search(self):
        _, shipped = setup_computer._rules()
        for command in setup_check.SEARCH_COMMANDS:
            self.assertTrue(any(setup_check._covers(rule, command) for rule in shipped), command)

    def test_the_list_covers_each_command_of_the_steps_of_setup(self):
        """A step of the main order asks no permission question for a tool of setup. The acts that the list
        never holds stay out: they keep their question."""
        _, shipped = setup_computer._rules()
        with open(COMMAND_FILE, encoding="utf-8") as f:
            steps = f.read().split("\n## /setup start\n")[1].split("\n## /setup timer\n")[0]
        # `setup_rules.py add` writes a rule of the user, which is stronger than a rule of the system: its question stays
        asked = ("python3 scripts/setup_computer.py install", "python3 scripts/setup_computer.py rules",
                 "python3 scripts/setup_rules.py add")
        commands = {found.group(0) for found in re.finditer(r"python3 scripts/setup_[a-z_]+\.py(?: [a-z][a-z-]*\b)?", steps)}
        self.assertTrue({f"python3 scripts/{name}.py" for name in ("setup_cv", "setup_region", "setup_limited", "setup_interview")}
                        <= {command.rsplit(" ", 1)[0] if command.count(" ") > 1 else command for command in commands})
        for command in sorted(commands):
            if command.startswith(asked) or "setup_cowork" in command or "setup_portfolio" in command:
                continue  # an install, the rules themselves, and the two optional parts
            covered = any(setup_check._covers(rule, text) for rule in shipped for text in (command, command + " x"))
            self.assertTrue(covered, command)

    def test_showing_the_rules_writes_no_file(self):
        self.assertEqual(self.run_command("rules"), 0)
        self.assertIn("the search and its limits:", self.out)
        self.assertIsNone(self.local())
        self.assertEqual(len(setup_check.not_covered()), len(setup_check.SEARCH_COMMANDS))

    def test_write_makes_the_file_and_off_removes_it(self):
        self.assertEqual(self.run_command("rules", "write"), 0)
        self.assertEqual(self.local(), {"permissions": {"allow": setup_computer._rules()[1]}})
        self.assertEqual(setup_check.not_covered(), [])
        self.assertEqual(self.run_command("rules", "write"), 0)  # a second write adds no rule twice
        self.assertEqual(len(self.local()["permissions"]["allow"]), len(setup_computer._rules()[1]))
        self.assertEqual(self.run_command("rules", "off"), 0)
        self.assertIn("is gone", self.out)
        self.assertIsNone(self.local())
        self.assertEqual(self.run_command("rules", "off"), 0)  # with no file there is nothing to remove
        self.assertNotIn("is gone", self.out)

    def test_a_rule_and_a_setting_of_the_user_stay(self):
        own = {"permissions": {"allow": ["Bash(ls)"], "deny": ["Read(x)"]}, "other": 1}
        os.makedirs(os.path.join(self.outer, ".claude"))
        with open(os.path.join(self.outer, ".claude", "settings.local.json"), "w", encoding="utf-8") as f:
            json.dump(own, f)
        self.assertEqual(self.run_command("rules", "write"), 0)
        self.assertEqual(self.local()["permissions"]["allow"][0], "Bash(ls)")
        self.assertEqual(self.run_command("rules", "off"), 0)
        self.assertEqual(self.local(), own)

    def test_a_file_that_cannot_be_read_is_not_changed(self):
        os.makedirs(os.path.join(self.outer, ".claude"))
        target = os.path.join(self.outer, ".claude", "settings.local.json")
        with open(target, "w", encoding="utf-8") as f:
            f.write("{not json")
        for act in ("write", "off"):
            self.assertEqual(self.run_command("rules", act), 1)
        with open(target, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{not json")


class Backup(Case):
    def test_a_folder_outside_is_saved_and_the_step_is_done(self):
        self.programs()
        self.run_command("look")
        folder = os.path.join(self.top, "copies")
        os.mkdir(folder)
        self.assertEqual(self.run_command("backup", folder), 0)
        self.assertEqual(settings.get("computer.backup_folder"), os.path.realpath(folder))
        self.assertIn("say to the user in one sentence that this folder is saved, with its full path", self.out)
        self.assertIn("cloud service", self.out)
        self.assertIn("one backup of the personal folder", self.out)
        self.assertIn("not encrypted", self.out)
        self.assertEqual(os.listdir(folder), [])  # the answer alone makes no backup
        self.assertNotIn(folder, self.out)
        state = lambda: {step: (state, missing) for step, state, _, missing in setup_state.steps()}["computer"]  # noqa: E731
        marks = ["setup-state.hooks_on", "setup-state.pdf_tested", "setup-state.browser_tested"]
        self.assertEqual(state(), ("started", marks))  # the look and the backup answer do not end the step
        with mock.patch.object(setup_computer, "hooks", lambda: ["passed"]), mock.patch.object(setup_computer, "pdf", lambda: "german"):
            self.assertEqual((self.run_command("hooks"), self.run_command("pdf")), (0, 0))
        self.assertEqual(state(), ("started", marks[2:]))
        with mock.patch.object(setup_computer, "browser", lambda: None):
            self.assertEqual(self.run_command("browser"), 0)
        self.assertEqual(state(), ("done", []))

    def test_a_part_that_fails_saves_no_day(self):
        def fails():
            raise setup_computer.ComputerError("it did not pass")
        with mock.patch.object(setup_computer, "hooks", fails), mock.patch.object(setup_computer, "browser", fails):
            self.assertEqual((self.run_command("hooks"), self.run_command("browser")), (1, 1))
        for mark in ("hooks_on", "browser_tested"):
            self.assertFalse(setup_state._kept("setup-state." + mark))

    def test_a_folder_inside_or_missing_is_refused(self):
        inside = os.path.join(self.outer, "copies")
        os.mkdir(inside)
        os.symlink(self.my, os.path.join(self.top, "link"))
        for folder in (inside, self.my, self.outer, os.path.join(self.top, "link"), os.path.join(self.top, "missing")):
            self.assertEqual(self.run_command("backup", folder), 1, folder)
        with self.assertRaises(settings.SettingsError):
            settings.get("computer.backup_folder")

    def test_a_path_in_the_windows_form_is_taken_as_a_path_in_the_linux_form(self):
        folder = os.path.join(self.top, "copies")
        os.mkdir(folder)
        asked = []

        def wslpath(command, **options):  # stands for the program wslpath of WSL
            asked.append(command)
            return subprocess.CompletedProcess(command, 0, folder + "\n", "")
        places = ("D" + ":\\Backups\\jobs", "d" + ":/Backups/jobs")  # joined from parts: no fixed path in a shared file
        with mock.patch.object(setup_computer.shutil, "which", lambda name: name), \
                mock.patch.object(setup_computer.subprocess, "run", wslpath):
            for place in places:
                self.assertEqual(self.run_command("backup", place), 0, place)
                self.assertEqual(settings.get("computer.backup_folder"), os.path.realpath(folder))
            self.assertEqual(self.run_command("backup", folder), 0)  # a path in the Linux form asks no program
        self.assertEqual(asked, [["wslpath", "-u", place] for place in places])
        empty = lambda command, **options: subprocess.CompletedProcess(command, 0, "\n", "")  # noqa: E731
        with mock.patch.object(setup_computer.shutil, "which", lambda name: name), \
                mock.patch.object(setup_computer.subprocess, "run", empty):
            self.assertEqual(self.run_command("backup", places[0]), 1)
            self.assertIn("the program wslpath gave no path", self.out)
        with mock.patch.object(setup_computer.shutil, "which", lambda name: None):  # no WSL: the message names the form
            self.assertEqual(self.run_command("backup", places[0]), 1)
        self.assertIn("the form of Linux", self.out)

    def test_the_setup_text_asks_for_the_backup_folder_and_searches_no_disk(self):
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            part = next(line for line in f if line.startswith("8. **The backup folder.**"))
        for words in ("Ask one question", "The user names the folder, not you", "Run no command that lists or searches a disk",
                      "propose no folder", "in the form of Windows", "in the form of Linux", "With 'none' there is no second copy",
                      "are lost", "I saved your backup folder: <the full path>", "get computer.backup_folder", "the first search of each day saves one copy", "`python3 scripts/backup.py`"):
            self.assertIn(words, part)

    def test_none_is_saved_with_a_warning(self):
        self.assertEqual(self.run_command("backup", "none"), 0)
        self.assertIn("WARNING", self.out)
        self.assertEqual(settings.get("computer.backup_folder"), "none")
        self.assertEqual(settings.check().count("invalid: computer.backup_folder"), 0)


@unittest.skipUnless(shutil.which("pdflatex") and shutil.which("pdftotext") and shutil.which("kpsewhich"), "LaTeX is not installed")
class TestPdf(Case):
    def has(self, name):
        return setup_computer._has_language(setup_computer.language(name))

    def test_it_compiles_in_the_language_of_the_cv(self):
        if not self.has("german"):
            self.skipTest("the German package of LaTeX is not installed")
        settings.set("profile.document_language", "Deutsch")
        self.assertEqual(self.run_command("pdf"), 0)
        self.assertIn("ngerman with no missing character", self.out)
        self.assertEqual(os.listdir(self.my).count("test.pdf"), 0)

    def test_each_listed_language_compiles_also_with_the_data_of_babel_alone(self):
        for entry in setup_computer._data("dependencies.json")["languages"]:
            with self.subTest(entry["babel"]):
                if not self.has(entry["babel"]):
                    self.skipTest("this LaTeX has no package and no data for the language")
                self.assertEqual(self.run_command("pdf", entry["babel"]), 0, self.out)

    def test_the_data_of_babel_are_enough_so_no_admin_line_names_the_package_of_the_language(self):
        entry = setup_computer.language("italian")
        for known, there in (((), False), (("italian.ldf",), True), (("babel-italian.tex",), True)):
            tool = os.path.join(self.top, "kpsewhich")
            with open(tool, "w", encoding="utf-8") as f:
                f.write(f"#!{sys.executable}\nimport sys\nsys.exit(sys.argv[1] not in {known!r})\n")
            os.chmod(tool, 0o700)
            with mock.patch.object(setup_computer, "find", lambda program: tool):
                self.assertEqual(setup_computer._has_language(entry), there, known)

    def test_a_letter_that_the_font_does_not_have_fails(self):
        self.assertEqual(self.run_command("pdf", "english", "日本"), 1)
        self.assertIn("the test PDF did not compile", self.out)

    def test_a_language_with_no_entry_needs_its_name_and_a_line(self):
        self.assertEqual(self.run_command("pdf"), 1)  # no language of the CV is saved
        self.assertEqual(self.run_command("pdf", "klingon"), 1)
        self.assertEqual(self.run_command("pdf", "klingon", "  "), 1)  # a line of spaces tests no letter
        self.assertIn("the list has no entry", self.out)
        self.assertEqual(self.run_command("pdf", "Not A Word", "x"), 1)
        self.assertEqual(self.run_command("pdf", "english", "A plain line"), 0)


class Browser(Case):
    def test_a_browser_that_reads_the_local_page_passes(self):
        seen = []

        def read(url, tool=None):
            seen.append((url, tool))
            with open(url[len("file://"):], encoding="utf-8") as f:
                return 200, url, f.read()
        with mock.patch.object(setup_computer, "find", lambda program: "tool-" + program):
            setup_computer.browser(read)
            self.assertTrue(seen[0][0].startswith("file://"))  # a local page: no request leaves the computer
            self.assertEqual(seen[0][1], "tool-crwl")
            for answer in ((403, "", ""), (200, "", "another page")):
                self.assertRaises(setup_computer.ComputerError, setup_computer.browser, lambda url, tool=None: answer)

            def no_browser(url, tool=None):
                raise OSError("x")
            self.assertRaises(setup_computer.ComputerError, setup_computer.browser, no_browser)

    def test_with_no_browser_the_command_says_what_to_run(self):
        with mock.patch.object(setup_computer, "find", lambda program: None):
            self.assertEqual(self.run_command("browser"), 1)
        self.assertIn("not installed: run `look`", self.out)


class CommandFile(unittest.TestCase):
    def test_the_computer_step_names_each_command_and_each_rule_of_the_step(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            text = f.read()
        step = text.split("## /setup computer")[1].split("## /setup cv")[0]
        for command in ("look", "look --no-admin", "install", "hooks", "rules", "rules write", "rules off", "backup none", "pdf", "browser"):
            self.assertIn(f"python3 scripts/setup_computer.py {command}", step)
        for words in ("You never run it", "After a clear yes", "with no question", "built, not tested",
                      "Never show a warning with no sentence that says what the user must do", "Windows with no WSL", "restart, then type `/setup`", "The allow rules", "cloud service"):
            self.assertIn(words, step)
        plugin = setup_computer._data("dependencies.json")["plugin"]
        self.assertEqual(plugin["licence"], "MIT")
        self.assertEqual(len(plugin["commands"]), 2)

    def test_the_tool_prints_its_usage_for_an_unknown_command(self):
        out = io.StringIO()
        with contextlib.redirect_stderr(out):
            self.assertEqual(setup_computer.main(["no-such"]), 2)
            self.assertEqual(setup_computer.main(["rules", "more"]), 2)
        self.assertIn("setup_computer.py look", out.getvalue())


if __name__ == "__main__":
    unittest.main()
