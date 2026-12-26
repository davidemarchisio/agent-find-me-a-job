#!/usr/bin/env python3
"""The proof that the base install does not need this folder.

The test copies each shared file of the repo to a temporary folder, with no file of the
folder `optional`. It makes a git repo of the copy, because some tests of the base install
ask git for the shared files. Then it runs there the whole test suite of the base install,
and it asks setup for the switches of the optional part: there are none.

The run takes as long as the test suite itself.
Run: python3 optional/restricted-sources/test_base_install.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run(*command, cwd, **more):
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL, **more)


class BaseInstall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.copy = os.path.join(folder.name, "copy")
        listed = run("git", "ls-files", "-co", "--exclude-standard", "-z", cwd=ROOT).stdout.split("\0")
        for path in filter(None, listed):
            if not path.startswith("optional/") and os.path.isfile(os.path.join(ROOT, path)):
                os.makedirs(os.path.dirname(os.path.join(cls.copy, path)), exist_ok=True)
                shutil.copy2(os.path.join(ROOT, path), os.path.join(cls.copy, path))
        # The copy is its own repo: no variable of a git hook may lead it back to this one.
        cls.env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        for command in (("init", "-q"), ("add", "-A")):
            done = run("git", *command, cwd=cls.copy, env=cls.env)
            assert done.returncode == 0, done.stderr

    def test_the_copy_holds_the_base_install_and_not_this_folder(self):
        self.assertFalse(os.path.exists(os.path.join(self.copy, "optional")))
        self.assertTrue(os.path.isfile(os.path.join(self.copy, "scripts", "setup_sources.py")))

    def test_the_whole_test_suite_of_the_base_install_passes(self):
        done = run(sys.executable, "-B", "-m", "unittest", "discover", "-s", "scripts", "-p", "test_*.py",
                   cwd=self.copy, env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        self.assertRegex(done.stderr, r"Ran \d{3,} tests")

    def test_setup_shows_no_switch_for_these_readers(self):
        with tempfile.TemporaryDirectory() as my:
            with open(os.path.join(my, "profile.json"), "w", encoding="utf-8") as f:
                json.dump({"format": 1, "person": {"country": "DE"}, "targets": {"titles": ["Nurse"]}, "regions": ["north"]}, f)
            env = {**self.env, "AFMAJ_MY": my}
            tool = (sys.executable, "-B", os.path.join("scripts", "setup_sources.py"))
            self.assertEqual(run(*tool, "start", cwd=self.copy, env=env).returncode, 0)
            shown = run(*tool, "optional", "north", cwd=self.copy, env=env)
            self.assertEqual((shown.returncode, shown.stdout.strip()), (0, "The optional part has no reader for this pack: no switch."))
            refused = run(*tool, "optional", "north", "linkedin", "api", "on", cwd=self.copy, env=env)
            self.assertEqual(refused.returncode, 1)
            self.assertIn("no switch", refused.stderr)


if __name__ == "__main__":
    unittest.main()
