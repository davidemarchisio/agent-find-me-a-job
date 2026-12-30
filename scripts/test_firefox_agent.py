#!/usr/bin/env python3
"""The tests of the search agents in Firefox: the copy, the proof of the block of local files, the start and the stop.

A small program stands in for Firefox, and another one for the browser tool. No test starts an installed browser,
and each one writes below its own temporary folder only.
Run: python3 scripts/test_firefox_agent.py
"""
import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import firefox_agent  # noqa: E402
import settings  # noqa: E402
import system  # noqa: E402

NAME = system.FIREFOX_COMMANDS[0]
# It answers on its port as Firefox does. Its arguments: --no-remote --remote-debugging-port PORT --profile FOLDER about:blank
BROWSER = """#!{python}
import http.server, sys
class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        self.send_response(400); self.end_headers()
        self.wfile.write({sign!r} if self.path == "/{page}" else b"")
http.server.HTTPServer(("127.0.0.1", int(sys.argv[3])), Page).serve_forever()
"""
# It keeps the address of its tab in a file, one for each port. FAULTS names what the browser of a port does wrong.
TOOL = """#!{python}
import os, re, sys, urllib.error, urllib.request
if "--version" in sys.argv: sys.exit(print("agent-browser 99.0.0"))
if sys.argv[1] == "close": sys.exit()
port, verb, *rest = sys.argv[2:]
place, fault = os.path.join({folder!r}, "tab-" + port), {faults!r}.get(int(port))
class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args): return None
def go(url, by):
    if url.startswith("view-source:"):
        return "Navigation failed" if fault != "source" else tab(url)
    if url.lower().startswith("file:"):
        return "Navigation failed: Error: NS_ERROR_BLOCKED_BY_POLICY" if fault not in (by, url) else tab(url)
    if url.startswith("about:"): return tab(url)
    try: urllib.request.build_opener(Stay).open(url)
    except urllib.error.HTTPError as answer: return go(answer.headers["Location"], "redirect")
    return tab(url)
def tab(url):
    open(place, "w").write(url)
def now(): return open(place).read()
if verb == "open": said = go(rest[0], "open")
elif verb == "get": said = print(now())
else:
    to = re.search('id="%s" href="([^"]*)"' % rest[0][1:], urllib.request.urlopen(now()).read().decode())[1]
    if to[0] == "/": said = tab(now().rsplit("/", 1)[0] + to) if fault != "dead" else None
    else: said = tab(to) if fault == rest[0][1:] + " link" else None
if said: sys.exit(said)
"""


def write(place, text, mode=0o644):
    os.makedirs(os.path.dirname(place), exist_ok=True)
    with open(place, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(place, mode)
    return place


def read(place):
    with open(place, encoding="utf-8") as f:
        return f.read()


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = os.path.realpath(folder.name)
        self.my, self.app = os.path.join(self.folder, "my"), os.path.join(self.folder, "app")
        self.profiles = os.path.join(self.my, "browser-profiles")
        os.mkdir(self.my)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        self.program = self.install()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.first = min(probe.getsockname()[1], 65536 - system.BLOCK)
        for key, value in ((system.KEYS["program"], self.program), (system.KEYS["first"], str(self.first)), (system.KEYS["profiles"], self.profiles)):
            settings.set(key, value)
        self.tool()

    def install(self, build="1", app=None, version="156.0"):
        app = app or self.app
        write(os.path.join(app, "application.ini"), f"[App]\nVersion={version}\nBuildID={build}\n")
        return write(os.path.join(app, NAME), BROWSER.format(python=sys.executable, sign=system.FIREFOX_SIGN.encode(), page=system.FIREFOX_PAGE), 0o755)

    def tool(self, faults=None):
        settings.set(f"computer.tools.{system.TOOL}", write(os.path.join(self.folder, "tools", system.TOOL),
                                                            TOOL.format(python=sys.executable, folder=self.folder, faults=faults or {}), 0o755))

    def copies(self):
        return sorted(name for name in os.listdir(self.profiles) if name.startswith(firefox_agent.COPY))


class CopyTest(Case):
    def policy(self, program):
        return json.loads(read(os.path.join(os.path.dirname(program), "distribution", "policies.json")))["policies"]

    def test_the_agents_get_a_copy_that_blocks_local_files_and_the_program_of_the_user_stays_as_it_is(self):
        before = sorted(os.listdir(self.app))
        program, *options = firefox_agent.start(self.first)
        self.assertTrue(program.startswith(self.profiles + os.sep))
        self.assertEqual(read(program), read(self.program))
        self.assertTrue(os.access(program, os.X_OK))
        self.assertEqual(self.policy(program)["WebsiteFilter"], {"Block": ["file:///*"]})
        self.assertTrue(self.policy(program)["DisableAppUpdate"])  # the copy is never another version than its folder says
        self.assertEqual(sorted(os.listdir(self.app)), before)
        profile = os.path.join(self.profiles, f"search-agent-{self.first}", "firefox")
        self.assertEqual(options, ["--no-remote", "--remote-debugging-port", str(self.first), "--profile", profile, "about:blank"])
        self.assertIn('user_pref("remote.prefs.recommended", false);', read(os.path.join(profile, "user.js")))

    def test_the_policies_that_the_program_has_stay_and_get_the_block(self):
        write(os.path.join(self.app, "distribution", "policies.json"),
              json.dumps({"policies": {"DisablePocket": True, "WebsiteFilter": {"Block": ["https://example.com/*"], "Exceptions": ["file:///*"]}}}))
        policy = self.policy(firefox_agent.start(self.first)[0])
        self.assertTrue(policy["DisablePocket"])
        self.assertEqual(policy["WebsiteFilter"], {"Block": ["https://example.com/*", "file:///*"]})

    def test_one_copy_serves_each_agent_also_when_many_start_at_one_time(self):
        def start(number):
            done = subprocess.run([sys.executable, "-B", firefox_agent.__file__, "start", str(self.first + number)],
                                  capture_output=True, text=True, stdin=subprocess.DEVNULL)
            return done.stdout.splitlines()[0]
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(len(set(pool.map(start, range(4)))), 1)
        self.assertEqual(len(self.copies()), 1)

    def test_a_copy_that_was_stopped_in_the_middle_is_made_again(self):
        with mock.patch.object(firefox_agent.os, "rename", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            firefox_agent.start(self.first)
        self.assertEqual(read(firefox_agent.start(self.first)[0]), read(self.program))
        self.assertEqual(len([name for name in os.listdir(self.profiles) if name.startswith("firefox")]), 1)  # the half one is gone: it is large

    def test_a_copy_whose_policy_is_damaged_or_of_an_older_version_gets_the_policy_again(self):
        file = os.path.join(os.path.dirname(firefox_agent.start(self.first)[0]), "distribution", "policies.json")
        whole = read(file)
        for text in ("", "[]", '{"policies": []}', '{"policies": {"WebsiteFilter": "x"}}', '{"policies": {}}', whole):
            write(file, text)
            firefox_agent.start(self.first)
            self.assertEqual(read(file), whole, text)

    def test_a_new_version_gets_a_new_copy_and_an_old_copy_goes_after_a_day_with_no_use(self):
        old = os.path.dirname(os.path.dirname(firefox_agent.start(self.first)[0]))
        self.install(build="2")
        firefox_agent.start(self.first)
        self.assertEqual(len(self.copies()), 2)  # an agent can still run in the old one
        os.utime(old, (0, 0))
        firefox_agent.start(self.first)
        self.assertEqual(len(self.copies()), 1)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(os.path.join(self.profiles, f"search-agent-{self.first}")))

    def test_an_application_of_macos_is_copied_as_one_folder(self):
        app = os.path.join(self.folder, "apps", *system.FIREFOX_APP.split("/")[:1])
        write(os.path.join(app, "Contents", "Resources", "application.ini"), "[App]\nVersion=156.0\nBuildID=1\n")
        settings.set(system.KEYS["program"], write(os.path.join(app, "Contents", "MacOS", NAME), "x", 0o755))
        program = firefox_agent.start(self.first)[0]
        self.assertTrue(program.endswith(os.path.join(*system.FIREFOX_APP.split("/"))))
        contents = os.path.dirname(os.path.dirname(program))
        self.assertTrue(os.path.isfile(os.path.join(contents, "Resources", "distribution", "policies.json")))

    def test_a_program_with_no_folder_of_its_own_and_an_old_one_give_one_line(self):
        script = write(os.path.join(self.folder, "bin", NAME), '#!/bin/' 'sh\necho "X 156.0"\n', 0o755)
        for program, line in ((script, "cannot be copied"), (self.install(app=os.path.join(self.folder, "old"), version="140.0"), "150 or newer")):
            settings.set(system.KEYS["program"], program)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(firefox_agent.main(["start", str(self.first)]), 1)
            self.assertIn(line, err.getvalue())
            self.assertEqual(len(err.getvalue().splitlines()), 1)

    def test_a_wrong_call_prints_the_help(self):
        for args in ([], ["start"], ["start", "x"], ["other", "1"]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(firefox_agent.main(args), 2)


class ProofTest(Case):
    def test_the_block_is_proven_by_an_address_the_source_view_a_redirect_and_a_link(self):
        cases = {None: None, "open": "an address", **{address: "an address" for address in firefox_agent.ADDRESSES}, "source": "the source view of an address", "redirect": "a redirect", "file link": "a link of a page",
                 "source link": "a link of a page", "dead": "no link of the test page works"}
        self.tool(dict(enumerate(cases)))
        with ThreadPoolExecutor(len(cases)) as pool:
            self.assertEqual(dict(zip(cases, pool.map(firefox_agent.fault, range(len(cases))))), cases)
        self.assertLessEqual({"file:///", "FILE:///", "file://localhost/", "file://///localhost/share/"}, set(firefox_agent.ADDRESSES))

    def test_with_no_answer_of_the_tool_there_is_no_proof(self):
        write(os.path.join(self.folder, "tools", system.TOOL), '#!/bin/' 'sh\necho "agent-browser 99.0.0"\n', 0o755)
        self.assertIsNotNone(firefox_agent.fault(self.first))


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq") and shutil.which("curl"), "the browser script needs bash, jq and curl")
class ScriptTest(Case):
    def script(self, *args):
        return subprocess.run([os.path.join(ROOT, "scripts", "browser.sh"), *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)

    def answers(self, port):
        return system.FIREFOX_SIGN in subprocess.run(["curl", "-s", f"http://127.0.0.1:{port}/{system.FIREFOX_PAGE}"], capture_output=True, text=True).stdout

    def test_two_agents_have_their_own_browser_and_a_stop_ends_one_and_not_the_one_of_the_forms(self):
        ports, forms = (self.first, self.first + 1), self.first + 2
        window = subprocess.Popen([self.program, "--no-remote", "--remote-debugging-port", str(forms), "--profile",
                                   os.path.join(self.profiles, system.FORM_PROFILE), "about:blank"])
        self.addCleanup(window.wait)
        self.addCleanup(window.kill)
        for port in ports:
            self.addCleanup(self.script, "stop", port)
        with ThreadPoolExecutor(2) as pool:
            done = list(pool.map(lambda port: self.script("start", port), ports))
        self.assertEqual([(one.returncode, one.stdout.strip(), one.stderr) for one in done], [(0, str(port), "") for port in ports])
        self.assertIn("already in use", self.script("start", ports[0]).stderr)
        for _ in range(50):
            if self.answers(forms):
                break
            time.sleep(0.1)
        self.assertEqual([self.answers(port) for port in (*ports, forms)], [True, True, True])
        self.assertEqual(self.script("stop", ports[0]).stdout, f"stopped {ports[0]}\n")
        self.assertEqual([self.answers(port) for port in (*ports, forms)], [False, True, True])

    def test_a_browser_that_opens_a_local_file_is_stopped_and_never_given_to_an_agent(self):
        self.tool({self.first: "open"})
        done = self.script("start", self.first)
        self.addCleanup(self.script, "stop", self.first)
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("not blocked", done.stderr)
        self.assertFalse(self.answers(self.first))


if __name__ == "__main__":
    unittest.main()
