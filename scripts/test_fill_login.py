#!/usr/bin/env python3
"""Tests of the login helper (scripts/fill_login.js).

The first tests need Node.js only, and no browser: the default makes a new account with no yes, with the
switch of the new accounts off no account is made without the yes of the user, and with no password
manager in the computer file the helper does nothing. Each makes a new
personal folder with a fake password manager that leaves a mark when it is called.

The last test runs scripts/test_fill_login.js: the helper on local login pages in a browser. It needs
the package playwright and its browser, and it is skipped with a message when one of them is missing.
Its cases run in SHARDS runs side by side, each with its own browser. The variable FILL_LOGIN_TEST_BROWSER
names another browser: with the program of a Firefox, the same cases run there, with no package. A Firefox that
the system finds on Linux gets the cases too, without that variable.

Run: python3 scripts/test_fill_login.py
"""
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import system  # noqa: E402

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

    def test_a_firefox_that_does_not_answer_or_takes_no_control_session_needs_no_package(self):
        for key in ("password_manager", "password_vault"):
            self.save(f"computer.tools.{key}", self.manager)
        self.save(system.KEYS["form_program"], os.path.join(os.sep + "bin", system.FIREFOX_COMMANDS[0]))
        with open(self.manager, "w", encoding="utf-8") as f:  # an item with a login
            f.write("#!" + "/".join(("", "usr", "bin", "env")) + " node\n"
                    "console.log(JSON.stringify({item: {content: {content: {Login: {email: 'a', password: 'b', urls: ['portal.example']}}}}}));\n")

        # A stand-in for the form tool: the helper asks it to give the browser back, and no program of the user is called.
        tool, calls = os.path.join(self.home, "tool"), os.path.join(self.home, "calls")
        with open(tool, "w", encoding="utf-8") as f:
            f.write("#!" + "/".join(("", "usr", "bin", "env")) + " node\n"
                    f"require('fs').appendFileSync({calls!r}, process.env.AGENT_BROWSER_SESSION + ' ' + process.argv.slice(2) + '\\n');\n"
                    "console.log('9.9.9');\n")
        os.chmod(tool, 0o755)
        self.save("computer.tools.agent-browser", tool)

        class Port(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 - the name is the interface
                self.send_response(400)
                self.end_headers()
                self.wfile.write(system.FIREFOX_SIGN.encode())

            def log_message(self, *args):
                pass
        done = self.helper("Some Item", "--port", "1")
        self.assertEqual((done.stdout, done.stderr), ("failed: no-browser\n", ""))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Port)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join()))
        done = self.helper("Some Item", "--port", str(server.server_address[1]))
        self.assertIn((done.stdout, done.stderr), (("failed: no-browser\n", ""), ("failed: old-node\n", "")))
        if "old-node" not in done.stdout:
            with open(calls, encoding="utf-8") as f:
                self.assertIn(f"form-browser-{server.server_address[1]} close\n", f.read())

    def test_the_words_of_firefox_on_its_port_are_the_same_in_both_languages(self):
        with open(os.path.join(ROOT, "scripts", "firefox_page.js"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn(f"SIGN = '{system.FIREFOX_SIGN}', PAGE = '{system.FIREFOX_PAGE}'", text)

    def test_the_helper_on_local_login_pages(self):
        self.pages()

    def test_the_helper_on_local_login_pages_in_firefox(self):
        found = next(filter(system.is_firefox, system.browsers("linux")), None)
        if not found:
            self.skipTest("this computer has no Firefox of Linux that can do the work")
        self.pages(FILL_LOGIN_TEST_BROWSER=found)

    def pages(self, **more):
        def run(shard):
            env = {**os.environ, "SHARD": f"{shard}/{SHARDS}", **more}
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
