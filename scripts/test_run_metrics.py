#!/usr/bin/env python3
"""Tests of the run list (scripts/run_metrics.py): the self-test of the metrics.

Each run folder and each session log is made in a temporary folder. The week limit comes from a
personal folder in a temporary place. Each source name, session and number is invented.

Run: python3 scripts/test_run_metrics.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import run_metrics  # noqa: E402
import settings  # noqa: E402
from test_job_flags import make_person  # noqa: E402

OPUS = "claude-opus-5-5"
M = 10 ** 6
AIM, MOST = 100 * M, 180 * M  # the aim and the most of a week in these tests


def write(path, *items):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(x if isinstance(x, str) else json.dumps(x) + "\n" for x in items), encoding="utf-8")


def reply(at, model, msg_id=None, **usage):
    return {"type": "assistant", "timestamp": at, "message": {"id": msg_id or at, "model": model, "usage": usage}}


def human(at, kind="human"):
    return {"type": "user", "timestamp": at, "origin": {"kind": kind}}


def said(at, *texts, stop="end_turn"):
    return {"type": "assistant", "timestamp": at, "message": {"stop_reason": stop, "content": [{"type": "text", "text": t} for t in texts]}}


def refused(at):
    return {"type": "user", "timestamp": at, "message": {"content": [
        {"type": "tool_result", "is_error": True, "content": "The user doesn't want to proceed"}]}}


class Case(unittest.TestCase):
    def setUp(self):
        self.my = Path(make_person(self, profile={"limits.week_tokens": AIM, "limits.week_max_tokens": MOST}))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.runs, self.logs = Path(folder.name) / "runs", Path(folder.name) / "logs"

    def search(self, name, tokens=None, sid=None, **more):
        """The folder of one search with its log; started and finished on the date of the name."""
        folder, day, label = self.runs / name, name[:10], name[11:].split("-")[0]
        write(folder / "mode.txt", label + "\n")
        log = {"pass": label, "started": f"{day}T07:05:00+00:00", "finished": f"{day}T08:30:00+00:00", "card_ids": ["7"], **more}
        write(folder / "pass.json", log if tokens is None else {**log, "tokens": tokens})
        if sid:
            run_metrics.record(folder, sid)
        return folder

    def row(self, folder, shared=()):
        return run_metrics.row(folder, self.logs, set(shared))


class PriceTest(Case):
    def test_the_cache_read_price_is_the_published_price(self):
        read = {"cache_read_input_tokens": 1_000_000}
        for model, usd in (("claude-sonnet-5-5", 0.10), ("claude-sonnet-5-6", 0.10), ("sonnet", 0.10), ("claude-opus-5-5", 0.20),
                           ("claude-opus-5-6", 0.20), ("opus", 0.20), ("claude-haiku-5-5", 0.01), ("haiku", 0.01),
                           ("claude-fable-5-2", 0.20), ("claude-sonnet-5-6-20261001", 0.10)):
            self.assertAlmostEqual(run_metrics.price(model, read), usd, places=12, msg=model)
        self.assertRegex(run_metrics.PRICES_DATE, r"^\d{4}-\d{2}-\d{2}$")

    def test_each_kind_of_token_has_its_price(self):
        usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_creation_input_tokens": 1_000_000,
                 "cache_creation": {"ephemeral_1h_input_tokens": 400_000}}
        self.assertAlmostEqual(run_metrics.price("sonnet", usage), 2 + 10 + 2 * (1.25 * 0.6 + 2 * 0.4))
        self.assertEqual(run_metrics.price("haiku", {"output_tokens": None, "input_tokens": "3"}), 0)  # a bad number counts 0

    def test_an_unknown_model_has_no_price_and_its_row_shows_a_question_mark(self):
        for model in ("new-model", "", None, 5, "claude-sonnet-4"):
            self.assertIsNone(run_metrics.price(model, {"output_tokens": 5}))
        write(self.logs / "s2.jsonl", reply("2026-10-31T08:00:00Z", "new-model", output_tokens=5),
              reply("2026-10-31T08:30:00Z", OPUS, output_tokens=5))
        row = self.row(self.search("2026-10-31-daily", 0, "s2"))
        self.assertEqual((row[3], row[4]), ("0.0", "?"))
        self.assertIn("no price for new-model", row[-1])
        folder = self.search("2026-11-01-daily", 7)  # a model call of the search with a model that the table does not hold
        write(folder / "tokens.jsonl", {"model": "other-model", "output_tokens": 7}, {"model": "other-model", "error": "x"})
        self.assertEqual((self.row(folder)[4], self.row(folder)[-1]), ("?", "no price for other-model"))


class SessionTest(Case):
    def test_the_numbers_of_one_session(self):
        usage = dict(input_tokens=10, output_tokens=100, cache_read_input_tokens=2000, cache_creation_input_tokens=1000)
        injected = [{"type": "user", "isMeta": True, "message": {"content": "skill text"}},
                    {"type": "user", "isCompactSummary": True, "message": {"content": "summary"}},
                    {"type": "user", "message": {"content": "<task-notification>done</task-notification>"}},
                    {"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "x"}}]
        # one reply in two lines; only the second has the split of the cache write (all 1 hour), so it is the one that counts
        write(self.logs / "s1.jsonl", human("2026-11-08T08:00:00Z"), human("2026-11-08T08:01:00Z", "skill"), *injected,
              reply("2026-11-08T09:00:00Z", OPUS, "m1", **usage),
              reply("2026-11-08T09:00:00Z", OPUS, "m1", **usage, cache_creation={"ephemeral_1h_input_tokens": 1000}),
              "not json\nnull\n", {"type": "system", "timestamp": "not a time"}, {"type": "user", "message": "not a dict"},
              {"type": "user", "origin": "human"}, refused("2026-11-08T10:00:00Z"))
        write(self.logs / "s1" / "subagents" / "a.jsonl",
              reply("2026-11-08T13:00:00Z", "sonnet", output_tokens=50, cache_creation_input_tokens=500))  # no split: 5 minutes
        got = run_metrics.session(self.logs, "s1")
        cost = (4 * (10 + 2 * 1000) + 20 * 100 + 0.2 * 2000 + 2 * 1.25 * 500 + 10 * 50) / 1e6
        self.assertEqual((got["tokens"], got["typed"], got["denied"], got["unpriced"]), (3660, 1, 1, set()))
        self.assertAlmostEqual(got["cost"], cost, places=12)
        self.assertEqual(len(got["times"]), 5)  # the lines of the main log with a time; the subagent adds none
        self.assertIsNone(run_metrics.session(self.logs, "gone"))

    def test_odd_lines_of_a_log(self):
        write(self.logs / "s3.jsonl", *[{"type": "assistant", "message": {"model": OPUS, "usage": {"output_tokens": 10}}}] * 2)
        self.assertEqual(run_metrics.session(self.logs, "s3")["tokens"], 20)  # two replies with no id are two replies
        write(self.logs / "s4.jsonl",
              reply("2026-11-08T09:00:00Z", OPUS, "a", cache_creation_input_tokens=1000, cache_creation={"ephemeral_1h_input_tokens": 400}),
              reply("2026-11-08T09:01:00Z", OPUS, "b", cache_creation_input_tokens=100,
                    cache_creation={"ephemeral_1h_input_tokens": 300}))  # more for 1 hour than was written
        self.assertAlmostEqual(run_metrics.session(self.logs, "s4")["cost"], 4 * (1.25 * 600 + 2 * 400 + 2 * 100) / 1e6, places=12)
        write(self.logs / "s5.jsonl", {"type": "assistant", "message": {"id": "x", "usage": [1]}},
              reply("2026-11-08T09:00:00Z", OPUS, "y", output_tokens=7, cache_creation="bad"),
              reply("2026-11-08T09:01:00Z", OPUS, "z", output_tokens=None, input_tokens="3"))
        self.assertEqual(run_metrics.session(self.logs, "s5")["tokens"], 7)
        write(self.logs / "s0.jsonl", {"type": "user", "timestamp": "2026-10-30T08:00:00Z", "message": {"content": "hi"}},
              {"type": "user", "message": {"content": "<command-name>/x</command-name>"}},
              {"type": "user", "message": {"content": "<bash-input>ls</bash-input>"}})  # an older log: no origin
        self.assertEqual(run_metrics.session(self.logs, "s0")["typed"], 2)
        write(self.logs / "s7.jsonl", {"type": "user", "timestamp": "2026-11-09T07:30:00", "message": {"content": "hi"}})
        self.assertIsNotNone(run_metrics.session(self.logs, "s7")["times"][0].tzinfo)  # a time with no zone gets one
        self.assertEqual(self.row(self.search("2026-11-09-daily", 0, "s7"))[8], "1")  # and is compared with no error
        self.assertEqual(run_metrics.text(self.logs), "")  # a folder cannot be read as a file
        self.assertEqual((run_metrics.local("2026-11-09T08:00:00"), run_metrics.local("x")),
                         (datetime(2026, 11, 9, 8).astimezone(), None))


class RunListTest(Case):
    def setUp(self):
        super().setUp()
        write(self.logs / "s6.jsonl", human("2026-11-09T07:00:00Z"),
              said("2026-11-09T07:06:00Z", "Slow feed?", "The search runs."),  # it ends with a statement: no question
              human("2026-11-09T07:30:00Z"),  # a question of the user about the state: no interruption
              refused("2026-11-09T07:40:00Z"),
              said("2026-11-09T07:45:00Z", "Shall I go on?"), human("2026-11-09T07:50:00Z"),  # the run asked
              said("2026-11-09T07:55:00Z", "Which one?", stop="tool_use"), human("2026-11-09T07:56:00Z"),  # no stop
              {"type": "assistant", "timestamp": "2026-11-09T08:00:00Z", "message": {"content": [
                  {"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}},  # the run asked
              human("2026-11-09T09:00:00Z"),  # after the end of the search: no interruption
              reply("2026-11-09T07:01:00Z", OPUS, output_tokens=1_000_000))
        self.one = self.search("2026-11-09-daily", 120 * M, "s6", off=["feed:off"], expired=2, sources=[
            {"source": "inbox", "ok": 1, "leads": 5, "error": None, "cards": 1},
            {"source": "feed:a", "ok": 1, "leads": 3, "error": "2 leads without a company | title", "cards": 0},
            {"source": "feed:x", "ok": 1, "leads": 4, "error": None, "cards": 0},
            {"source": "a|b\nc", "ok": 1, "leads": 1, "error": None, "cards": 1},
            {"source": "feed:y", "ok": 0, "leads": 0, "error": "TimeoutError('no answer')", "cards": 0},
            {"source": "feed:quiet", "ok": 1, "leads": 0, "error": None},  # no cards key
            {"source": "ats:Kranwerk", "ok": 1, "leads": 0, "error": None, "cards": 0}])  # no open job is normal there
        write(self.one / "tokens.jsonl", {"cost_usd": 0.25}, {"cost_usd": 0.25}, {"error": "x"},
              {"model": "haiku", "input_tokens": 1_000_000})
        write(self.one / "agent_tokens.jsonl", {"source": "feed:x", "model": "sonnet", "input_tokens": 1_000_000, "output_tokens": 500_000},
              {"source": "feed:x", "output_tokens": None}, {"model": "sonnet"}, "bad line\n",
              {"source": "a|b\nc", "cost_usd": 0, "output_tokens": 250_000})  # the name of the log and of the table agree
        self.two = self.search("2026-11-15-daily", 40 * M, "s6", sources=[{"source": "inbox", "ok": 1, "leads": 0, "error": None, "cards": 0}])
        self.three = self.runs / "2026-11-15-daily-2"
        write(self.three / "pass.json", {"pass": "daily", "started": "bad", "error": "boom"})  # stopped, with no token count
        self.four = self.search("2026-11-16-weekly", 10 * M, sources=[
            {"source": "feed:y", "ok": 0, "leads": 0, "error": "x"}, {"source": "feed:ok", "ok": 1, "leads": 2, "error": None},
            {"source": "feed:quiet", "ok": 1, "leads": 0, "error": None, "cards": 0}])
        (self.runs / "2026-10-28-daily").mkdir()  # a folder with no pass.json is no run

    def test_the_row_of_a_search_adds_its_model_calls_and_its_session(self):
        # 85 minutes; 120M + 1M tokens; 20.00 (session) + 0.50 (lines with a cost) + 0.10 + 7.00 (lines with a model)
        self.assertEqual(self.row(self.one), ["2026-11-09-daily", "daily", "1.4", "121.0", "27.60", "5/1/1", "13", "1",
                                              "5", "1", "0.5", "3", "closed 2"])
        self.assertEqual(self.row(self.one, shared=["s6"])[-1], "shared session s6; closed 2")
        self.assertEqual(self.row(self.two)[11], "0")  # the same session, but its messages came in the first search
        four = self.row(self.four)
        self.assertEqual((four[2:5], four[8:12]), (["1.4", "10.0", "0.00"], ["-"] * 4))  # no session: no numbers of the talk
        three = self.row(self.three)
        self.assertEqual((three[1:8], three[8:12]), (["daily", "?", "?", "?", "?", "?", "?"], ["?"] * 4))

    def test_the_mistakes_that_were_found_after_a_search_are_in_the_notes_of_its_row(self):
        """The file of mistakes of the folder of a search: each named card counts one time, and a line with no card counts as one."""
        self.assertEqual(run_metrics.logged_faults(self.one), 0)  # no file
        write(self.one / run_metrics.FAULTS, {"date": "2026-11-10", "what": "one job in two cards", "cards": [1, 2], "found_by": "the user"},
              {"what": "a wrong score", "cards": ["2", 3]}, {"what": "a wrong employer"}, "no JSON\n", {"what": "x", "cards": "no list"})
        self.assertEqual(run_metrics.logged_faults(self.one), 5)  # the cards 1, 2 and 3, and two lines that name no card
        self.assertEqual(self.row(self.one)[-1], "closed 2; mistakes 5")
        self.assertNotIn("mistakes", self.row(self.two)[-1])
        self.assertIn("closed 2; mistakes 5", "\n".join(run_metrics.render(self.runs, self.logs) or []) + (self.runs / "runs.md").read_text())

    def test_the_command_fault_adds_one_line_to_the_file_of_mistakes_of_the_named_search(self):
        day = datetime(2026, 11, 10).date()
        line = run_metrics.add_fault(self.one.name, " one job\n in two cards ", ["12", 7], "user", self.runs, day)
        self.assertEqual(line, {"date": "2026-11-10", "what": "one job in two cards", "cards": [12, 7], "found_by": "the user"})
        run_metrics.add_fault(self.one.name, "a wrong employer", runs=self.runs, today=day)
        self.assertEqual([json.loads(text) for text in (self.one / run_metrics.FAULTS).read_text().splitlines()],
                         [line, {"date": "2026-11-10", "what": "a wrong employer", "cards": [], "found_by": "the agent"}])
        self.assertEqual(self.row(self.one)[-1], "closed 2; mistakes 3")
        for name, what, cards, by in (("2026-10-28-daily", "x", [], "agent"), ("../" + self.one.name, "x", [], "agent"),
                                      (self.one.name, " ", [], "agent"), (self.one.name, "x", ["a"], "agent"),
                                      (self.one.name, "x", [], "other")):  # no search, a path, no text, no number, no finder
            self.assertRaises(ValueError, run_metrics.add_fault, name, what, cards, by, self.runs, day)
        self.assertEqual(len((self.one / run_metrics.FAULTS).read_text().splitlines()), 2)

    def test_a_search_with_a_model_program_that_reports_no_tokens_shows_not_measured(self):
        folder = self.search("2026-11-20-daily", 0, sources=[])
        write(folder / "tokens.jsonl", {"model": "small", "input_tokens": 0, "measured": False})
        row = self.row(folder)
        self.assertEqual((row[3], row[4]), ("not measured", "?"))  # the cells of the tokens and of the cost
        self.assertIn("the model program reports no tokens", row[-1])

    def test_a_session_whose_log_is_gone_gives_question_marks(self):
        row = self.row(self.search("2026-11-01-daily", 5, "gone"))
        self.assertEqual((row[2:5], row[-1]), (["?"] * 3, "log missing: gone"))
        printed = run_metrics.render(self.runs, self.logs)  # the printed table leaves this row out, and the file keeps it
        self.assertNotIn("2026-11-01-daily |", printed.split("\n\n")[0])
        self.assertNotIn("log missing", printed.split("\n\n")[0])
        self.assertIn("| 2026-11-01-daily | daily | ? | ? | ? |", (self.runs / "runs.md").read_text(encoding="utf-8"))

    def test_the_table_of_the_sources_flags_waste_and_gaps(self):
        self.assertEqual(run_metrics.yields([self.one, self.two, self.three])[2:], [
            "| 2026-11-09-daily | inbox | ok | 5 | 1 | 0.00 |  |",
            "| 2026-11-09-daily | feed:a | partial: 2 leads without a company / title | 3 | 0 | 0.00 |  |",
            "| 2026-11-09-daily | feed:x | ok | 4 | 0 | 1.50 | tokens, no cards |",
            "| 2026-11-09-daily | a/b c | ok | 1 | 1 | 0.25 |  |",
            "| 2026-11-09-daily | feed:y | failed: TimeoutError('no answer') | 0 | 0 | 0.00 | failed |",
            "| 2026-11-09-daily | feed:quiet | ok | 0 | ? | 0.00 | no leads |",
            "| 2026-11-09-daily | ats:Kranwerk | ok | 0 | 0 | 0.00 |  |",
            "| 2026-11-09-daily | feed:off | off | - | - | - | off |",
            "| 2026-11-15-daily | inbox | ok | 0 | 0 | 0.00 |  |",  # no lead by hand is no gap
            "| 2026-11-15-daily-2 | (no sources logged) | ? | ? | ? | ? |  |"])

    def test_each_printed_table_says_what_it_counts(self):
        searches, weeks, flagged = run_metrics.render(self.runs, self.logs).split("\n\n")
        self.assertEqual(searches.splitlines()[:2], [run_metrics.COUNTED, "| " + " | ".join(run_metrics.HEADER) + " |"])
        for words in ("the whole session that ran it", "read again from its cache", "such as setup", "It is no bill"):
            self.assertIn(words, run_metrics.COUNTED)
        self.assertTrue(weeks.startswith(run_metrics.WEEKS + "\n| Week from |"), weeks)
        self.assertIn("The limit that stops work counts less", run_metrics.WEEKS)  # why its number is another one
        self.assertIn("python3 scripts/limits.py status", run_metrics.WEEKS)
        self.assertTrue(flagged.startswith(run_metrics.FLAGGED + "\n| Run | Source |"), flagged)
        self.assertIn(run_metrics.COUNTED, (self.runs / "runs.md").read_text(encoding="utf-8"))

    def test_render_writes_the_file_and_returns_the_newest_rows(self):
        printed = run_metrics.render(self.runs, self.logs)
        table = (self.runs / "runs.md").read_text(encoding="utf-8")
        self.assertFalse((self.runs / "runs.md.tmp").exists())
        self.assertEqual(table.split("## Tokens")[0].count("\n| 20"), 4)  # the file keeps each row
        self.assertNotIn("2026-10-28", table)
        self.assertIn(run_metrics.PRICES_DATE, table)
        self.assertIn("shared session s6", printed)  # s6 is in two run folders
        # s6 is in two searches of week 46: its 1M tokens count one time there
        self.assertIn("| Week from | Runs | Tokens M | % of the aim (100M) | % of the most (180M) | Status |", table)
        self.assertIn("| 2026-11-09 | 3 | 161.0 | 161% | 89% | WARNING: 80% of the 180M most, ? in 1 run |", table)
        self.assertIn("| 2026-11-16 | 1 | 10.0 | 10% | 6% | ok |", printed)
        # the flagged sources of the newest search; runs.md keeps each search
        self.assertIn("| 2026-11-16-weekly | feed:y | failed: x | 0 | ? | 0.00 | failed |", printed)
        self.assertIn("| 2026-11-16-weekly | feed:quiet | ok | 0 | 0 | 0.00 | no leads |", printed)
        self.assertNotIn("| 2026-11-16-weekly | feed:ok |", printed)
        self.assertNotIn("feed:x", printed)
        self.assertIn("| feed:x | ok | 4 | 0 | 1.50 | tokens, no cards |", table)
        self.assertNotIn(str(self.my), table)

    def test_a_week_warns_from_80_percent_of_the_aim_and_of_the_most(self):
        self.assertEqual([run_metrics.status(t, AIM, MOST, 0) for t in (79.9e6, 80e6, 99.9e6, 100e6, 143.9e6, 144e6, 180e6, 180.1e6)],
                         ["ok", *["WARNING: 80% of the 100M aim"] * 2, *["OVER the 100M aim"] * 2,
                          *["WARNING: 80% of the 180M most"] * 2, "OVER the 180M most"])
        self.assertEqual(run_metrics.status(1e6, AIM, MOST, 2), "ok, ? in 2 runs")

    def test_with_the_default_values_no_week_gets_a_warning(self):
        settings.clear("profile.limits.week_tokens")
        settings.clear("profile.limits.week_max_tokens")
        self.assertEqual((settings.get("profile.limits.week_tokens"), settings.get("profile.limits.week_max_tokens")), (0, 0))
        run_metrics.render(self.runs, self.logs)
        table = (self.runs / "runs.md").read_text(encoding="utf-8")
        self.assertIn("| Week from | Runs | Tokens M | % of the aim (no value) | % of the most (no value) | Status |", table)
        self.assertIn("| 2026-11-09 | 3 | 161.0 | - | - | no value, ? in 1 run |", table)
        self.assertNotIn("WARNING", table.split("## Tokens of each week")[1].split("##")[0])

    def test_the_week_values_come_from_the_profile(self):
        settings.set("profile.limits.week_max_tokens", str(400 * M))
        self.assertIn("| 2026-11-09 | 3 | 161.0 | 161% | 40% | OVER the 100M aim, ? in 1 run |", run_metrics.render(self.runs, self.logs))
        settings.set("region.{}.week_start".format("de"), "tuesday")  # each search of a Monday is in the week before
        table = run_metrics.render(self.runs, self.logs)
        self.assertIn("| 2026-11-03 | 1 | 121.0 | 121% | 30% | OVER the 100M aim |", table)
        self.assertIn("| 2026-11-10 | 3 | 51.0 | 51% | 13% | ok, ? in 1 run |", table)
        settings.set("region.{}.week_start".format("de"), "monday")
        settings.set("profile.limits.week_tokens", "0")  # the aim is off: the most still warns
        self.assertIn("| 2026-11-16 | 1 | 10.0 | - | 2% | ok |", run_metrics.render(self.runs, self.logs))
        self.assertEqual(run_metrics.status(390e6, 0, 400e6, 0), "WARNING: 80% of the 400M most")
        settings.set("profile.limits.week_max_tokens", "0")  # both are off: no warning
        self.assertIn("| 2026-11-09 | 3 | 161.0 | - | - | no value, ? in 1 run |", run_metrics.render(self.runs, self.logs))

    def test_a_new_personal_folder_gets_a_list_with_no_row(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.logs)}):
            printed = run_metrics.render()
            self.assertEqual(run_metrics.session_logs().parent, self.logs / "projects")
            self.assertRegex(run_metrics.session_logs().name, r"^[A-Za-z0-9-]+$")
        self.assertNotIn("| Run |", printed)  # no row that the table can fill: the run table is not printed
        self.assertTrue((self.my / "search" / "runs" / "runs.md").exists())
        with mock.patch.dict(os.environ, {"HOME": str(self.logs)}):
            os.environ.pop("CLAUDE_CONFIG_DIR", None)
            self.assertEqual(run_metrics.session_logs().parent, self.logs / ".claude" / "projects")

    def test_record_adds_the_session_one_time_and_needs_its_variable(self):
        with mock.patch.dict(os.environ), mock.patch.object(run_metrics, "render", lambda: "the list"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
            with self.assertRaises(SystemExit) as stop:
                run_metrics.main(["record", str(self.four)])
            self.assertIn("CLAUDE_CODE_SESSION_ID", str(stop.exception.code))
            os.environ["CLAUDE_CODE_SESSION_ID"] = "s1"
            run_metrics.main(["record", str(self.one)])
            run_metrics.main(["record", str(self.one)])
            run_metrics.main(["render"])
        self.assertEqual((self.one / "session.txt").read_text(encoding="utf-8"), "s6\ns1\n")
        self.assertEqual(out.getvalue(), "the list\n" * 3)
        (self.four / "session.txt").mkdir()  # session.txt is a folder: the row shows the missing data, record stops
        self.assertEqual(self.row(self.four)[8:12], ["-"] * 4)
        with self.assertRaises(SystemExit) as stop:
            run_metrics.record(self.four, "s9")
        self.assertNotIn(str(self.runs), str(stop.exception.code))
        for args in ([], ["record"], ["record", str(self.runs / "none")]):
            with self.assertRaises(SystemExit):
                run_metrics.main(args)


if __name__ == "__main__":
    unittest.main()
