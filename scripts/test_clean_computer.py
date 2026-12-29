#!/usr/bin/env python3
"""Tests of the clean-computer command: the clone, the empty home folder, the order of the steps.

No test here runs the real steps: a small repo with stand-in scripts takes
their place. The real run is the command python3 scripts/clean_computer.py.

Run: python3 scripts/test_clean_computer.py
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import clean_computer  # noqa: E402

OWN = (("copy",), ("library",))  # the steps that are no script of scripts/
# A stand-in script: it writes its name, its arguments, its variables and the names in the home folder.
STAND_IN = """import json, os, sys
with open(os.path.join(os.environ["HOME"], "..", "log"), "a") as f:
    f.write(json.dumps([os.path.basename(sys.argv[0]), sys.argv[1:], dict(os.environ),
                        sorted(os.listdir(os.environ["HOME"])), os.path.isdir("my")]) + "\\n")
if sys.argv[1:2] == ["repo"]:
    os.mkdir("my")
sys.exit(FAIL)
"""


class RunTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source, self.folder = os.path.join(folder.name, "source"), os.path.join(folder.name, "run")
        os.mkdir(self.folder)
        self.write("examples/person-de/profile.json", "{}")
        self.write("examples/person-de/computer.json", "{}")
        self.write("examples/person-de/sections/a.tex", "a")
        for name in {step[0] for step in clean_computer.STEPS if step not in OWN}:
            self.write(f"scripts/{name}", STAND_IN.replace("FAIL", "0"))

    def write(self, path, text):
        path = os.path.join(self.source, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def run_it(self):
        git = ["git", "-C", self.source, "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "--no-verify", "-m", "t"]):
            subprocess.run(git + args, check=True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = clean_computer.run(self.source, self.folder)
        try:
            with open(os.path.join(self.folder, "log"), encoding="utf-8") as f:
                log = [json.loads(line) for line in f]
        except OSError:
            log = []
        return code, out.getvalue(), log

    def test_each_step_runs_in_its_order_in_the_clone(self):
        code, out, log = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertIn("PASS", out)
        steps = [step for step in clean_computer.STEPS if step not in OWN]
        self.assertEqual([(name, *args) for name, args, *_ in log], [tuple(step) for step in steps])
        self.assertEqual(clean_computer.STEPS[-4:], (("setup_check.py",), ("setup_sources.py", "start"), ("library",), ("run_tests.py",)))

    @unittest.skipUnless(importlib.util.find_spec("ensurepip"), "needs the package that makes a Python environment")
    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, clean_computer.LIBRARY)), "needs the optional part")
    def test_the_library_goes_into_the_environment_of_the_clone_also_with_a_python_that_refuses_packages(self):
        repo, home = os.path.join(self.folder, "repo"), os.path.join(self.folder, "home")
        os.mkdir(home)
        for name in ("scripts", "optional", "regions"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(repo, name))
        shutil.copytree(os.path.join(ROOT, "examples", "person-de"), os.path.join(repo, "my"))
        env = {"PATH": os.environ["PATH"], "HOME": home}
        done = subprocess.run([sys.executable, "-B", "scripts/setup_sources.py", "start"], cwd=repo, env=env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        # A Python that refuses each package outside a project environment: the setting of the installer for this.
        self.assertEqual(clean_computer.library(repo, self.folder, {**env, "PIP_REQUIRE_VIRTUALENV": "1"}), 0)
        shown = subprocess.run([sys.executable, "-B", os.path.join(clean_computer.LIBRARY, "install_script_reader.py")],
                               cwd=repo, env=env, capture_output=True, text=True)
        self.assertEqual(shown.stdout.strip(), "installed")

    def test_a_command_gets_the_path_and_the_new_home_folder_only(self):
        with mock.patch.dict(os.environ, {"AFMAJ_MY": "elsewhere", "GIT_CONFIG_GLOBAL": "elsewhere"}):
            _, _, log = self.run_it()
        home = os.path.join(self.folder, "home")
        for _, _, env, _, _ in log:
            self.assertEqual(os.path.realpath(env.pop("HOME")), os.path.realpath(home))
            self.assertEqual(env.pop("PATH"), os.environ["PATH"])
            self.assertEqual([name for name in env if not name.startswith(("LC_", "__"))], [])
        self.assertEqual(log[0][3], [])  # the home folder is empty at the first step

    def test_the_clone_has_no_personal_folder_before_setup_and_no_remote(self):
        _, _, log = self.run_it()
        self.assertFalse(log[0][4])
        remote = subprocess.run(["git", "-C", os.path.join(self.folder, "repo"), "remote"], capture_output=True, text=True)
        self.assertEqual(remote.stdout, "")

    def test_the_files_of_the_example_person_are_copied_but_not_the_file_of_the_computer(self):
        self.run_it()
        my = os.path.join(self.folder, "repo", "my")
        self.assertTrue(os.path.isfile(os.path.join(my, "profile.json")))
        self.assertTrue(os.path.isfile(os.path.join(my, "sections", "a.tex")))
        self.assertFalse(os.path.exists(os.path.join(my, "computer.json")))

    def test_a_failed_step_stops_the_run_with_exit_1(self):
        self.write("scripts/setup_check.py", STAND_IN.replace("FAIL", "1"))
        code, out, log = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("FAILED: setup_check.py: exit 1", out)
        self.assertNotIn("PASS", out)
        self.assertEqual(log[-1][0], "setup_check.py")

    def test_a_clone_with_a_personal_folder_fails(self):
        self.write("my/profile.json", "{}")
        code, out, log = self.run_it()
        self.assertEqual((code, log), (1, []))
        self.assertIn("personal folder", out)


class ArgumentsTest(unittest.TestCase):
    def test_a_wrong_argument_gives_exit_2(self):
        for args in (["--other"], ["a", "b"]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(clean_computer.main(args), 2)

    def test_no_container_program_gives_exit_2(self):
        with mock.patch.dict(os.environ, {"PATH": ""}), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(clean_computer.main(["--container"]), 2)

    def test_the_container_run_has_an_init_process_and_no_network(self):
        with mock.patch("container_tests.program", return_value="tool"), \
                mock.patch("container_tests.build", return_value=True) as build, \
                mock.patch("subprocess.run") as run:
            run.return_value.returncode = 0
            self.assertEqual(clean_computer.main(["--container", "repo"]), 0)
        build.assert_called_once_with("tool", os.path.abspath("repo"))
        command = run.call_args[0][0]
        self.assertIn("--init", command)
        self.assertEqual(command[command.index("--network") + 1], "none")

    def test_each_failed_container_run_gives_exit_1(self):
        with mock.patch("container_tests.program", return_value="tool"), \
                mock.patch("container_tests.build", return_value=True), \
                mock.patch("subprocess.run") as run:
            run.return_value.returncode = 125
            self.assertEqual(clean_computer.main(["--container"]), 1)


if __name__ == "__main__":
    unittest.main()
