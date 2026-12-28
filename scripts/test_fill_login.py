#!/usr/bin/env python3
"""Tests of the login helper (scripts/fill_login.js).

The first tests need Node.js only, and no browser: the default makes a new account with no yes, with the
switch of the new accounts off no account is made without the yes of the user, and with no password
manager in the computer file the helper does nothing. Each makes a new
personal folder with a fake password manager that leaves a mark when it is called.

The last test runs scripts/test_fill_login.js: the helper on local login pages in a browser. It needs
the package playwright and its browser, and it is skipped with a message when one of them is missing.
Its cases run in SHARDS runs side by side, each with its own browser.

Run: python3 scripts/test_fill_login.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402

HELPER = os.path.join(ROOT, "scripts", "fill_login.js")
PAGES_TEST = os.path.join(ROOT, "scripts", "test_fill_login.js")
PERSON = os.path.join(ROOT, "examples", "person-de")
SITE = "https://portal.example/register"
SHARDS = 4
SKIPPED = 3  # the exit of the pages test when the package or the browser is missing


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.my = os.path.join(folder.name, "my")
        self.home = os.path.join(folder.name, "home")
        self.mark = os.path.join(folder.name, "called")
        os.makedirs(self.home)
        shutil.copytree(os.path.join(PERSON, "region"), os.path.join(self.my, "region"))
        shutil.copy(os.path.join(PERSON, "profile.json"), self.my)
        # The fake password manager: each call leaves the mark. Its first line is joined from parts.
        self.manager = os.path.join(folder.name, "manager")
        with open(self.manager, "w", encoding="utf-8") as f:
            f.write("#!" + "/".join(("", "usr", "bin", "env")) + " node\n"
                    "require('fs').writeFileSync(process.env.FAKE_MARK, 'called');\n")
        os.chmod(self.manager, 0o755)

    def save(self, key, value):
        with unittest.mock.patch.dict(os.environ, {settings.VARIABLE: self.my}):
            settings.set(key, value)

    def helper(self, *args):
        env = {**os.environ, "HOME": self.home, settings.VARIABLE: self.my, "FAKE_MARK": self.mark}
        return subprocess.run(["node", HELPER, *args], env=env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120)

    CREATE = ("--create", "Some Item", "--url", SITE, "--email", "someone@portal.example")

    def went_on(self, done):
        """The helper did not stop for a yes: it called the password manager, or it found no browser package."""
        self.assertNotIn("ask-user", done.stdout)
        self.assertTrue(os.path.exists(self.mark) or done.stdout == "failed: no-playwright\n")

    def test_the_default_makes_a_new_account_with_no_yes_of_the_user(self):
        self.save("computer.tools.password_manager", self.manager)
        self.save("computer.tools.password_vault", "Portals")
        self.went_on(self.helper(*self.CREATE))  # the profile has no field apply.accounts
        self.save("profile.apply.accounts", "on")
        self.went_on(self.helper(*self.CREATE))

    def test_a_yes_for_another_host_is_refused_with_each_value_of_the_switch(self):
        self.save("computer.tools.password_manager", self.manager)
        self.save("computer.tools.password_vault", "Portals")
        for yes in (("--yes", ""), ("--yes", "other.example"), ("--yes", "example"), ("--yes", SITE)):
            with self.subTest(yes=yes):
                done = self.helper(*self.CREATE, *yes)
                self.assertEqual((done.stdout, done.stderr, done.returncode), ("failed: ask-user\n", "", 1))
                self.assertFalse(os.path.exists(self.mark))

    def test_with_the_switch_off_a_new_account_is_not_made_without_the_yes_of_the_user(self):
        self.save("computer.tools.password_manager", self.manager)
        self.save("computer.tools.password_vault", "Portals")
        self.save("profile.apply.accounts", "off")
        for yes in ((), ("--yes", ""), ("--yes", "other.example"), ("--yes", "example"), ("--yes", SITE)):
            with self.subTest(yes=yes):
                done = self.helper(*self.CREATE, *yes)
                self.assertEqual((done.stdout, done.stderr, done.returncode), ("failed: ask-user\n", "", 1))
                self.assertFalse(os.path.exists(self.mark))  # the password manager was not called: no item, no login
        # With the yes for the host of the site the helper goes on: it calls the password manager.
        self.went_on(self.helper(*self.CREATE, "--yes", "portal.example"))

    def test_the_yes_belongs_to_a_new_account_only(self):
        done = self.helper("Some Item", "--yes", "portal.example")
        self.assertEqual((done.stdout, done.stderr, done.returncode), ("failed: usage\n", "", 2))

    def test_with_no_password_manager_the_helper_does_nothing(self):
        for saved in ((), ("password_manager",), ("password_vault",)):
            with self.subTest(saved=saved):
                if os.path.exists(os.path.join(self.my, "computer.json")):
                    os.remove(os.path.join(self.my, "computer.json"))
                for name in saved:
                    self.save(f"computer.tools.{name}", self.manager)
                done = self.helper("Some Item")
                self.assertEqual((done.stdout, done.stderr, done.returncode), ("failed: no-manager\n", "", 1))
                self.assertFalse(os.path.exists(self.mark))

    def test_the_helper_on_local_login_pages(self):
        def run(shard):
            env = {**os.environ, "SHARD": f"{shard}/{SHARDS}"}
            return subprocess.run(["node", PAGES_TEST], env=env, capture_output=True, text=True,
                                  stdin=subprocess.DEVNULL, timeout=1500)

        with ThreadPoolExecutor(SHARDS) as pool:
            runs = list(pool.map(run, range(SHARDS)))
        if any(done.returncode == SKIPPED for done in runs):
            self.skipTest(runs[0].stdout.strip())
        for done in runs:
            failed = [line for line in done.stdout.splitlines() if not line.startswith("ok ")]
            self.assertEqual((done.returncode, failed[:-1]), (0, []), done.stdout[-3000:])
            self.assertTrue(failed[-1].startswith("all passed"))


if __name__ == "__main__":
    unittest.main()
