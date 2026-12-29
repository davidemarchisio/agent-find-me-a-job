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
import subprocess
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

COMMAND_FILE = os.path.join(ROOT, ".claude", "setup-text.md")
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

    def calls(self, tokens, **more):
        """One more model call of a script, as the token record holds it."""
        os.makedirs(settings.path("logs"), exist_ok=True)
        with open(os.path.join(settings.path("logs"), trial.model_call.RECORD), "a", encoding="utf-8") as f:
            f.write(json.dumps({"input_tokens": tokens, **more}) + "\n")

    def run_tool(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = trial.main(list(args))
        self.out = out.getvalue()
        return code

    def prepared(self, letter=True):
        """The application of the trial is made, and the user read its letter."""
        with contextlib.redirect_stdout(io.StringIO()):
            tracker.main(["add", "--company", EMPLOYER, "--role", ROLE, "--stage", job_applied.NOT_SENT])
        if letter:
            trial._set("letter", "2030-06-01")

    def value(self, name):
        return settings.get(trial.KEY + name)


class Best(Case):
    """The best ad of the search is one with no flag. The rows and the cards are invented."""
    CARDS = [{"id": 7, "status": "todo", "when": "later"}, {"id": 3, "status": "done", "when": "now"},
             {"id": 4, "status": "todo", "when": "now"}, {"id": 5, "status": "todo", "when": "next"}, {"id": 9, "status": "todo"}]
    FAR = 'travel: more than you take (the ad says: "Sie reisen jede Woche.")'

    def best(self, flags):
        """flags: {the number of a card: its flags}. A card with no entry has no saved job."""
        rows = lambda db, card: {"fit_reasons": {"flags": flags[int(card)]}} if int(card) in flags else None  # noqa: E731
        with mock.patch.object(trial.job_cards, "row_for_card", rows):
            return trial.best(self.CARDS)

    def test_the_first_card_with_no_flag_is_taken_and_a_better_one_with_a_flag_is_named(self):
        lines = self.best({4: [self.FAR], 5: ['remote: full (the ad says: "Alles remote.")'], 7: [], 3: []})
        self.assertEqual(lines, [f"left out, it has a flag: job card 4: {self.FAR}", "the job of the application: job card 5"])

    def test_with_a_flag_on_each_card_the_user_decides(self):
        lines = self.best({4: [self.FAR], 5: ["relocation: Kiel (not stated in the ad)"], 7: ["travel: x"]})
        self.assertEqual(lines[0], f"the best job card is 4, and it has a flag: {self.FAR}")
        self.assertIn("Ask the user", lines[1])
        self.assertEqual(len(lines), 2)

    def test_no_card_of_a_search_is_an_error_that_says_what_to_do(self):
        with self.assertRaisesRegex(trial.TrialError, "no job card"):
            self.best({})


class Acceptance(Case):
    def test_the_germany_person_runs_the_trial_to_its_last_screen(self):
        self.session("one", 1000)
        self.assertIn("approved: no. The trial starts new cost: it needs one approval", trial.plan(self.pack))
        self.assertIn("NEEDED", "\n".join(trial.plan(self.pack)))  # the example has no working source and no job by hand
        self.assertEqual(setup_limited.add_lead(EMPLOYER, ROLE), 1)
        self.assertIn("the job of the application: a job that the user added by hand", trial.plan(self.pack))
        state = lambda: {step: state for step, state, _, _ in setup_state.steps()}["trial"]  # noqa: E731
        # the files of the jobs and of the open processes are there from the sources step: they do not start the trial
        self.assertTrue(os.path.exists(settings.path("leads")) and os.path.exists(settings.path("processes")))
        self.assertEqual(state(), "not started")
        self.assertIn("approved", trial.approve(logs=self.logs))
        self.assertEqual(state(), "started")
        trial.usage("before", "10", "3")
        self.session("one", 500)  # the work of the application
        self.prepared()
        self.assertEqual(trial.mark("application", logs=self.logs), 500)
        trial.usage("after", "14", "4")
        rounds = ("The application of the trial used 500 tokens: the script check ran {} times on its documents. This one "
                  "number counts each run, also a run that failed. A normal application needs one run.")
        self.assertIn("The application of the trial used 500 tokens: the script check of an application did not run on "
                      "its documents.", trial.end(self.pack, logs=self.logs))
        folder = os.path.join(self.my, "applications", "beispiel-logistik-lagerleiter")
        with open(os.path.join(folder, trial.verify_application.ROUNDS), "w", encoding="utf-8") as f:
            f.write('{"failed": 2}\n{"failed": 0}\n')  # the script check ran two times on the application
        lines = trial.end(self.pack, logs=self.logs)
        self.assertIn(rounds.format(2), lines)
        self.assertEqual(lines[0], "Applications are the main cost, not the search. In this trial, setup used 1,000 tokens, "
                         "one search 0 (no search ran), and one application 500. That was 4% of your 5-hour limit and 1% of "
                         "your weekly limit.")
        # one sentence says what stops work and what only warns, and a value that is 0 is not in it
        self.assertEqual(lines[1], "Limits now: work stops at 60,000,000 tokens in one week for the agents that read job sites "
                         "in a browser in the weekly search; no value that only warns is set. The applications of one week "
                         "have no limit, until you set one.")
        self.assertIn("The application of the trial is one application of this week.", "\n".join(lines))
        self.assertNotIn(" 0 tokens", "\n".join(lines))
        settings.set("profile.limits.applications_week", "7")  # only the user sets this limit
        settings.set("profile.limits.week_tokens", "900000")
        self.assertEqual(trial.fixed_text(self.pack)[1], "Limits now: work stops at 60,000,000 tokens in one week for the agents "
                         "that read job sites in a browser in the weekly search, and at 7 applications in one week; these "
                         "values only warn: 900,000 tokens as the aim for the searches of one week.")
        settings.clear("profile.limits.applications_week")
        settings.set("profile.limits.week_tokens", "0")
        text = "\n".join(lines)
        for words in ("session ends with no warning", "API prices", "/setup portfolio", "/setup cowork", "/setup timer",
                      "/setup check", "Open points: ", "not enough job sources yet (0 of 3)"):
            self.assertIn(words, text)
        # each next command is a slash command, and the timer line names no answer that the user never gave
        at = lines.index("Next commands:")
        for line in lines[at + 1:lines.index("Optional parts:")] + lines[lines.index("Optional parts:") + 1:][:3]:
            self.assertTrue(line.startswith("  - /"), line)
        self.assertNotIn("when you answered", text)
        # the question is the last line, and the trial itself is no open point of its own last screen
        self.assertTrue(lines[-1].startswith("Do you accept these limits? (ok / change)"))
        self.assertNotIn("the step trial", text)
        self.assertEqual(state(), "started")  # the last screen was shown, and its question has no answer yet
        self.assertEqual(self.run_tool("limits", "accept"), 0)
        self.assertEqual(self.out.splitlines()[1:], ["Setup is finished.", trial.finished()[1]])
        self.assertEqual(trial.finished()[1], "Your next step: the step start is started: run /setup start")  # the first open point
        self.assertEqual(trial.end(self.pack, logs=self.logs)[-2:], trial.finished())  # setup has one fixed closing line
        with mock.patch.object(trial.setup_check, "open_points", lambda steps: []):
            self.assertEqual(trial.finished()[1], "Your next step: /job-search, your first search.")
        self.assertEqual(state(), "done")

    def test_the_last_screen_names_the_first_search_and_no_zero_of_a_later_one(self):
        self.assertEqual(trial.first_search(), None)
        for name, log in (("2030-05-31-daily", {"sources": [], "tokens": 700, "finished": "2030-05-31T10:00:00"}),  # before setup
                          ("2030-06-01-daily", {"sources": [], "tokens": 0, "finished": "2030-06-01T09:00:00"}),  # it had no ad to score
                          ("2030-06-01-daily-2", {"sources": [], "tokens": 89374, "finished": "2030-06-01T10:00:00"}),
                          ("2030-06-02-daily", {"sources": [], "tokens": 18062, "finished": "2030-06-02T10:00:00"}),
                          ("2030-06-03-daily", {"started": "2030-06-03T10:00:00"})):  # a search that was stopped
            folder = os.path.join(settings.path("runs"), name)
            os.makedirs(folder)
            with open(os.path.join(folder, "pass.json"), "w", encoding="utf-8") as f:
                json.dump(log, f)
        self.assertFalse(setup_limited.search_runs(self.pack))
        trial._set("search", 0)  # the search of the trial found no new ad: it called no model
        with mock.patch.object(trial.setup_state, "since", lambda: "2030-06-01T08:00:00+02:00"):
            text = trial.fixed_text(self.pack)[0]
        self.assertIn("one search used 89,374 tokens (your first search).", text)
        self.assertNotIn("no search ran", text)

    def test_the_last_screen_names_the_jobs_to_judge_with_words_and_no_raw_command(self):
        trial.approve(logs=self.logs)
        self.prepared()
        trial.mark("application", logs=self.logs)
        self.assertNotIn("must judge", "\n".join(trial.end(self.pack, logs=self.logs)))  # no such job: no line
        with mock.patch.object(trial.job_cards, "needs_check", lambda db: [{}]), \
                mock.patch.object(trial.os.path, "exists", lambda path: True):
            text = "\n".join(trial.end(self.pack, logs=self.logs))
        self.assertIn('Jobs that you must judge: 1. Type "show the jobs to judge" to see them.', text)
        self.assertNotIn("job_cards.py", text)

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
        self.calls(70)  # the search: the model calls of its scripts
        self.session("one", 5000)  # in the same time the session worked on another thing: no tokens of the search
        self.assertEqual(trial.mark("search", logs=self.logs), 70)
        self.session("two", 30)  # the user went on in a new session
        self.assertEqual(trial.mark("application", logs=self.logs), 30)
        self.assertEqual((self.value("setup"), self.value("search"), self.value("application")), ("100", "70", "30"))

    def test_a_text_read_again_from_the_cache_is_not_counted_and_a_session_from_before_setup_is_not_counted(self):
        with open(os.path.join(self.logs, "one.jsonl"), "w", encoding="utf-8") as f:
            for n, (day, usage) in enumerate((
                    ("2030-01-01", {"input_tokens": 9000}),  # a session of this folder from before setup
                    ("2030-06-02", {"input_tokens": 10, "output_tokens": 5, "cache_creation_input_tokens": 100,
                                    "cache_read_input_tokens": 3000000}))):
                f.write(json.dumps({"type": "assistant", "timestamp": f"{day}T10:00:00Z",
                                    "message": {"id": f"reply-{n}", "usage": usage}}) + "\n")
        self.calls(40, cache_read_input_tokens=70000, time="2030-06-02T10:00:00+00:00")
        self.calls(8000, time="2030-01-01T10:00:00+00:00")
        self.assertEqual(trial.run_metrics.work(self.logs), 9115)  # no time: each reply, and no cache read
        self.assertEqual(trial.run_metrics.work(self.logs, "2030-06-01T00:00:00+00:00"), 115)
        self.assertEqual(trial.run_metrics.calls("2030-06-01T00:00:00+00:00"), 40)
        with mock.patch.object(trial.setup_state, "since", lambda: "2030-06-01T00:00:00+00:00"):
            self.assertEqual(trial.total(self.logs), 155)

    def test_the_helpers_of_a_session_are_counted_also_when_the_session_was_started_in_another_folder(self):
        def reply(name, tokens, *folders):
            os.makedirs(os.path.join(self.top, *folders), exist_ok=True)
            with open(os.path.join(self.top, *folders, f"{name}.jsonl"), "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "assistant", "message": {"id": name, "usage": {"input_tokens": tokens}}}) + "\n")
        reply("one", 1, "logs")
        reply("helper", 20, "logs", "one", "subagents")
        reply("helper-of-a-workflow", 300, "logs", "one", "subagents", "workflows", "w1")
        reply("here", 4000, "other-folder")
        reply("helper-here", 50000, "other-folder", "here", "subagents")
        reply("stranger", 600000, "other-folder")  # another session of that folder: no work of setup
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": ""}):
            self.assertEqual(trial.run_metrics.work(self.logs), 321)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "here"}):
            self.assertEqual(trial.run_metrics.work(self.logs), 54321)
            self.assertEqual(trial.run_metrics.work(os.path.join(self.top, "none")), 54000)  # no record of the folder of the repo

    def test_a_record_that_is_gone_gives_no_count_of_zero(self):
        self.session("one", 100)
        self.assertEqual(trial.setup_state.measure("start", self.logs), 100)
        os.remove(os.path.join(self.logs, "one.jsonl"))
        self.session("two", 30)
        self.assertIsNone(trial.setup_state.measure("computer", self.logs))
        self.session("two", 5)
        self.assertEqual(trial.setup_state.measure("cv", self.logs), 5)

    def test_a_step_with_no_measure_never_shows_zero_of_the_limit(self):
        self.assertEqual(trial.setup_state.of_limit(12, 60), "12 of 60")
        self.assertEqual(trial.setup_state.of_limit(259080, "60000000"), "259,080 of 60,000,000")
        self.assertEqual(trial.setup_state.of_limit(0, 60), "not measured: no record of a session of the agent program is "
                         "found. The limit of 60 cannot stop this step")

    def test_each_step_gets_its_measured_tokens_and_the_last_screen_shows_them_or_the_cause(self):
        state = trial.setup_state
        self.assertIsNone(state.measure("start", os.path.join(self.top, "none")))  # no record: no number, and no estimate
        self.assertEqual(state.token_lines(), [
            "Tokens of each step: not measured: no record of a session of the agent program is found."])
        self.session("one", 100)
        self.assertEqual(state.measure("start", self.logs), 100)
        self.session("one", 40)
        self.calls(2)
        self.assertEqual(state.measure("computer", self.logs), 42)
        self.session("one", 8)
        self.assertEqual(state.measure("computer", self.logs), 8)  # the step went on after a stop: its tokens are added
        lines = state.token_lines()
        self.assertEqual(lines[1:3], ["  - start: 100", "  - computer: 50"])
        self.assertEqual(lines[3:], ["  - not measured, the step ended before the system measured: cv, region, targets, "
                                     "sources, accounts, forms, trial"])  # one line, and not one for each step
        self.assertIn("a text that is read again from the cache is not counted", lines[0])

    def test_no_text_asks_the_session_for_its_own_tokens_and_the_plan_share_is_optional(self):
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(ROOT, ".claude", "commands", "setup-region.md"), encoding="utf-8") as f:
            text += f.read()
        for old in ("<the number of tokens that this step used in this session>", "give the count that the session shows",
                    "tokens PACK <number>", "Give the count of the session"):
            self.assertNotIn(old, text)
        for words in ("python3 scripts/setup_pack.py tokens`", "python3 scripts/setup_sources.py tokens PACK\n",
                      "python3 scripts/setup_region.py tokens PACK\n", "Never give a number of your own",
                      "The plan share is optional"):
            self.assertIn(words, text)
        self.assertIn("plan share, optional", trial.ASK_USAGE)

    def test_a_part_that_is_marked_again_keeps_its_count(self):
        self.session("one", 100)
        trial.approve(logs=self.logs)
        self.calls(70)
        trial.mark("search", logs=self.logs)
        self.calls(5)  # the command ran again after a stop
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
        self.calls(70)
        trial.mark("search", logs=self.logs)
        self.session("one", 30)
        trial.mark("application", logs=self.logs)
        self.prepared()
        lines = trial.end(self.pack, logs=self.logs)
        self.assertIn("setup used 100 tokens, one search 70, and one application 30.", lines[0])
        self.assertIn("  - trial: 200", lines)  # the trial is measured before its own last screen
        self.assertNotIn("trial", next(line for line in lines if line.startswith("  - not measured")))

    def test_with_no_log_the_given_number_is_saved_and_no_number_is_not_known(self):
        trial.approve(logs=self.logs)
        self.assertEqual(self.value("setup"), trial.UNKNOWN)
        self.assertEqual(trial.mark("search", "1200", logs=self.logs), 1200)
        self.assertEqual(trial.mark("application", logs=self.logs), trial.UNKNOWN)
        self.prepared()
        lines = trial.end(self.pack, logs=self.logs)
        self.assertEqual(lines[0], "Applications are the main cost, not the search. In this trial, one search used 1,200 "
                         "tokens. Not measured: setup and one application.")  # no value of /usage: no plan share
        self.assertNotIn(trial.UNKNOWN + " tokens", "\n".join(lines))
        self.assertNotIn(trial.UNKNOWN + "%", "\n".join(lines))

    def test_with_nothing_measured_the_last_screen_says_so_in_one_line(self):
        trial.approve(logs=self.logs)
        with mock.patch.object(trial.setup_limited, "search_runs", lambda pack: True):
            trial.mark("application", logs=self.logs)
            self.prepared()
            lines = trial.end(self.pack, logs=self.logs)
        self.assertEqual(lines[0], "Applications are the main cost, not the search. The tokens of this trial were not measured.")
        self.assertEqual([line for line in lines if "not measured" in line], lines[:1])
        self.assertNotIn("%", "\n".join(lines))
        self.assertNotIn("not known tokens", "\n".join(lines))

    def test_the_last_screen_and_the_check_show_the_same_open_points(self):
        self.prepared()
        self.run_tool("approve")
        self.run_tool("mark", "application")  # no log: a number of the trial is not known
        self.assertEqual(self.run_tool("end"), 0, self.out)
        self.run_tool("limits", "accept")  # before the accept, the check names the trial itself as open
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

    def test_with_the_browser_part_open_the_trial_says_what_it_tests_and_names_the_command(self):
        settings.clear("computer.forms")  # the user was not at the computer: the browser part is put off
        settings.set("setup-state.steps.accounts", "later")
        self.run_tool("plan")
        first = self.out.splitlines()[0]
        self.assertNotIn("on the local test form", first)
        for words in ("The browser part of the accounts step is open", "the trial fills no form", "answer file",
                      "/setup browser"):
            self.assertIn(words, first)
        settings.set("computer.forms", "own browser")  # the browser part is done: the trial fills the test form
        settings.clear("setup-state.steps.accounts")
        self.run_tool("plan")
        self.assertIn("on the local test form", self.out.splitlines()[0])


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
        self.assertEqual(self.run_tool("mark", "application", "900"), 2)  # the command takes no number of the agent
        self.assertEqual(self.run_tool("mark", "application"), 0)
        self.assertIn("usage after FIVE WEEK", self.out)
        self.assertEqual(self.run_tool("end"), 1)
        self.assertIn("prepared, not sent", self.out)
        self.prepared()
        self.assertEqual(self.run_tool("end"), 0)
        self.assertEqual(self.run_tool("limits", "accept"), 0)
        self.assertEqual(self.run_tool("end"), 0)
        self.assertIn("The limits were accepted on", self.out)
        self.assertNotIn("Do you accept", self.out)

    def test_the_user_reads_the_two_documents_of_the_trial_before_the_last_screen(self):
        trial.approve(logs=self.logs)
        trial.mark("application", logs=self.logs)
        self.prepared(letter=False)
        self.assertEqual(self.run_tool("documents"), 1)  # no compiled document yet
        folder = os.path.join(self.my, "applications", "beispiel-logistik-lagerleiter")
        for name in ("cv.pdf", "cover-letter.pdf"):
            with open(os.path.join(folder, name), "wb") as f:
                f.write(b"%PDF")
        windows = "W" + ":\\applications\\"  # joined from parts: no fixed path of a computer is in a shared file
        run = lambda command, **more: subprocess.CompletedProcess(command, 0, windows + os.path.basename(command[-1]) + "\n", "")  # noqa: E731
        with mock.patch("setup_cv.setup_computer._system", lambda: "wsl"), \
                mock.patch("setup_cv.shutil.which", lambda name: name), mock.patch("setup_cv.subprocess.run", run):
            self.assertEqual(self.run_tool("documents"), 0)
        self.assertEqual(self.out.splitlines()[:2], [f"the CV: {windows}cv.pdf", f"the letter: {windows}cover-letter.pdf"])
        self.assertIn('"Is each fact in the letter yours? (ok / change)"', self.out)
        self.assertEqual(self.run_tool("end"), 1)  # the question has no answer yet: no last screen
        self.assertIn("run `documents`, ask its question, and run `letter ok`", self.out)
        self.assertEqual(self.run_tool("letter", "ok"), 0)
        self.assertEqual(self.run_tool("end"), 0)
        self.assertIn("said that each fact in the letter is yours", self.out)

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
        for args in (("plan",), ("approve",), ("mark", "application"), ("end",)):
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
            # each number is a value of this user: the text shows the sentence with each limit set
            marked = marked.replace("{limits}", trial.limits_line("<n>", "<n>", dict.fromkeys(dict(trial.WARNS), "<n>")))
            with mock.patch.object(trial, "_share", lambda name: "<p>"):
                marked = marked.replace("{used}", trial._used(dict.fromkeys(("setup", "search", "application"), "<n>")))
            self.assertIn("> " + marked, self.step)

    def test_the_step_says_what_the_trial_never_does(self):
        for words in ("opens no real form", "makes no account", "sends and submits nothing", "Start the trial? (ok / later)"):
            self.assertIn(words, self.step)


if __name__ == "__main__":
    unittest.main()
