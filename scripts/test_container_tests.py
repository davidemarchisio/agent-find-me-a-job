#!/usr/bin/env python3
"""Tests of the container command: the choice of the program and the fixed versions.

No test here starts a container. The container run itself is the command
python3 scripts/container_tests.py.

Run: python3 scripts/test_container_tests.py
"""
import contextlib
import io
import json
import os
import re
import stat
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import container_tests  # noqa: E402


class ProgramTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        patch = mock.patch.dict(os.environ, {"PATH": self.folder})
        patch.start()
        self.addCleanup(patch.stop)

    def plant(self, name, code):
        """A program with this name that ends with this exit code."""
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!%s\nimport sys\nsys.exit(%d)\n" % (sys.executable, code))
        os.chmod(path, stat.S_IRWXU)

    def test_no_program_gives_none_and_exit_2(self):
        self.assertIsNone(container_tests.program())
        with mock.patch("sys.stderr"):
            self.assertEqual(container_tests.main(), 2)

    def test_a_program_whose_engine_does_not_answer_is_passed_over(self):
        first, second = container_tests.PROGRAMS[:2]
        self.plant(first, 1)
        self.assertIsNone(container_tests.program())
        self.plant(second, 0)
        self.assertEqual(container_tests.program(), second)

    def test_the_first_program_that_answers_is_taken(self):
        for name in container_tests.PROGRAMS:
            self.plant(name, 0)
        self.assertEqual(container_tests.program(), container_tests.PROGRAMS[0])


class FixedVersionsTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, container_tests.FILE), encoding="utf-8") as f:
            # One command for each entry: a line that ends with "\" goes on.
            self.commands = [line for line in f.read().replace("\\\n", " ").splitlines()
                             if line.strip() and not line.startswith("#")]

    def test_the_base_image_is_named_by_its_digest(self):
        bases = [line for line in self.commands if line.startswith("FROM ")]
        self.assertEqual(len(bases), 1)
        self.assertRegex(bases[0], r"^FROM [\w./-]+@sha256:[0-9a-f]{64}$")

    def test_the_packages_come_from_the_archive_of_one_day(self):
        days = [line for line in self.commands if re.match(r"ARG SNAPSHOT=\d{8}T\d{6}Z$", line)]
        self.assertEqual(len(days), 1)
        # The sources change to the archive of the day before the first package call.
        uses = [number for number, line in enumerate(self.commands)
                if "$SNAPSHOT" in line and "sources" in line]
        calls = [number for number, line in enumerate(self.commands) if "apt-get" in line]
        self.assertTrue(uses and calls)
        self.assertLess(uses[0], calls[0])

    def test_each_latex_package_of_the_dependency_list_is_installed(self):
        with open(os.path.join(ROOT, "scripts", "dependencies.json"), encoding="utf-8") as f:
            listed = json.load(f)["programs"]
        packages = {word for entry in listed if entry.get("tex") for word in entry["apt"].split()}
        # The guide of an interview is made with LuaLaTeX: its package is no part of the others.
        self.assertIn("texlive-luatex", packages)
        installed = set(" ".join(line for line in self.commands if "apt-get install" in line).split())
        self.assertEqual(packages - installed, set())


class RunTest(unittest.TestCase):
    def test_the_container_has_an_init_process_and_no_network(self):
        # With no init process a test process that was ended stays in the process table.
        self.assertIn("--init", container_tests.RUN)
        self.assertEqual(container_tests.RUN[container_tests.RUN.index("--network") + 1], "none")

    def test_the_container_runs_the_one_command_of_all_tests_so_the_tests_of_optional_run_too(self):
        with open(os.path.join(ROOT, container_tests.FILE), encoding="utf-8") as f:
            last = [line for line in f.read().splitlines() if line.startswith("CMD ")]
        self.assertEqual(last, ['CMD ["python3", "-B", "scripts/run_tests.py", "-v"]'])
        self.assertEqual(container_tests.RUN[-1], container_tests.IMAGE)  # no other command in the place of that one
        import run_tests
        with mock.patch.object(run_tests.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="")) as run, \
                mock.patch.dict(os.environ), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run_tests.main(ROOT, verbose=True), 0)
        calls = [call.args[0] for call in run.call_args_list]
        self.assertEqual({call[call.index("-s") + 1] for call in calls}, set(run_tests.folders(ROOT)))  # scripts/, and each folder of optional/ that is there
        self.assertIn("test_container_tests.py", [call[call.index("-p") + 1] for call in calls])
        self.assertTrue(all(call[-1] == "-v" for call in calls))


if __name__ == "__main__":
    unittest.main()
