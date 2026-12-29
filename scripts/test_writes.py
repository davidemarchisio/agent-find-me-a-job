#!/usr/bin/env python3
"""Tests of the write test: scripts/writes.py and the named places of scripts/write-places.json.

A command runs under an empty home folder, with a temporary personal folder.
`settings.py set` must write only in the personal folder. A planted write to a
place that is not named must be found.

The class RunsTest runs one search and one application on a copy of the example person,
and no write of them is outside the named places. The search is the daily search of
scripts/job_run.py with the real scorer, tracker and board. Two parts are stand-ins:
a table in the place of the network (scripts/test_job_run.py), and a program in the
place of the model program. The application is each command that the application
command and its two skills name, in their order, with a program in the place of the
form browser. No test opens an address and no test calls a model.

The class SetupTest runs one whole setup session of the example person in the same way:
each command that the setup command names, from an empty personal folder to the last screen
of the trial. A program is in the place of the page reader too. No install runs.

Run: python3 scripts/test_writes.py
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import system  # noqa: E402
import writes  # noqa: E402

SETTINGS = os.path.join(ROOT, "scripts", "settings.py")
PLANTED = "planted-write.tmp"  # at the root of this folder, where the ignore file hides it

# Writes one file in the personal folder, the home folder, the temporary folder and this folder.
PLANT = """
import os, sys, tempfile
home = os.path.expanduser("~")
os.makedirs(os.path.join(home, ".cache", "tool"))
os.makedirs(os.path.join(home, ".config", "agent-find-me-a-job"))
for target in (os.path.join(os.environ["AFMAJ_MY"], "notes.md"),
               os.path.join(home, ".cache", "tool", "page.html"),
               os.path.join(home, ".config", "agent-find-me-a-job", "key"),
               os.path.join(tempfile.gettempdir(), "draft.txt"),
               sys.argv[1]):
    with open(target, "w") as f:
        f.write("x")
"""


class WritesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.my = folder.name

    def test_settings_set_writes_only_in_the_personal_folder(self):
        for city in ("first", "third"):  # the second run changes a file that exists, to a value of the same size
            code, found = writes.run([sys.executable, SETTINGS, "set", "profile.person.city", city], self.my)
            self.assertEqual(code, 0)
            self.assertEqual(found, [("my", "profile.json")])
            self.assertEqual(writes.outside(found), [])
        with open(os.path.join(self.my, "profile.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["person"]["city"], "third")

    def test_a_planted_write_outside_the_named_places_is_found(self):
        planted = os.path.join(ROOT, PLANTED)
        self.addCleanup(lambda: os.path.exists(planted) and os.remove(planted))
        code, found = writes.run([sys.executable, "-c", PLANT, planted], self.my)
        self.assertEqual(code, 0)
        self.assertEqual(writes.outside(found), [
            ("home", ".cache/tool/page.html"), ("repo", PLANTED), ("tmp", "draft.txt")])
        self.assertIn(("my", "notes.md"), found)
        self.assertIn(("home", ".config/agent-find-me-a-job/key"), found)

    def test_a_removed_file_is_a_write(self):
        with open(os.path.join(self.my, "old.md"), "w") as f:
            f.write("x")
        code, found = writes.run([sys.executable, "-c", "import os, sys; os.remove(sys.argv[1])",
                                  os.path.join(self.my, "old.md")], self.my)
        self.assertEqual((code, found), (0, [("my", "old.md")]))

    def test_the_command_does_not_see_the_real_home_folder(self):
        show = "import os, sys; sys.exit(os.listdir(os.path.expanduser('~')) != [] or 'XDG_CACHE_HOME' in os.environ)"
        code, found = writes.run([sys.executable, "-c", show], self.my, env={"XDG_CACHE_HOME": self.my})
        self.assertEqual((code, found), (0, []))

    def test_a_place_is_one_file_or_one_folder(self):
        named = [("repo", ".git/config"), ("repo", ".venv/"), ("my", "/")]
        inside = [("repo", ".git/config"), ("repo", ".venv/bin/python"), ("my", "profile.json")]
        other = [("repo", ".git/config.lock"), ("repo", ".venv-old/x"), ("repo", "deep/.venv/x"),
                 ("home", ".git/config"), ("tmp", "profile.json")]
        self.assertEqual(writes.outside(inside + other, named), other)

    def test_the_files_of_claude_code_in_the_home_folder_are_a_named_place(self):
        inside = [("home", ".claude/projects/folder/session.jsonl"), ("home", ".claude.json")]
        other = [("home", ".claude.json.backup"), ("home", ".claude-old/x"), ("repo", ".claude/settings.json"),
                 ("tmp", ".claude.json")]
        self.assertEqual(writes.outside(inside + other), other)

    def test_the_list_holds_each_named_place_of_the_plan(self):
        with open(writes.PLACES, encoding="utf-8") as f:
            listed = json.load(f)["places"]
        self.assertEqual(len(listed), 21)  # 15, the two folders that the user names, and four that the runs found
        names = [entry["place"] for entry in listed]
        self.assertEqual(len(names), len(set(names)))
        for entry in listed:
            self.assertIn(entry["root"], ("my", "home", "repo", None), entry["place"])
            if entry["path"] is not None:  # under its root: no fixed path, no step upward
                self.assertIsNotNone(entry["root"], entry["place"])
                self.assertNotIn("..", entry["path"].split("/"), entry["place"])
                self.assertFalse(entry["path"].startswith("/") and entry["path"] != "/", entry["place"])
        for place in (("my", "/"), ("repo", ".git/config"), ("repo", ".claude/settings.local.json"),
                      ("home", ".claude/"), ("home", ".claude.json")):  # a model call starts Claude Code
            self.assertIn(place, writes.places())

    def test_the_places_where_a_started_program_writes_are_named(self):
        """The three runs found them below the home folder: the font cache, two folders of a browser, and the
        one file that the starter of rustup makes when pip asks the Rust compiler for its version."""
        inside = [("home", ".cache/fontconfig/a-cache-file"), ("home", ".local/share/pki/nssdb/cert9.db"),
                  ("home", ".config/pulse/cookie"), ("home", ".rustup/settings.toml")]
        other = [("home", ".config/other/cookie"), ("home", ".local/share/other"), ("home", ".cache/other/x"),
                 ("home", ".rustup/toolchains/a-file")]  # the one file is named, not the folder of rustup
        self.assertEqual(writes.outside(inside + other), other)

    def test_an_install_of_setup_keeps_its_cache_in_a_named_place(self):
        with open(os.path.join(ROOT, "scripts", "dependencies.json"), encoding="utf-8") as f:
            commands = [command for entry in json.load(f)["user"] for command in entry["commands"]]
        installs = [command for command in commands if command[1:2] == ["install"]]
        self.assertGreater(len(installs), 3)
        for command in installs:
            if "pip" in command[0]:
                self.assertIn("--no-cache-dir", command)
            elif command[0] == "npm":
                cache = [word.split("=", 1)[1] for word in command if word.startswith("--cache=")]
                self.assertEqual(writes.outside([("repo", cache[0] + "/x")]), [], command)
            else:  # a tool that gets its browser: the place is in the list
                self.assertIn(os.path.basename(command[0]), ("playwright", "agent-browser"))
        for place in (".cache/ms-playwright/", ".crawl4ai/", ".agent-browser/"):
            self.assertIn(("home", place), writes.places())


THIRD_PARTY = ("posting_guard", "test_posting_guard")  # files of another project: THIRD-PARTY.md says what may change


class BytecodeTest(unittest.TestCase):
    """A command that the user runs with plain python3 leaves no bytecode folder in this folder."""

    def files(self):
        """{the name of a script: its path}, of scripts/ and of the optional part when it is there."""
        folders = [os.path.join(ROOT, "scripts"), os.path.join(ROOT, "optional", "restricted-sources")]
        return {name[:-3]: os.path.join(folder, name) for folder in folders if os.path.isdir(folder)
                for name in os.listdir(folder) if name.endswith(".py")}

    def test_a_tool_of_each_folder_that_runs_in_the_plain_form_makes_no_new_file(self):
        env = {name: value for name, value in os.environ.items() if name != "PYTHONDONTWRITEBYTECODE"}
        with tempfile.TemporaryDirectory() as copy:
            for folder in ("scripts", "optional"):
                if os.path.isdir(os.path.join(ROOT, folder)):
                    shutil.copytree(os.path.join(ROOT, folder), os.path.join(copy, folder), ignore=shutil.ignore_patterns("__pycache__"))
            before = {path for path, _, _ in os.walk(copy)}
            tools = [path for name, path in self.files().items() if name in ("setup_state", "job_run", "install_script_reader", "linkedin", "indeed")]
            self.assertGreaterEqual(len(tools), 2)
            for path in tools:
                subprocess.run([sys.executable, os.path.join(copy, os.path.relpath(path, ROOT)), "no-such-command"], cwd=copy, env=env,
                               stdin=subprocess.DEVNULL, capture_output=True)
            self.assertEqual({path for path, _, _ in os.walk(copy)} - before, set())

    def test_each_command_script_switches_bytecode_off_before_it_loads_a_script_of_the_folder(self):
        local = re.compile(r"\s*(?:import|from)\s+(\w+)")
        scripts = self.files()
        late, commands = [], 0
        for name, path in sorted(scripts.items()):
            with open(path, encoding="utf-8") as f:
                lines = f.read().split("\n")
            if name in THIRD_PARTY or not any(line.startswith("if __name__") for line in lines):
                continue  # no command: the script that loads it has the switch
            commands += 1
            for line in lines:
                if line.startswith("sys.dont_write_bytecode = True"):
                    break
                found = local.match(line)
                if found and found.group(1) in scripts:
                    late.append(name)
                    break
        self.assertGreater(commands, 50)  # the check reads the commands
        self.assertEqual(late, [])


PERSON = os.path.join(ROOT, "examples", "person-de")
APPLICATION = "beispiel-logistik-lagerleiter"  # the application of the example person
TOOLS = ("node", "pdflatex", "pdftotext", "bash", "curl")  # of the application; the search needs only the first


def needs(*tools):
    return unittest.skipUnless(all(shutil.which(tool) for tool in tools), "needs each of: " + ", ".join(tools))

# One daily search, with the table of scripts/test_job_run.py in the place of the network.
SEARCH = """
import os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import job_run
import test_job_run
for patch in test_job_run.offline(test_job_run.invented_pack(os.environ["AFMAJ_MY"])):
    patch.start()
job_run.update.look = lambda: None  # no request to the remote of this clone
job_run.main(["daily"])
"""

# In the place of the model program: one good score for each ad of the prompt.
MODEL = """
import json, re, sys
parts = {"must": 40, "work": 25, "level": 15, "domain": 0, "practical": 0}
answers = [{"id": name, "parts": parts, "flags": [], "strengths": ["led a warehouse team"], "gaps": []}
           for name in re.findall(r'<jd id="(r[0-9]+)">', sys.stdin.read())]
usage = {"input_tokens": 1, "output_tokens": 1, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
print(json.dumps({"result": json.dumps(answers), "usage": usage, "total_cost_usd": 0}))
"""

# In the place of the form browser: it writes one file in its profile and answers on its port.
# It ends when no request came for 5 seconds.
BROWSER = """
import http.server, os, sys
port, profile = (word.split("=", 1)[1] for word in sys.argv[1:3])
with open(os.path.join(profile, "Preferences"), "w") as f:
    f.write("{}")
class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"Browser": "a stand-in"}')
server = http.server.HTTPServer(("127.0.0.1", int(port)), Page)
server.timeout, server.handle_timeout = 5, sys.exit
while True:
    server.handle_request()
"""


# Runs one command with its input from a file, and keeps what it prints: a step that fails shows it.
STEP = """
import subprocess, sys
with open(sys.argv[2], "rb") as given, open(sys.argv[1], "ab") as log:
    sys.exit(subprocess.run(sys.argv[3:], stdin=given, stdout=log, stderr=subprocess.STDOUT).returncode)
"""


class Runs(unittest.TestCase):
    """The commands of a run, each under the write test. self.root is the folder of the scripts."""
    root = ROOT
    env = None  # the variables of each command, more than those of this test

    def setUp(self):
        folder = tempfile.TemporaryDirectory()  # not one of the watched folders
        self.addCleanup(folder.cleanup)
        self.base = folder.name
        self.found = []
        self.in_repo = set()  # each write in the folder of the scripts, outside the personal folder

    def program(self, name, text):
        """A program of this test, in a folder that is not watched. Its path."""
        path = os.path.join(self.base, "bin", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"#!{sys.executable}{text}")
        os.chmod(path, 0o755)
        return path

    def run_command(self, command, code=0, env=None, text=None):
        """Run one command. text: what the command reads on its standard input."""
        log, given = os.path.join(self.base, "output"), os.path.join(self.base, "input")
        with open(given, "w", encoding="utf-8") as f:
            f.write(text or "")
        got, found = writes.run([sys.executable, "-B", "-c", STEP, log, given, *command], self.my,
                                env=env or self.env, repo=self.root)
        with open(log, encoding="utf-8", errors="replace") as f:
            printed = f.read()
        os.remove(log)
        shown = f"{command[1:]}\n{printed[-2000:]}"
        self.assertEqual(got, code, shown)
        self.assertEqual(writes.outside(found), [], shown)
        self.found += [path for root, path in found if root == "my"]
        self.in_repo |= {path for root, path in found if root == "repo"}
        return printed

    def tool(self, name, *args, code=0, text=None):
        """Run one tool in the plain form of the texts, with no -B: a folder of compiled files is a write that no place names."""
        return self.run_command([sys.executable, os.path.join(self.root, "scripts", name), *args], code, text=text)

    def form_browser(self):
        """Save a stand-in as the form browser, with a free port and a profile in the personal folder."""
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.tool("settings.py", "set", "computer.browsers.form_browser", self.program("browser", BROWSER))
        self.tool("settings.py", "set", "computer.ports.form_browser", str(port))
        self.tool("settings.py", "set", "computer.profiles.form_browser",
                  os.path.join(self.my, "browser-profiles", "form-browser"))

    def application(self, card=None):
        """Each command of the application command and its two skills, in their order, to "forms by hand".

        card: the number of the job card. With none, the job is the file of an ad, and no command of the board runs.
        """
        folder = os.path.join(self.my, "applications", APPLICATION)
        # The application command: the job, the checks before any work.
        if card:
            self.tool("board.py", "show", card)
            self.tool("board.py", "claim", card)
            self.tool("job_cards.py", card, code=1)  # the card has no row of a search: the user gives the ad
        self.tool("limits.py", "application")
        self.tool("tracker.py", "list")
        self.tool("settings.py", "get", "profile.targets.pay_floor.amount")
        # The skill of the documents.
        self.tool("job_guard.py", "--in", os.path.join(folder, "ad.md"), "--text")
        self.tool("text_script.py", os.path.join(folder, "ad.md"))
        self.tool("settings.py", "get", "profile.regions")
        self.tool("settings.py", "get", "profile.targets.levels")
        self.tool("latex_build.py", "compile", os.path.join(folder, "cv.tex"))
        self.tool("latex_build.py", "compile", os.path.join(folder, "cover-letter.tex"))
        self.tool("tracker.py", "add", "--company", "Beispiel Logistik AG", "--role", "Lagerleiter",
                  "--stage", "prepared, not sent")
        # The skill of the verifier.
        self.tool("verify_application.py", folder)
        # The application command: the answers, the form browser, forms by hand, the state.
        self.tool("settings.py", "get", "profile.form_answers")
        self.tool("apply_form.py", "answer", "name", "email")
        self.tool("apply_form.py", "answer", "gender", code=3)
        self.tool("apply_form.py", "remember", "work_permit", "Ich brauche kein Visum und keine Arbeitserlaubnis", "Do you need a visa or a work permit to work in Germany?")
        self.run_command([os.path.join(self.root, "scripts", "form_browser.sh")])
        self.tool("apply_form.py", "by-hand", APPLICATION, "name", "email", "gender")
        if card:
            self.tool("board.py", "note", card, "CV and letter made, verifier passed.")
            self.tool("board.py", "block", card, "Fill the form with the answer file of the folder and submit it")


class RunsTest(Runs):
    """One search and one application of the example person write only in the named places."""

    def setUp(self):
        super().setUp()
        self.my = os.path.join(self.base, "my")
        shutil.copytree(PERSON, self.my)
        self.tool("settings.py", "set", "computer.tools.node", shutil.which("node"))  # each test needs Node.js

    @needs(TOOLS[0])
    def test_one_search_writes_only_in_the_named_places(self):
        model = self.program("claude", MODEL)
        path = os.path.dirname(model) + os.pathsep + os.environ["PATH"]
        self.run_command([sys.executable, "-B", "-c", SEARCH, os.path.join(ROOT, "scripts")], env={"PATH": path})
        for part in ("board.json", "logs/model-calls.jsonl", "search/job-search.db", "search/ads/",
                     "/pass.json", "/tokens.jsonl", "/fetch.jsonl", "search/runs/runs.md"):
            self.assertTrue([path for path in self.found if part in path], part)
        with open(os.path.join(self.my, "board.json"), encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["tasks"]), 2)  # the search came to its end: two scored job cards

    @needs(*TOOLS)
    def test_one_application_writes_only_in_the_named_places(self):
        self.tool("board.py", "add", "Beispiel Logistik AG application: Lagerleiter (German) 80%")
        self.form_browser()
        self.application("1")
        for part in ("board.json", "tracker.csv", "profile.json", f"applications/{APPLICATION}/cv.pdf",
                     f"applications/{APPLICATION}/cover-letter.pdf", f"applications/{APPLICATION}/form-answers.md",
                     "browser-profiles/form-browser/Preferences"):
            self.assertIn(part, self.found)


# In the place of the program of the agent: it says that the login is a Claude plan, and it is the model program.
AGENT = """
import json, sys
if sys.argv[1:3] == ["auth", "status"]:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai"}))
    sys.exit()
""" + MODEL

# In the place of the page reader: it writes one file in its cache and gives the text of a local page.
READER = """
import json, os, re, sys
cache = os.path.join(os.path.expanduser("~"), ".crawl4ai")
os.makedirs(cache, exist_ok=True)
with open(os.path.join(cache, "crawler.log"), "a") as f:
    f.write("x")
with open(sys.argv[2][len("file://"):], encoding="utf-8") as f:
    text = re.sub("<[^>]*>", " ", f.read())
print(json.dumps({"status_code": 200, "markdown": {"raw_markdown": text}}))
"""

# One command of a script, with the table of scripts/test_job_run.py in the place of the network.
OFFLINE = """
import functools, sys
from unittest import mock
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import fetch_ats, job_run, job_sources, setup_sources, test_job_run
table = test_job_run.invented_pack(sys.argv[2])
for patch in test_job_run.offline(table):
    patch.start()
for reader in (fetch_ats, job_sources):  # the test of one source calls the reader itself
    mock.patch.object(reader, "read", functools.partial(reader.read, get=table, sleep=lambda seconds: None)).start()
sys.exit({"job_run": job_run, "setup_sources": setup_sources}[sys.argv[3]].main(sys.argv[4:]))
"""


STEPS = ("start", "computer", "cv", "region", "targets", "sources", "accounts", "forms", "trial")


class SetupTest(Runs):
    """One setup session of the Germany person writes only in the named places (rule 9 of setup).

    The session starts with no personal folder, in a copy of this folder with a new repo. It runs
    each command that the setup command names for a user with a CV file, in the order of the nine
    steps. The test gives what the agent and the user give: the answers, the read of the CV, the
    proposal of the titles. No install runs, no address is opened and no model is called.

    The user names one fault of the system in the session. The session notes it in the personal folder.
    At the end, no tracked file of the folder is changed: the test fails when a command of setup changes one.
    """

    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.base, "copy")
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns(
            ".git", ".worktrees", "my", ".venv", "node_modules", "__pycache__", PLANTED))
        for args in (["init", "--quiet"], ["add", "--all"],
                     ["-c", "user.name=test", "-c", "user.email=test@localhost", "commit", "--quiet", "-m", "the start"]):
            subprocess.run(["git", "-C", self.root, *args], check=True, capture_output=True)
        self.my = os.path.join(self.root, "my")  # the place of the personal folder of a user

    @needs(*TOOLS, "git")
    def test_one_setup_session_writes_only_in_the_named_places(self):
        programs = os.path.dirname(self.program("claude", AGENT))
        self.program("crwl", READER)
        self.program(system.COMMANDS[0], BROWSER)  # a computer with no browser has one for the accounts step
        # A key of this computer in the environment is no part of the session: the login is a Claude plan.
        self.env = {"PATH": programs + os.pathsep + os.environ["PATH"], "ANTHROPIC_API_KEY": "", "ANTHROPIC_AUTH_TOKEN": ""}
        self.start()
        self.computer()
        self.cv()
        self.region()
        self.targets()
        self.sources()
        self.accounts()
        self.forms()
        self.trial()
        # The session was a whole setup: each step is done, and the check of setup passes.
        status = self.tool("setup_state.py", "status")
        self.assertEqual(re.findall(r"^(\w+): (.+)$", status, re.M),
                         [(step, "done") for step in STEPS] + [("next", "none")])
        self.assertIn("tests: all passed", self.tool("setup_check.py"))
        for part in ("profile.json", "computer.json", "setup-state.json", "cv.pdf", "facts.md", "region/de/region.json",
                     "search/title-list.json", "search/scoring-rules.md", "rules.md", "search/inbox.jsonl", "tracker.csv",
                     f"applications/{APPLICATION}/form-answers.md", "browser-profiles/form-browser/Preferences",
                     "setup-faults.md"):
            self.assertIn(part, self.found)
        # Setup changes the personal folder only. Outside it, the tools of the computer step wrote the local git
        # settings and the allow rules, and no command changed another file of this folder: no tool, no style, no text.
        self.assertEqual(self.in_repo, {".git/config", ".claude/settings.local.json"})
        changed = subprocess.run(["git", "-C", self.root, "status", "--porcelain", "--untracked-files=no"],
                                 capture_output=True, text=True, check=True).stdout
        self.assertEqual(changed, "")  # each file of the system is as the commit of the start has it

    def record(self, part, *files):
        self.tool("setup_state.py", "record", part, *files)

    def start(self):
        self.tool("setup_start.py", "login")
        self.tool("setup_state.py", "status")
        self.tool("setup_start.py", "repo")
        self.tool("setup_start.py", "system")
        self.record("the system")
        self.tool("settings.py", "set", "profile.places", "Musterstadt, remote")
        self.tool("settings.py", "set", "profile.person.country", "DE")
        self.tool("settings.py", "set", "profile.chat_language", "German")
        self.record("the place")
        cv = os.path.join(self.my, "documents", "cv.txt")
        self.run_command(["mkdir", os.path.dirname(cv)])
        self.run_command(["cp", os.path.join(PERSON, "documents", "cv.txt"), cv])
        self.tool("setup_start.py", "script", "cv", cv)
        self.tool("settings.py", "set", "profile.document_language", "Deutsch")
        self.tool("setup_start.py", "script", "language", "Deutsch")
        self.record("the CV file", "documents/cv.txt")

    def computer(self):
        backup = os.path.join(self.base, "backup")
        os.mkdir(backup)  # the user makes the folder
        self.tool("setup_computer.py", "look")
        self.tool("setup_computer.py", "hooks")
        self.tool("setup_computer.py", "rules")
        self.tool("setup_computer.py", "rules", "write")
        self.tool("setup_computer.py", "backup", backup)
        self.tool("setup_computer.py", "pdf")
        self.tool("setup_computer.py", "browser")
        self.tool("setup_state.py", "status")

    def cv(self):
        import test_setup_cv
        self.tool("setup_cv.py", "text", os.path.join(self.my, "documents", "cv.txt"))
        self.tool("setup_cv.py")  # it prints the form of the read, with exit 0
        self.tool("setup_cv.py", "read", text=json.dumps({**test_setup_cv.the_read(), "origin": "cv.txt"}))
        self.tool("setup_cv.py", "contact")
        self.tool("apply_form.py", "remember", "work_permit", "Ich brauche kein Visum und keine Arbeitserlaubnis", "Do you need a visa or a work permit to work in Germany?")
        self.record("the work permit")
        self.tool("setup_cv.py", "flagged")
        # The user names a fault of the system. The session notes it and goes on: it changes no file of the system.
        self.tool("setup_state.py", "fault", "cv", "The dates of a job break across two lines.", "Die Daten stehen in zwei Zeilen.")
        self.tool("setup_cv.py", "answer", "1.2", "--keep")
        self.tool("setup_cv.py", "skip")
        self.tool("setup_cv.py", "write")
        self.tool("setup_cv.py", "compile")
        self.tool("setup_cv.py", "accept")
        self.tool("setup_cv.py", "documents")
        self.tool("setup_cv.py", "document", "cv.txt", "other", "the old CV")
        self.tool("documents.py", "approve")
        self.tool("setup_cv.py", "check")
        self.tool("setup_state.py", "done", "cv")

    def region(self):
        self.tool("setup_pack.py", "notice")
        self.tool("setup_pack.py", "approve")
        self.tool("setup_pack.py", "copy")
        self.tool("setup_pack.py", "rules", "cv")
        self.tool("setup_cv.py", "text", os.path.join(self.my, "documents", "cv.txt"))
        self.tool("setup_pack.py", "rules")
        self.tool("setup_pack.py", "rules", "all")
        self.tool("setup_pack.py", "rule", "formality", "Schreibe mit Sie.")
        self.tool("setup_pack.py", "photo")
        self.tool("setup_pack.py", "photo", "no")
        self.tool("setup_pack.py", "rules", "letter")
        self.tool("setup_pack.py", "sample", text="\n\n".join([" ".join(["Wort"] * 60)] * 4))
        self.tool("setup_pack.py", "documents")
        self.tool("setup_pack.py", "tokens", "1000")
        self.tool("setup_pack.py", "accept")
        self.tool("setup_pack.py", "check")
        self.tool("setup_state.py", "done", "region")

    def targets(self):
        import test_setup_targets
        with open(os.path.join(PERSON, "search", "scoring-rules.md"), encoding="utf-8") as f:
            rules = f.read()
        self.tool("settings.py", "get", "profile.languages")
        self.tool("settings.py", "get", "profile.places")
        self.tool("setup_targets.py")  # it prints the form of the proposal, with exit 0
        self.tool("setup_targets.py", "propose", text=json.dumps(test_setup_targets.proposal()))
        self.tool("setup_targets.py", "show")
        self.tool("setup_targets.py", "accept")
        self.tool("setup_targets.py", "exclude", "none")
        self.tool("setup_targets.py", "places")
        self.tool("settings.py", "set", "profile.targets.wanted", "Lagerleitung")
        self.tool("settings.py", "set", "profile.targets.unwanted", "Nachtschicht")
        self.record("wanted and unwanted work")
        with open(os.path.join(PERSON, "profile.json"), encoding="utf-8") as f:
            floor = json.load(f)["targets"]["pay_floor"]
        self.tool("setup_targets.py", "pay", str(floor["amount"]), floor["currency"], floor["period"])
        self.tool("setup_targets.py", "rules", text=rules)
        self.tool("setup_targets.py", "rules", "show")
        self.tool("setup_rules.py", "make")
        self.tool("setup_rules.py", "add", "Write each application in German.")
        self.tool("setup_rules.py", "show")
        self.tool("setup_targets.py", "check")
        self.tool("setup_state.py", "done", "targets")
        self.tool("setup_state.py", "status")

    def offline(self, name, *args, code=0):
        """One command of a script, with the table of the invented sources in the place of the network."""
        self.run_command([sys.executable, "-B", "-c", OFFLINE, os.path.join(self.root, "scripts"), self.invented,
                          name, *args], code)

    def sources(self):
        import test_job_run
        import test_setup_sources
        # The agent finds the candidates. Here they are the four invented sources of the search test.
        self.invented = os.path.join(self.base, "net")
        os.makedirs(os.path.join(self.invented, "region", "de"))
        test_job_run.invented_pack(self.invented)
        file = os.path.join("region", "de", "sources.json")
        shutil.copy(os.path.join(self.invented, file), os.path.join(self.my, file))
        self.tool("setup_sources.py", "start")
        self.tool("settings.py", "get", "profile.targets.titles")
        self.tool("setup_sources.py", "add", "de", json.dumps(test_setup_sources.entry()))
        self.offline("setup_sources", "read", "de", test_job_run.FEED)
        self.offline("setup_sources", "test", "de", test_job_run.FEED, "--region", "1", "--job", "1")
        self.tool("setup_sources.py", "tokens", "de", "1000")
        self.tool("setup_sources.py", "end", "de")
        self.tool("setup_sources.py", "log", "de")
        self.record("the job sources of the pack", file)
        self.tool("setup_sources.py", "screen", "de")
        self.tool("setup_sources.py", "optional", "de")
        # The invented sources give one ad: the region is "by hand only", and the user adds three jobs by hand.
        self.tool("setup_limited.py", "text", "de")
        ad = os.path.join(self.my, "search", "ad.md")
        self.run_command(["cp", os.path.join(PERSON, "applications", APPLICATION, "ad.md"), ad])
        # The page reader reads the link. The invented host has no address: exit 1, and the job is saved all the same.
        self.tool("setup_limited.py", "link", "https://www.beispiel-logistik.example/stellen/1", code=1)
        for company in ("Beispiel Logistik AG", "Musterlager GmbH", "Probe Spedition KG"):
            self.tool("setup_limited.py", "lead", "--company", company, "--title", "Lagerleiter", "--text-file", ad)
        self.tool("setup_limited.py", "files")
        self.tool("setup_limited.py", "status", "de")
        self.offline("job_run", "daily", "--no-cards")
        self.tool("setup_scores.py", "ads", "de")
        with open(os.path.join(self.my, "search", "scoring-rules.check.json"), encoding="utf-8") as f:
            for number in range(1, len(json.load(f)["keys"]) + 1):
                self.tool("setup_scores.py", "ad", str(number))
        self.tool("setup_scores.py", "list", "de")
        self.tool("setup_scores.py", "round", "none")
        self.tool("setup_scores.py", "status")
        self.offline("job_run", "cards")
        self.record("the score check", "search/scoring-rules.check.json")
        self.tool("setup_state.py", "done", "sources")

    def accounts(self):
        self.tool("job_alerts.py", "permit", "no")  # part 2: the answer to the question for the job mail
        self.tool("setup_browser.py", "defaults")
        self.form_browser()  # a saved value stays: the session starts no browser of this computer
        self.tool("setup_browser.py", "look")
        self.run_command([os.path.join(self.root, "scripts", "form_browser.sh")])
        self.tool("setup_browser.py", "marker")
        self.tool("setup_browser.py", "by-hand")
        self.tool("setup_state.py", "done", "accounts")

    def forms(self):
        self.tool("apply_form.py", "remember", "earliest_start", "in drei Monaten", "The earliest day on which you can start")
        self.tool("apply_form.py", "remember", "relocation", "Ich ziehe nicht um", "Whether you move for a job")
        self.record("the form answers")

    def trial(self):
        self.tool("setup_trial.py", "plan")
        self.tool("setup_trial.py", "approve")
        self.tool("setup_trial.py", "usage", "before", "10", "20")
        self.tool("setup_limited.py", "trial", "de")
        # No search runs, so the job is the file of an ad. The documents of the application are the work
        # of the agent: here they are those of the example person.
        self.run_command(["cp", "-r", os.path.join(PERSON, "applications"), self.my])
        # The CV of this session has two jobs, and the example has three: a job that the master does not have
        # fails the check of an application.
        own = os.path.join(self.my, "applications", APPLICATION, "sections", "experience.tex")
        with open(own, encoding="utf-8") as f:
            text = f.read()
        with open(own, "w", encoding="utf-8") as f:
            f.write(text[:text.index("\\cvrole{Fachkraft")])
        # The work file names the fact of each line. A fact that the master of this session does not have
        # fails the check too: such a row gets a line of this master.
        table = os.path.join(self.my, "applications", APPLICATION, "lines.md")
        with open(table, encoding="utf-8") as f:
            text = f.read()
        for fact in ("Schichtplanung, Unterweisungen und Gespräche mit Mitarbeitenden", "Einarbeitung neuer Mitarbeitender",
                     "Einführung fester Lagerplätze und einer laufenden Inventur"):  # each is the second cell of its row
            text = re.sub(r"\| %s( //| \|\n)" % re.escape(fact), r"| Leitung des Lagers mit 25 Mitarbeitenden in zwei Schichten\1", text)
        with open(table, "w", encoding="utf-8") as f:
            f.write(text)
        self.application()
        self.tool("setup_trial.py", "mark", "application")  # no log of a session: the count is "not known", and the agent gives none
        self.tool("setup_trial.py", "usage", "after", "12", "21")
        with open(os.path.join(self.my, "board.json"), encoding="utf-8") as f:
            cards = [str(card["id"]) for card in json.load(f)["tasks"] if card["title"].startswith("Beispiel Logistik AG ")]
        self.tool("setup_trial.py", "end", code=1)  # the user did not read the documents of the trial: no last screen
        self.tool("setup_trial.py", "letter", "ok")
        self.tool("setup_trial.py", "end", code=1)  # the card of the prepared application is still in todo: no last screen
        for card in cards:
            self.tool("board.py", "claim", card)
        self.tool("setup_trial.py", "end")
        self.tool("setup_trial.py", "limits", "accept")
        self.tool("setup_state.py", "done", "trial")
        # The first search made one backup, and the end of setup makes one more. It is in no named folder of this test.
        backups = os.path.join(self.base, "backup")
        self.assertEqual(len(os.listdir(backups)), 1)
        path = self.tool("backup.py").strip().removeprefix("backup made: ")
        self.assertEqual(os.path.dirname(path), backups)
        self.assertEqual(len(self.tool("backup.py", "list").splitlines()), len(os.listdir(backups)))


if __name__ == "__main__":
    unittest.main()
