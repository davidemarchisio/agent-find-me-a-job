#!/usr/bin/env python3
"""Tests of scripts/setup_trial.py: the trial of setup.

No test opens an address outside this computer, and no test starts a model. Each test works on a copy
of the example person in a temporary folder. The logs of the sessions are files that the test writes.

Run: python3 scripts/test_setup_trial.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import apply_form  # noqa: E402
import board  # noqa: E402
import job_applied  # noqa: E402
import limits  # noqa: E402
import settings  # noqa: E402
import setup_limited  # noqa: E402
import setup_state  # noqa: E402
import setup_trial as trial  # noqa: E402
import tracker  # noqa: E402

COMMAND_FILE = os.path.join(ROOT, ".claude", "commands", "setup.md")
EMPLOYER, ROLE = "Beispiel Spedition", "Lagerleiter"  # invented, as the example person


def settings_has(key):
    try:
        return settings.get(key) not in settings.EMPTY
    except settings.SettingsError:
        return False


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.my = os.path.join(self.top, "my")
        shutil.copytree(os.path.join(ROOT, "examples", "person-de"), self.my)
        self.logs = os.path.join(self.top, "logs")
        os.mkdir(self.logs)
        old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if old is None else os.environ.update({settings.VARIABLE: old}))
        self.pack = settings.get("profile.regions")[0]

    def session(self, name, tokens):
        """One more answer of a session of the agent program, with this number of tokens."""
        with open(os.path.join(self.logs, f"{name}.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "message": {"id": f"{name}-{tokens}", "model": "claude-haiku-5-5",
                                                                 "usage": {"input_tokens": tokens}}}) + "\n")

    def run_tool(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = trial.main(list(args))
        self.out = out.getvalue()
        return code

    def prepared(self):
        with contextlib.redirect_stdout(io.StringIO()):
            tracker.main(["add", "--company", EMPLOYER, "--role", ROLE, "--stage", job_applied.NOT_SENT])

    def value(self, name):
        return settings.get(trial.KEY + name)


class Acceptance(Case):
    def test_the_germany_person_runs_the_trial_to_its_last_screen(self):
        self.session("one", 1000)
        self.assertIn("approved: no. The trial starts new cost: it needs one approval", trial.plan(self.pack))
        self.assertIn("NEEDED", "\n".join(trial.plan(self.pack)))  # the example has no working source and no job by hand
        self.assertEqual(setup_limited.add_lead(EMPLOYER, ROLE), 1)
        self.assertIn("the job of the application: a job that the user added by hand", trial.plan(self.pack))
        self.assertIn("approved", trial.approve(logs=self.logs))
        trial.usage("before", "10", "3")
        self.session("one", 500)  # the work of the application
        self.prepared()
        self.assertEqual(trial.mark("application", logs=self.logs), 500)
        trial.usage("after", "14", "4")
        lines = trial.end(self.pack)
        self.assertEqual(lines[0], "Applications are the main cost, not the search. In this trial, setup used 1000 tokens, "
                         "one search 0 (no search ran), and one application 500. That was 4% of your 5-hour limit and 1% of "
                         "your weekly limit.")
        self.assertEqual(lines[1], "Limits now: 60000000 tokens for the weekly agents search. This limit stops work. The limit "
                         "of applications of one week: none, until you set one. The token values for the search only warn.")
        self.assertIn("The application of the trial is one application of this week.", "\n".join(lines))
        self.assertIn("The values that only warn (0: no warning): 0 tokens for one search, and for all searches of one week "
                      "0 tokens as the aim and 0 tokens as the most.", lines)
        settings.set("profile.limits.applications_week", "7")  # only the user sets this limit
        self.assertIn("The limit of applications of one week: 7.", trial.fixed_text(self.pack)[1])
        settings.clear("profile.limits.applications_week")
        text = "\n".join(lines)
        for words in ("session ends with no warning", "API prices", "Do you accept these limits? (ok / change)",
                      "/setup portfolio", "/setup cowork", "/setup timer", "/setup check", "Open points: ",
                      "not enough job sources yet (0 of 3)"):
            self.assertIn(words, text)
        self.assertEqual({step: state for step, state, _, _ in setup_state.steps()}["trial"], "done")

    def test_the_last_screen_names_the_tokens_of_the_search_of_the_score_check_when_the_trial_had_no_search(self):
        self.assertEqual(trial.last_search(), None)
        for name, log in (("2030-06-01-daily", {"sources": [], "tokens": 900, "finished": "2030-06-01T10:00:00"}),
                          ("2030-06-02-daily", {"sources": [], "tokens": 18062, "finished": "2030-06-02T10:00:00"}),
                          ("2030-06-03-daily", {"started": "2030-06-03T10:00:00"})):  # a search that was stopped
            folder = os.path.join(settings.path("runs"), name)
            os.makedirs(folder)
            with open(os.path.join(folder, "pass.json"), "w", encoding="utf-8") as f:
                json.dump(log, f)
        self.assertFalse(setup_limited.search_runs(self.pack))
        text = trial.fixed_text(self.pack)[0]
        self.assertIn("one search 18062 (the model calls of the newest search), and", text)
        self.assertNotIn("no search ran", text)

    def test_the_row_of_the_trial_does_not_hide_the_ad_from_a_later_search(self):
        self.prepared()
        rows = tracker.rows()
        self.assertEqual([row["stage"] for row in rows], [job_applied.NOT_SENT])
        self.assertEqual(job_applied.keys(rows, []), set())  # no applied role: the search keeps the ad
        self.assertFalse(job_applied.matcher(job_applied.keys(rows, []))(EMPLOYER, ROLE))
        self.assertEqual(limits.applications(), 1)  # its documents are made, so it counts in the week

    def test_the_test_form_is_a_page_of_this_computer_and_the_trial_submits_nothing(self):
        server = apply_form.server()
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        address = "http://127.0.0.1:%d/" % server.server_address[1]
        with urllib.request.urlopen(address) as page:
            self.assertIn(b"Test form of an application", page.read())
        with urllib.request.urlopen(address + "state") as state:
            self.assertEqual(json.load(state), {"submissions": 0})


class Tokens(Case):
    def test_the_count_holds_each_session_and_each_model_call_of_a_script(self):
        self.assertIsNone(trial.total(self.logs))  # no log of a session: no number
        self.session("one", 300)
        self.session("two", 200)
        os.makedirs(settings.path("logs"))
        with open(os.path.join(settings.path("logs"), trial.model_call.RECORD), "w", encoding="utf-8") as f:
            f.write(json.dumps({"input_tokens": 40, "output_tokens": 2, "cost_usd": None}) + "\nnot json\n")
        self.assertEqual(trial.total(self.logs), 542)

    def test_each_part_gets_the_tokens_since_the_mark_before_it(self):
        self.session("one", 100)
        trial.approve(logs=self.logs)
        self.session("one", 70)
        self.assertEqual(trial.mark("search", logs=self.logs), 70)
        self.session("two", 30)  # the user went on in a new session
        self.assertEqual(trial.mark("application", logs=self.logs), 30)
        self.assertEqual((self.value("setup"), self.value("search"), self.value("application")), ("100", "70", "30"))

    def test_a_part_that_is_marked_again_keeps_its_count(self):
        self.session("one", 100)
        trial.approve(logs=self.logs)
        self.session("one", 70)
        trial.mark("search", logs=self.logs)
        self.session("one", 5)  # the command ran again after a stop
        self.assertEqual(trial.mark("search", logs=self.logs), 75)
        self.assertEqual(trial.mark("search", logs=os.path.join(self.top, "none")), 75)  # no log now: the count stays

    def test_with_a_working_source_the_trial_has_one_search_and_the_screen_shows_its_tokens(self):
        test = {"state": "works", "list_only": False, "dates": [], "own_titles": False}
        status = {"state": "allowed", "quote": "The deciding sentence.", "link": "http://board-one/terms", "read": "2030-06-01"}
        settings.set(f"sources.{self.pack}.sources", [{"reader": "pages", "address": "http://board-one/jobs", "country": "DE",
                                                        "status": {"pages": status}, "test": test}])
        lines = trial.plan(self.pack)
        self.assertTrue(lines[0].startswith("the trial: one small search; "))
        self.assertIn("the job of the application: the best ad of the search, or a job that the user adds by hand now", lines)
        self.session("one", 100)
        trial.approve(logs=self.logs)
        self.session("one", 70)
        trial.mark("search", logs=self.logs)
        self.session("one", 30)
        trial.mark("application", logs=self.logs)
        self.prepared()
        self.assertIn("setup used 100 tokens, one search 70, and one application 30.", trial.end(self.pack)[0])

    def test_with_no_log_the_given_number_is_saved_and_no_number_is_not_known(self):
        trial.approve(logs=self.logs)
        self.assertEqual(self.value("setup"), trial.UNKNOWN)
        self.assertEqual(trial.mark("search", "1200", logs=self.logs), 1200)
        self.assertEqual(trial.mark("application", logs=self.logs), trial.UNKNOWN)
        self.prepared()
        lines = trial.end(self.pack)
        self.assertIn("setup used not known tokens, one search 1200, and one application not known", lines[0])
        self.assertIn("not known% of your 5-hour limit", lines[0])  # the user gave no value of /usage
        self.assertTrue(lines[-1].startswith("Not known: a number of the trial"), lines[-1])
        self.assertIn("no open point", lines[-1])
        self.assertNotIn(" 0 ", lines[0])

    def test_the_last_screen_and_the_check_show_the_same_open_points(self):
        self.prepared()
        self.run_tool("approve")
        self.run_tool("mark", "application")  # no log: a number of the trial is not known
        self.assertEqual(self.run_tool("end"), 0, self.out)
        shown = self.out.splitlines()
        start = next(n for n, line in enumerate(shown) if line.startswith("Open points: "))
        points = [line for line in shown[start + 1:] if line.startswith("  - ")]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            trial.setup_check.main([])
        check = out.getvalue().splitlines()
        at = next(n for n, line in enumerate(check) if line.startswith("open points: "))
        self.assertEqual(shown[start].split(": ")[1], check[at].split(": ")[1])  # the same count on both screens
        self.assertEqual(points, check[at + 1:])
        self.assertEqual(int(shown[start].split(": ")[1]), len(points))

    def test_a_limit_that_started_new_during_the_trial_gives_no_share(self):
        trial.usage("before", "90", "10")
        trial.usage("after", "5", "12")
        self.assertEqual((trial._share("five"), trial._share("week")), ("not known", "2"))


class ByHand(Case):
    def test_with_forms_by_hand_the_start_screen_promises_no_test_form(self):
        settings.set("computer.forms", "browser")
        self.run_tool("plan")
        self.assertIn("one application that stops before submission, on the local test form", self.out.splitlines()[0])
        settings.set("computer.forms", "by hand")
        self.run_tool("plan")
        first = self.out.splitlines()[0]
        self.assertNotIn("on the local test form", first)
        self.assertIn('"Forms by hand" is recorded: the trial fills no form', first)
        self.assertIn("answer file", first)


class Commands(Case):
    def test_the_approval_is_kept_and_a_second_one_changes_no_count(self):
        for name in ("leads", "processes"):
            os.remove(settings.path(name))  # a new user has no file yet
        self.assertEqual(self.run_tool("approve"), 0)
        self.assertIn("made: leads, processes", self.out)
        self.assertIn("usage before FIVE WEEK", self.out)
        before = self.value("setup")
        with mock.patch.object(trial, "total", lambda logs=None: 100):
            self.assertEqual(self.run_tool("approve"), 0)
        self.assertEqual(self.value("setup"), before)
        self.assertIn("kept: the trial was approved on", self.out)
        self.assertEqual(self.run_tool("plan"), 0)
        self.assertNotIn("approved: no", self.out)

    def test_nothing_is_marked_before_the_approval_and_the_end_needs_the_application_and_its_row(self):
        self.assertEqual(self.run_tool("mark", "search"), 1)
        self.assertIn("did not approve the trial", self.out)
        trial.approve(logs=self.logs)
        self.assertEqual(self.run_tool("end"), 1)
        self.assertIn("mark application", self.out)
        self.assertEqual(self.run_tool("mark", "application", "900"), 0)
        self.assertIn("usage after FIVE WEEK", self.out)
        self.assertEqual(self.run_tool("end"), 1)
        self.assertIn("prepared, not sent", self.out)
        self.prepared()
        self.assertEqual(self.run_tool("end"), 0)
        self.assertEqual(self.run_tool("limits", "accept"), 0)
        self.assertEqual(self.run_tool("end"), 0)
        self.assertIn("The limits were accepted on", self.out)
        self.assertNotIn("Do you accept", self.out)

    def test_the_end_refuses_a_job_card_of_the_prepared_application_that_is_still_in_todo(self):
        trial.approve(logs=self.logs)
        trial.mark("application", "900", logs=self.logs)
        self.prepared()
        card = lambda number, status, company=EMPLOYER: {  # noqa: E731
            "id": number, "status": status, "title": board.card_title(company, ROLE, "German", 80)}
        self.assertEqual(trial.todo_cards([card(7, "todo"), card(8, "doing"), card(9, "todo", "Another employer")]), ["7"])
        with self.assertRaisesRegex(trial.TrialError, "status todo: run `python3 scripts/board.py claim 7`"):
            trial.end(self.pack, cards=[card(7, "todo")])
        self.assertEqual(self.value("shown") if settings_has(trial.KEY + "shown") else "", "")  # no last screen was shown
        self.assertTrue(trial.end(self.pack, cards=[card(7, "doing")]))  # claimed: the card is in doing
        with mock.patch.object(board, "cli", side_effect=RuntimeError("the board cannot run")):
            self.assertEqual(trial.todo_cards(), [])  # no board: the check of setup names the tool

    def test_a_bad_number_and_a_bad_command_are_refused(self):
        self.assertEqual(self.run_tool("usage", "before", "101", "3"), 1)
        self.assertEqual(self.run_tool("usage", "before", "ten", "3"), 1)
        self.assertEqual(self.run_tool("usage", "now", "1", "3"), 2)
        self.assertEqual(self.run_tool("mark", "letter"), 2)
        self.assertEqual(self.run_tool(), 2)

    def test_no_output_holds_a_value_of_the_user(self):
        setup_limited.add_lead(EMPLOYER, ROLE)
        self.prepared()
        printed = []
        for args in (("plan",), ("approve",), ("mark", "application", "5"), ("end",)):
            self.run_tool(*args)
            printed.append(self.out)
        person = [settings.get(f"profile.person.{name}") for name in ("name", "email", "city")]
        for value in (EMPLOYER, ROLE, self.my, *person):
            self.assertNotIn(value, "\n".join(printed))


class CommandFile(unittest.TestCase):
    def setUp(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            text = f.read()
        self.step = text[text.index("## /setup trial"):text.index("## /setup timer")]

    def test_the_step_names_each_command_of_the_tool_and_the_fixed_text(self):
        for words in ("setup_trial.py plan", "setup_trial.py approve", "setup_trial.py usage before", "setup_trial.py usage after",
                      "setup_trial.py mark search", "setup_trial.py mark application", "setup_trial.py end",
                      "setup_trial.py limits accept", "setup_state.py done trial", "setup_state.py later trial",
                      "setup_limited.py link", "job_run.py daily", "`test`", "/usage"):
            self.assertIn(words, self.step)
        for line in trial.TEXT:  # the fixed text of the step is the text of the tool, with its marks for the numbers
            marked = line
            for name in ("setup", "search", "application", "agents", "applications"):  # each is a value of this user
                marked = marked.replace("{%s}" % name, "<n>")
            marked = marked.replace("{five}", "<p>").replace("{week}", "<p>")
            self.assertIn("> " + marked, self.step)

    def test_the_step_says_what_the_trial_never_does(self):
        for words in ("opens no real form", "makes no account", "sends and submits nothing", "Start the trial? (ok / later)"):
            self.assertIn(words, self.step)


if __name__ == "__main__":
    unittest.main()
