#!/usr/bin/env python3
"""Tests of the task board (scripts/board.js behind its launcher scripts/board.py) and of the card title.

Each test has a personal folder in a temporary place, made from the example person. The board
file is in that folder, and Node.js runs the board. Each employer and each title is invented.

Run: python3 scripts/test_board.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import unittest
import urllib.error
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import board  # noqa: E402
import job_applied  # noqa: E402
import settings  # noqa: E402
import writes  # noqa: E402
from test_job_flags import make_person  # noqa: E402

NODE = shutil.which("node")
LAUNCHER = os.path.join(ROOT, "scripts", "board.py")
TITLE = "Musterlager GmbH application: Lagerleiter (German) 75%"


def with_node(case, **person):
    """A personal folder whose computer file names the Node.js of this computer."""
    folder = make_person(case, **person)
    settings.set("computer.tools.node", NODE)
    return folder


def saved(folder):
    with open(os.path.join(folder, "board.json"), encoding="utf-8") as f:
        return json.load(f)


@unittest.skipUnless(NODE, "Node.js is not installed")
class Board(unittest.TestCase):
    def setUp(self):
        self.my = with_node(self)

    def test_a_card_moves_through_the_statuses_of_a_job_search(self):
        card = board.cli("add", TITLE, "--when", "now")["id"]
        self.assertEqual(board.cli("list")[0]["status"], "todo")
        board.cli("claim", card)
        for status in ("blocked", "applied", "interview"):  # no step needs a link
            board.cli("move", card, status)
            self.assertEqual(board.cli("list", "--status", status)[0]["id"], card)
        board.cli("done", card)
        task = saved(self.my)["tasks"][0]
        self.assertEqual((task["status"], task["project"]), ("done", ""))
        self.assertEqual([h["text"] for h in task["history"] if h["type"] == "status"],
                         ["todo -> doing", "doing -> blocked", "blocked -> applied", "applied -> interview",
                          "interview -> done"])

    def test_the_statuses_of_a_code_change_are_gone(self):
        card = board.cli("add", TITLE)["id"]
        for status in ("review", "merge"):
            with self.assertRaisesRegex(RuntimeError, "status must be one of"):
                board.cli("move", card, status)
        with open(os.path.join(ROOT, "scripts", "board.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("'todo','doing','blocked','applied','interview','done'", page)
        self.assertNotIn("review", page)

    def test_the_address_of_a_card_is_never_needed(self):
        card = board.cli("add", TITLE)["id"]
        with self.assertRaisesRegex(RuntimeError, "url must be an address"):
            board.cli("move", card, "applied", "--url", "no address")
        board.cli("move", card, "applied", "--url", "https://jobs.musterlager.example/1")
        self.assertEqual(saved(self.my)["tasks"][0]["url"], "https://jobs.musterlager.example/1")

    def test_the_actor_is_the_value_of_the_settings(self):
        other = {"BOARD_AGENT": "another-name", "BOARD_SESSION": "12345678", "CLAUDE_CODE_SESSION_ID": "87654321"}
        with mock.patch.dict(os.environ, other):
            board.cli("add", TITLE)
            settings.set("profile.board.actor", "Erika")
            board.cli("note", 1, "a note")
        history = saved(self.my)["tasks"][0]["history"]
        self.assertEqual([h["by"] for h in history], [settings.DEFAULTS["profile.board.actor"], "Erika"])

    def test_the_board_writes_only_its_file_in_the_personal_folder(self):
        for number in (1, 2):
            code, found = writes.run([sys.executable, LAUNCHER, "add", f"card {number}"], self.my)
            self.assertEqual((code, found), (0, [("my", "board.json")]))
            self.assertEqual(writes.outside(found), [])
        self.assertEqual(len(saved(self.my)["tasks"]), 2)

    def test_the_board_without_its_launcher_names_the_launcher_and_writes_nothing(self):
        env = {key: value for key, value in os.environ.items() if not key.startswith("BOARD_")}
        code, found = writes.run([NODE, board.BOARD, "add", "a card"], self.my, env=env)
        self.assertEqual((code, found), (1, []))
        r = subprocess.run([NODE, board.BOARD, "add", "a card"], capture_output=True, text=True, env=env)
        self.assertIn("launcher", r.stderr)
        r = subprocess.run([NODE, board.BOARD, "add", "a card"], capture_output=True, text=True,
                           env={**env, "BOARD_FILE": os.path.join(self.my, "board.json")})
        self.assertEqual(r.returncode, 1)
        self.assertIn("no actor", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.my, "board.json")))

    def test_the_launcher_runs_a_command_and_gives_its_exit_code(self):
        env = {**os.environ, settings.VARIABLE: self.my}
        r = subprocess.run([sys.executable, LAUNCHER, "add", TITLE], capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, f"#1 [todo] {TITLE}"))
        r = subprocess.run([sys.executable, LAUNCHER, "file"], capture_output=True, text=True, env=env)
        self.assertEqual(r.stdout.strip(), os.path.join(os.path.realpath(self.my), "board.json"))
        r = subprocess.run([sys.executable, LAUNCHER, "show", "9"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 1)
        r = subprocess.run([sys.executable, LAUNCHER, "serve"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("serve needs a port", r.stderr)

    def test_a_board_that_cannot_be_read_stops_the_search(self):
        with open(os.path.join(self.my, "board.json"), "w", encoding="utf-8") as f:
            f.write("{no board")
        with self.assertRaisesRegex(RuntimeError, "board list failed"):
            board.cli("list")
        with self.assertRaises(RuntimeError):
            job_applied.fetch()
        with open(os.path.join(self.my, "board.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "{no board")  # the file stays as it was

    def test_a_board_that_cannot_run_stops_the_search(self):
        settings.set("computer.tools.node", os.path.join(self.my, "no-node"))
        with self.assertRaisesRegex(RuntimeError, "Node.js does not start"):
            board.cli("list")
        r = subprocess.run([sys.executable, LAUNCHER, "list"], capture_output=True, text=True,
                           env={**os.environ, settings.VARIABLE: self.my})
        self.assertEqual(r.returncode, 1)
        self.assertIn("Node.js does not start", r.stderr)

    def test_the_page_shows_the_cards_and_writes_as_the_actor_of_the_settings(self):
        with socket.socket() as free:
            free.bind(("localhost", 0))
            number = free.getsockname()[1]
        command, env = board._command(["serve", number])
        server = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait)
        self.addCleanup(server.terminate)
        server.stdout.readline()  # the line that names the address: the page is ready
        site = f"http://localhost:{number}"
        with urllib.request.urlopen(site + "/") as page:
            self.assertIn("'applied','interview'", page.read().decode())
        for call, body in (("add", {"title": TITLE}), ("move", {"id": 1, "status": "interview"})):
            urllib.request.urlopen(urllib.request.Request(f"{site}/api/{call}", json.dumps(body).encode())).close()
        with urllib.request.urlopen(site + "/cards") as cards:
            task = json.load(cards)["tasks"][0]
        self.assertEqual((task["status"], {h["by"] for h in task["history"]}), ("interview", {"job-search"}))
        self.assertEqual(saved(self.my)["tasks"], [task])
        for headers in ({"Origin": "https://other.example"}, {"Host": "other.example"}):  # another site in the browser
            for address, body in (("/".join((site, "api", "del")), b'{"id": 1}'), (site + "/cards", None)):
                with self.assertRaises(urllib.error.HTTPError) as refused:
                    urllib.request.urlopen(urllib.request.Request(address, body, headers))
                self.assertEqual(refused.exception.code, 403)
                refused.exception.close()
        own = urllib.request.Request(f"{site}/api/note", b'{"id": 1, "text": "from the page"}', {"Origin": site})
        urllib.request.urlopen(own).close()
        self.assertEqual(len(saved(self.my)["tasks"][0]["history"]), len(task["history"]) + 1)

    def test_the_applied_roles_come_from_the_cards_of_the_board(self):
        board.cli("add", TITLE)
        self.assertEqual(list(job_applied.fetch()), ["musterlager|lagerleiter"])


class Title(unittest.TestCase):
    def setUp(self):
        make_person(self)

    def test_a_written_title_reads_back(self):
        for company, role, language, fit in (("Musterlager GmbH", "Lagerleiter", "German", 75),
                                             ("Kranwerk", "Leiter Logistik, Halle 2 (Nord)", "English", 5),
                                             ("Probe Spedition KG", "Schichtleiter Lager", "Deutsch", 100)):
            title = board.card_title(company, role, language, fit)
            self.assertEqual(board.parse_title(title), (company, role, fit), title)
            self.assertEqual(board.title_language(title), language)
            self.assertTrue(board.well_formed(title))

    def test_a_title_made_by_hand_reads(self):
        self.assertEqual(board.parse_title("Kranwerk application: Lagerleiter (english)"), ("Kranwerk", "Lagerleiter", None))
        self.assertEqual(board.title_language("Kranwerk application: Lagerleiter (english)"), "English")
        self.assertEqual(board.parse_title("Kranwerk APPLICATION: Lagerleiter"), ("Kranwerk", "Lagerleiter", None))
        self.assertFalse(board.well_formed("Kranwerk application: Lagerleiter (English)"))
        self.assertFalse(board.well_formed("Kranwerk application: Lagerleiter 60%"))

    def test_brackets_with_no_language_stay_in_the_role(self):
        self.assertEqual(board.parse_title("Kranwerk application: Lagerleiter (m/w/d)").role, "Lagerleiter (m/w/d)")
        self.assertIsNone(board.title_language("Kranwerk application: Lagerleiter (m/w/d) 60%"))

    def test_the_languages_come_from_the_profile_and_from_the_pack(self):
        title = "Kranwerk application: Lagerleiter (Nederlands) 60%"
        self.assertEqual(board.parse_title(title).role, "Lagerleiter (Nederlands) 60%")  # no known language
        make_person(self, profile={"languages": {"Nederlands": "goed"}}, add={"language_words": {"Frysk": "en de it"}})
        self.assertEqual(board.languages(), ["Nederlands", "Frysk"])
        self.assertEqual(board.parse_title(title), ("Kranwerk", "Lagerleiter", 60))
        self.assertEqual(board.title_language("Kranwerk application: Lagerleiter (frysk) 60%"), "Frysk")

    def test_a_card_that_is_no_job_card_does_not_read(self):
        self.assertIsNone(board.parse_title("Write the cover letter again"))
        self.assertIsNone(board.parse_title(None))
        self.assertFalse(board.well_formed(""))


if __name__ == "__main__":
    unittest.main()
