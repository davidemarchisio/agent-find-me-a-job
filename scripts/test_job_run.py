#!/usr/bin/env python3
"""Tests of the daily and the weekly search (scripts/job_run.py).

Most tests run one search on stand-ins: the sources, the scorer and the board. The last class runs
the command on a copy of the example person, with the sources of its pack replaced by invented
ones, a table in place of the network, a stand-in of the scorer, and the real tracker and board.
No test opens an address and no test calls a model. Each employer, title and address is invented.

Run: python3 scripts/test_job_run.py
"""
import datetime as dt
import errno
import fcntl
import json
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import types
import unittest
from functools import partial
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import fetch_ats  # noqa: E402
import job_fetch  # noqa: E402
import job_pass  # noqa: E402
import job_run  # noqa: E402
import job_sources  # noqa: E402
import job_state  # noqa: E402
import robots  # noqa: E402
import settings  # noqa: E402
from test_job_flags import PERSON, ExamplePerson, make_person  # noqa: E402
from test_job_pass import FakeBoard, FakeScorer, answer, failing, lead, src  # noqa: E402

NOW = dt.datetime(2026, 11, 9, 7, 0, 0)
USAGE = {"input_tokens": 100, "output_tokens": 20, "cache_creation_input_tokens": 5, "cache_read_input_tokens": 1000}


def make_scorer(log, fail=False):
    """A stand-in of the scorer of the scoring stage: one line in the token log for each call, with the
    error of a failed call."""
    def scorer(jds):
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({**USAGE, **({"error": "the model call failed: quota"} if fail else {})}) + "\n")
        if fail:
            raise RuntimeError("quota")
        return [answer() for _ in jds]
    return scorer


class ListBoard(FakeBoard):
    """A board whose list gives its cards with a history; note adds to the history."""

    def __call__(self, *args):
        if args[0] == "list" and isinstance(self.tasks, Exception):
            raise self.tasks
        if args[0] == "note":
            for task in self.tasks:
                if str(task["id"]) == str(args[1]):
                    task.setdefault("history", []).append({"type": "note", "text": args[2]})
        return super().__call__(*args)


class Case(ExamplePerson):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        gap = mock.patch.object(job_pass, "RECHECK_GAP", 0)
        gap.start()
        self.addCleanup(gap.stop)

    def search(self, label="daily", sources=None, board=None, fail=False, scorer=None, **opts):
        folder = job_run.run_folder(self.tmp / "runs", NOW.date(), label)
        if sources is None:
            sources = [src("feed:a", [lead(), lead(company="Kranwerk", title="Teamleiter Lager")]), failing("feed:b")]
        board = board or FakeBoard()
        summary = job_run.run(label, NOW, folder, self.tmp / "jobs.db", sources, scorer or make_scorer(folder / "tokens.jsonl", fail),
                              {}, board, fetch=lambda url: (404, ""), limits={}, aliases={}, **opts)
        return folder, summary, board

    def status(self):
        con = sqlite3.connect(self.tmp / "jobs.db")
        found = dict(con.execute("select title, status from jobs"))
        con.close()
        return found


class Run(Case):
    def test_a_daily_search_writes_its_name_its_tokens_and_a_failed_source(self):
        folder, summary, board = self.search()
        self.assertEqual((folder.name, (folder / "mode.txt").read_text()), ("2026-11-09-daily", "daily\n"))
        self.assertEqual(json.loads((folder / "pass.json").read_text()), summary)
        self.assertEqual((summary["pass"], summary["tokens"]), ("daily", sum(USAGE.values())))  # one call for both roles
        self.assertEqual(summary["failed"], ["feed:b"])
        self.assertEqual({s["source"]: (s["ok"], s["cards"]) for s in summary["sources"]}, {"feed:a": (1, 2), "feed:b": (0, 0)})
        self.assertEqual((summary["open_roles"], summary["new_cards"], summary["card_ids"]), (2, 2, ["101", "102"]))
        self.assertEqual([call[3] for call in board.calls if call[0] == "add"], ["application"] * 2)
        self.assertEqual((summary["off"], summary["test_again"], summary["score_errors"]), ([], [], []))
        again = self.search()[1]  # the same day: a second folder, and no role is scored two times
        self.assertEqual((again["tokens"], again["new_cards"]), (0, 0))
        self.assertTrue((self.tmp / "runs" / "2026-11-09-daily-2" / "pass.json").exists())

    def test_an_ad_that_the_search_dropped_does_not_count_for_its_source_and_the_report_names_the_site_of_each_card(self):
        drop = {"hard_requirement": {"quote": "Sie fahren einen Kran.", "why": "no licence for a crane"}}
        summary = self.search(sources=[src("feed:a", [lead(), lead(title="Kranfahrer", jd="Kranfahrer. Sie fahren einen Kran.")]),
                                       src("site:b", [lead(title="Kranführer", jd="Kranführer. Sie fahren einen Kran.")])],
                              scorer=lambda jds: [drop if "Kran" in jd else answer() for jd in jds])[1]
        self.assertEqual({s["source"]: (s["leads"], s["fit"], s["card_ids"]) for s in summary["sources"]},
                         {"feed:a": (2, 1, ["101"]), "site:b": (1, 0, [])})
        lines = job_run.report(summary)
        self.assertIn("  feed:a: 2 ads, 1 for your titles and places, job cards 101", lines)
        self.assertIn("  site:b: 1 ad, 0 for your titles and places", lines)

    def test_the_report_says_which_site_gave_no_ad_that_reached_the_limit_of_a_job_card(self):
        srcs = [src("feed:a", [lead()]), src("site:b", [lead(title="Kranfahrer", jd="Kranfahrer. Sie fahren einen Kran.")])]
        summary = self.search(sources=srcs, scorer=lambda jds: [answer(20 if "Kran" in jd else 80) for jd in jds])[1]
        self.assertEqual({s["source"]: (s["fit"], s["reached"]) for s in summary["sources"]}, {"feed:a": (1, True), "site:b": (1, False)})
        self.assertIn("  site:b: 1 ad, 1 for your titles and places, none reached the limit of a job card", job_run.report(summary))
        again = self.search(sources=[src("feed:a", [lead(title="Kranfahrer", jd="Kranfahrer. Sie fahren einen Kran.")])])[1]
        self.assertTrue(again["sources"][0]["reached"])  # an ad of an earlier search counts for its site

    def test_an_ad_that_ended_or_got_an_application_still_counts_for_its_site_when_it_reached_the_limit(self):
        crane = {"title": "Kranfahrer", "jd": "Kranfahrer. Sie fahren einen Kran."}
        srcs = [src("feed:a", [lead()]), src("site:b", [lead(**crane)])]
        self.search(sources=srcs, scorer=lambda jds: [answer(20 if "Kran" in jd else 80) for jd in jds])
        for status in ("expired", "applied"):
            con = job_state.connect(self.tmp / "jobs.db")
            with con:
                con.execute("update jobs set status=?", (status,))
            con.close()
            found = {s["source"]: s["reached"] for s in self.search(sources=[src("feed:a", []), src("site:b", [])])[1]["sources"]}
            self.assertEqual(found, {"feed:a": True, "site:b": status == "applied"}, status)  # an ended ad counts with its score only

    def test_the_state_of_a_pack_follows_the_sources_that_the_search_read_ads_from(self):
        srcs = [{"name": "feed:a", "pack": "de", "addresses": ["http://a/feed"]}, {"name": "feed:b", "pack": "de", "addresses": ["http://b/feed"]},
                {"name": "ats:c", "pack": "it", "addresses": ["http://c/one", "http://c/two"]}, {"name": job_pass.HAND},
                {"name": "part:d", "pack": "it", "addresses": ["http://d/api"]}, {"name": "site:e", "pack": "it", "addresses": ["http://e/"]}]
        runs = [{"source": "feed:a", "ok": 1, "leads": 30, "fit": 12, "reached": True}, {"source": "feed:b", "ok": 0, "leads": 0, "fit": 0},
                {"source": "ats:c", "ok": 1, "leads": 3, "fit": 3}, {"source": job_pass.HAND, "ok": 1, "leads": 2, "fit": 2},
                {"source": "part:d", "ok": 1, "leads": 1, "fit": 1, "reached": False}, {"source": "site:e", "ok": 1, "leads": 15, "fit": 0}]
        with mock.patch.object(job_run.source_works, "follow_search", return_value=(["a"], ["d"])) as follow:
            self.assertEqual(job_run.follow_sources(srcs, runs, NOW.date()), (["a"], ["d"]))
        # a failed source, a source whose ads were all dropped, the jobs by hand and a line of two sources name no source that works
        follow.assert_called_once_with({"de": {"http://a/feed": (12, True)}, "it": {"http://d/api": (1, False)}}, NOW.date())

    def test_the_daily_value_of_the_tokens_warns_and_stops_no_search(self):
        make_person(self, profile={"limits.daily_search_tokens": sum(USAGE.values()) - 1})
        with mock.patch("builtins.print") as printed:
            folder, summary, _ = self.search()
        self.assertIn("This value only warns: the search was not stopped", summary["limit_warning"])
        self.assertEqual((summary["new_cards"], json.loads((folder / "pass.json").read_text())), (2, summary))  # the search came to its end
        self.assertEqual(printed.call_args.args[0], summary["limit_warning"])

    def test_the_first_search_of_a_new_user_is_not_held_to_the_daily_value(self):
        make_person(self, profile={"limits.daily_search_tokens": 1})
        runs = self.tmp / "runs"
        own = job_run.run_folder(runs, NOW.date(), "daily")
        (runs / "runs.md").write_text("a file, no folder")
        self.assertTrue(job_run.first_search(runs, own))
        job_run.write_log(job_run.run_folder(runs, NOW.date(), "weekly"), {"started": "x"})  # a search that was stopped
        self.assertTrue(job_run.first_search(runs, own))
        self.assertNotIn("limit_warning", self.search(first=True)[1])
        self.assertFalse(job_run.first_search(runs, own))  # one search came to its end

    def test_only_the_first_search_of_a_user_looks_back_over_the_days_of_the_profile(self):
        make_person(self)  # a copy: this test writes a setting
        runs, days = self.tmp / "runs", settings.DEFAULTS["profile.search.first_days"]
        self.assertEqual(days, 30)
        for label, usual in (("daily", job_run.DAILY_DAYS), ("weekly", job_run.WEEKLY_DAYS)):
            self.assertEqual(job_run.search_days(label), usual)
            own = job_run.run_folder(runs, NOW.date(), label)
            with mock.patch.object(job_run.job_sources, "search_sources", return_value=[]) as asked:
                job_run.pass_sources(label, NOW.date(), own)
            asked.assert_called_once_with(NOW.date(), days, True)
            settings.set("profile.search.first_days", "60")
            self.assertEqual(job_run.search_days(label, own), 60)
            settings.set("profile.search.first_days", "0")  # never fewer days than the search has by itself
            self.assertEqual(job_run.search_days(label, own), usual)
            settings.clear("profile.search.first_days")
        self.search()  # one search came to its end
        for label, usual in (("daily", job_run.DAILY_DAYS), ("weekly", job_run.WEEKLY_DAYS)):
            later = job_run.run_folder(runs, NOW.date(), label)
            self.assertEqual(job_run.search_days(label, later), usual)
            with mock.patch.object(job_run.job_sources, "search_sources", return_value=[]) as asked:
                job_run.pass_sources(label, NOW.date(), later)
            asked.assert_called_once_with(NOW.date(), usual, False)

    def test_the_report_names_the_command_for_more_ads_below_a_site_that_was_read_up_to_a_limit(self):
        more = {"address": "http://a/", "text": "to read more ads: the command"}
        srcs = [{**src("site:a", [lead()]), "more": lambda: more}, {**src("site:b", []), "more": lambda: None}]
        summary = self.search(sources=srcs)[1]
        self.assertEqual([r.get("more") for r in summary["sources"]], [more, None])
        lines = job_run.report(summary)
        self.assertEqual([line for line in lines if "read up to a limit" in line], ["    it was read up to a limit; to read more ads: the command"])

    def test_the_report_counts_the_ads_that_are_too_old_and_never_says_that_their_site_gave_no_ad(self):
        old = lambda name, n, *leads: {**src(name, list(leads)), "old": lambda: n}  # noqa: E731
        srcs = [old("site:a", 9, lead()), old("site:b", 1), old("site:c", 0)]
        summary = self.search(sources=srcs)[1]
        self.assertEqual((summary["days"], [r["old"] for r in summary["sources"]]), (30, [9, 1, 0]))  # the first search
        lines = job_run.report(summary)
        self.assertIn("Ads left out because they are older than 30 days: 10", lines)
        self.assertIn("  site:a: 1 ad, 1 for your titles and places, job cards 101. 9 ads are older than 30 days", lines)
        self.assertIn("  site:b: no newer ad. 1 ad is older than 30 days", lines)
        self.assertIn("Sources that gave no ad: site:c", lines)
        for _ in range(job_run.QUIET):
            summary = self.search(sources=srcs)[1]
        self.assertEqual((summary["days"], summary["test_again"]), (job_run.DAILY_DAYS, ["site:c"]))  # a site with older ads works

    def test_a_card_counts_for_each_source_that_found_its_role_in_the_pass(self):
        summary = self.search(sources=[src("feed:a", [lead()]), src("site:b", [lead()]), src("ats:c", [])])[1]
        self.assertEqual({s["source"]: s["cards"] for s in summary["sources"]}, {"feed:a": 1, "site:b": 1, "ats:c": 0})
        again = self.search(sources=[src("site:b", [lead()])])[1]  # found again, but its card is not of this pass
        self.assertEqual(again["sources"][0]["cards"], 0)

    def test_a_source_that_is_off_is_listed(self):
        summary = self.search(sources=[src("feed:a", [lead()]), src("feed:quiet", [lead()], enabled=False)])[1]
        self.assertEqual((summary["off"], [s["source"] for s in summary["sources"]]), (["feed:quiet"], ["feed:a"]))

    def test_the_warning_about_old_scoring_rules_is_in_the_log(self):
        folder = self.search(warning="The scoring rules are older than the CV")[0]
        self.assertEqual(json.loads((folder / "pass.json").read_text())["rubric_warning"], "The scoring rules are older than the CV")
        self.assertNotIn("rubric_warning", self.search()[1])

    def test_a_dead_model_stops_the_scoring_and_the_log_keeps_its_errors(self):
        folder, summary, _ = self.search(fail=True)
        saved = json.loads((folder / "pass.json").read_text())
        self.assertEqual((saved["pass"], saved["new_cards"]), ("daily", 0))
        self.assertNotIn("error", saved)
        self.assertTrue(saved["score_errors"])
        self.assertTrue(all("quota" in error for error in saved["score_errors"]))
        self.assertEqual(saved["tokens"], 2 * sum(USAGE.values()))  # a failed call used tokens too

    def test_an_error_of_the_run_is_in_the_log_with_the_tokens(self):
        with self.assertRaises(RuntimeError):
            self.search(board=ListBoard(RuntimeError("board down")))
        saved = json.loads((self.tmp / "runs" / "2026-11-09-daily" / "pass.json").read_text())
        self.assertIn("board down", saved["error"])
        self.assertEqual(saved["tokens"], sum(USAGE.values()))
        self.assertIn("finished", saved)

    def test_a_new_run_in_the_same_second_skips_no_source(self):
        self.search()
        self.assertEqual({s["source"] for s in self.search()[1]["sources"]}, {"feed:a", "feed:b"})

    def test_a_source_with_no_ad_in_three_searches_is_named_for_a_new_test(self):
        quiet = lambda: [src("feed:a", [lead()]), src("feed:quiet", []), failing("feed:b"),  # noqa: E731
                         src(job_pass.HAND, []), src("feed:off", [], enabled=False)]
        self.assertEqual([self.search(sources=quiet())[1]["test_again"] for _ in range(2)], [[], []])
        self.assertEqual(self.search(sources=quiet())[1]["test_again"], ["feed:quiet", "feed:b"])  # no lead by hand, no source that is off
        found = [src("feed:a", [lead()]), src("feed:quiet", [lead(title="Disponent")]), src("feed:b", [])]
        self.assertEqual(self.search(sources=found)[1]["test_again"], ["feed:b"])

    def test_the_tokens_of_a_folder_leave_out_a_cut_line(self):
        folder = self.tmp / "run"
        folder.mkdir()
        (folder / "tokens.jsonl").write_text(json.dumps(USAGE) + "\n" + '{"input_tok', encoding="utf-8")
        (folder / "other_tokens.jsonl").write_text(json.dumps({"input_tokens": 7, "output_tokens": "x"}) + "\n[1]\n", encoding="utf-8")
        self.assertEqual(job_run.tokens(folder), sum(USAGE.values()) + 7)


class Weekly(Case):
    def weekly(self, board, **opts):
        checked = []
        self.search("weekly", [src("feed:a", [])], board, sweep=lambda url: checked.append(url) or (404, ""), **opts)
        return checked

    def test_the_sweep_sets_gone_roles_to_expired_and_only_the_weekly_search_runs_it(self):
        self.search()  # the cards 101 and 102
        checked = self.weekly(ListBoard([{"id": 101, "status": "todo"}, {"id": 102, "status": "todo"}]))
        self.assertEqual(len(checked), 4)  # both open roles, both gone at both reads
        self.assertEqual(set(self.status().values()), {"expired"})
        logs = {f.name[11:]: json.loads((f / "pass.json").read_text()) for f in (self.tmp / "runs").iterdir()}
        self.assertEqual(logs["weekly"]["expired"], 2)
        self.assertNotIn("expired", logs["daily"])

    def test_the_sweep_skips_done_cards_and_runs_with_no_card_list(self):
        self.search()
        self.assertEqual(len(self.weekly(ListBoard([{"id": 101, "status": "done"}, {"id": 102, "status": "todo"}]))), 2)
        con = job_state.connect(self.tmp / "jobs.db")
        with con:
            con.execute("update jobs set status='open'")
        con.close()
        with self.assertRaises(OSError):  # the cards need the board too; the sweep ran before them
            self.weekly(ListBoard(OSError("board down")))
        self.assertEqual(set(self.status().values()), {"expired"})

    def test_a_role_whose_page_the_reader_refuses_stays_open_with_no_note_and_the_other_role_is_closed(self):
        self.search()
        board = ListBoard([{"id": 101, "status": "todo"}, {"id": 102, "status": "todo"}])
        asked = []

        def sweep(url):  # the page reader refuses the pages of one of the two roles
            asked.append(url)
            if "Kranwerk" in url:
                raise PermissionError("the host is on the list of hosts that are not read")
            return 404, ""

        self.search("weekly", [src("feed:a", [])], board, sweep=sweep)
        self.assertTrue([url for url in asked if "Kranwerk" in url])  # the sweep sends each address to the reader
        self.assertEqual(self.status(), {"Lagerleiter": "expired", "Teamleiter Lager": "open"})
        self.assertEqual([call for call in board.calls if call[0] == "note" and "not confirmed" in call[2]], [])
        log = json.loads((self.tmp / "runs" / "2026-11-09-weekly" / "pass.json").read_text())
        self.assertEqual((log["expired"], "not_confirmed" in log), (1, False))


class Log(Case):
    def test_the_log_is_replaced_whole(self):
        folder = self.search()[0]
        before = (folder / "pass.json").read_text()
        with mock.patch.object(job_run.os, "replace", side_effect=OSError("stopped")):  # it stops before the rename
            with self.assertRaises(OSError):
                job_run.write_log(folder, {"pass": "daily"})
        self.assertEqual((folder / "pass.json").read_text(), before)
        self.assertEqual(sorted(p.name for p in folder.iterdir() if "pass.json" in p.name), ["pass.json"])
        old = folder / ".pass.json.old"
        old.write_text("{")  # a stopped run left it
        job_run.write_log(folder, {"pass": "daily"})
        self.assertFalse(old.exists())
        self.assertEqual((folder / "pass.json").stat().st_mode & 0o777, 0o666 & ~job_run.UMASK)
        (folder / ".pass.json.dir").mkdir()  # a folder with such a name does not stop the run
        with self.assertRaises(TypeError):
            job_run.write_log(folder, {"bad": object()})  # it fails while it writes the temporary file
        self.assertEqual(json.loads((folder / "pass.json").read_text()), {"pass": "daily"})
        self.assertEqual(sorted(p.name for p in folder.iterdir() if "pass.json" in p.name), [".pass.json.dir", "pass.json"])

    def test_the_file_is_synced_before_the_rename_and_the_folder_after_it(self):
        order, real_sync, real_replace = [], os.fsync, os.replace

        def fsync(fd):
            order.append("folder" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file")
            real_sync(fd)

        def replace(a, b):
            order.append("rename")
            real_replace(a, b)
        with mock.patch.object(job_run.os, "fsync", fsync), mock.patch.object(job_run.os, "replace", replace):
            job_run.write_log(self.tmp, {"pass": "daily"})
        self.assertEqual(order, ["file", "rename", "folder"])

    def test_a_folder_that_cannot_be_synced_keeps_the_log(self):
        real = os.fsync

        def fsync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError(errno.EINVAL, "no sync of a folder here")
            real(fd)
        with mock.patch.object(job_run.os, "fsync", fsync):
            job_run.write_log(self.tmp, {"pass": "daily"})
        self.assertEqual(json.loads((self.tmp / "pass.json").read_text()), {"pass": "daily"})

    def test_the_log_is_never_written_through_a_planted_link(self):
        names, real_glob = iter(["planted", "fresh"]), Path.glob
        with mock.patch.object(job_run.tempfile, "_get_candidate_names", return_value=names), \
                mock.patch.object(Path, "glob", lambda self, pat: iter(()) if pat == ".pass.json.*" else real_glob(self, pat)):
            (self.tmp / ".pass.json.planted").symlink_to(self.tmp / "elsewhere")
            job_run.write_log(self.tmp, {"pass": "daily"})
        self.assertFalse((self.tmp / "elsewhere").exists())
        self.assertEqual(json.loads((self.tmp / "pass.json").read_text()), {"pass": "daily"})


class Folders(Case):
    def test_a_search_with_no_name_is_the_weekly_search_when_the_last_weekly_search_is_7_days_old_or_older(self):
        day = dt.date(2026, 11, 16)
        self.assertEqual(job_run.due(self.tmp, day), ("weekly", "weekly: no weekly search ran yet"))
        for name in ("2026-11-15-daily", "2026-11-01-agents", "notes-weekly", "2026-11-02-weekly"):
            (self.tmp / name).mkdir()
        self.assertEqual(job_run.last_weekly(self.tmp), dt.date(2026, 11, 2))
        self.assertEqual(job_run.due(self.tmp, day), ("weekly", "weekly: the last weekly search was on 2026-11-02 (14 days ago)"))
        (self.tmp / "2026-11-09-weekly-2").mkdir()  # the second weekly search of its day
        self.assertEqual(job_run.due(self.tmp, day), ("weekly", "weekly: the last weekly search was on 2026-11-09 (7 days ago)"))
        self.assertEqual(job_run.due(self.tmp, dt.date(2026, 11, 15)),
                         ("daily", "daily: the last weekly search was on 2026-11-09 (6 days ago)"))
        self.assertEqual(job_run.WEEKLY_EVERY, 7)

    def test_the_command_due_prints_the_one_line_and_starts_no_search(self):
        (self.tmp / "runs").mkdir()
        with mock.patch.object(job_run.settings, "path", lambda name, *more: str(self.tmp / "runs")), \
                mock.patch.object(job_run, "run", side_effect=AssertionError("a search started")), \
                mock.patch("builtins.print") as shown:
            job_run.main(["due"])
        shown.assert_called_once_with("weekly: no weekly search ran yet")
        self.assertEqual(list((self.tmp / "runs").iterdir()), [])

    def test_resumable_takes_the_newest_folder_only_when_its_run_stopped(self):
        def folder(name, log=None):
            (self.tmp / name).mkdir()
            if log is not None:
                (self.tmp / name / "pass.json").write_text(log if isinstance(log, str) else json.dumps(log))
            return self.tmp / name
        day = NOW.date()
        self.assertIsNone(job_run.resumable(self.tmp, day, "daily"))  # no folder today
        folder("2026-11-09-daily", {"started": "2026-11-09T06:00:00", "sources": []})
        self.assertIsNone(job_run.resumable(self.tmp, day, "daily"))  # finished
        stopped = folder("2026-11-09-daily-2", {"pass": "daily", "started": "2026-11-09T07:00:00"})
        self.assertEqual(job_run.resumable(self.tmp, day, "daily"), (stopped, "2026-11-09T07:00:00"))
        self.assertIsNone(job_run.resumable(self.tmp, day, "weekly"))  # another search
        folder("2026-11-09-daily-3")
        self.assertIsNone(job_run.resumable(self.tmp, day, "daily"))  # the newest has no log: an older stop stays closed
        folder("2026-11-09-daily-4", "{no json")
        self.assertIsNone(job_run.resumable(self.tmp, day, "daily"))

    def test_searches_take_turns_on_the_state_file(self):
        with job_run.pass_lock(self.tmp):
            with open(self.tmp / job_run.LOCK, "a") as other:
                with self.assertRaises(BlockingIOError):  # a second search waits while one writes
                    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with open(self.tmp / job_run.LOCK, "a") as other:
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)  # free after the search

    def test_the_senior_option_keeps_the_higher_levels_and_each_lead_by_hand(self):
        names = ["Lagerleiter", "Bereichsleiter Logistik", "Teamleiter Lager", "Mitarbeiter Lager"]
        leads = [lead(title=title) for title in names] + [None]
        with mock.patch.object(job_run.job_levels, "floor", lambda: 2):
            on = job_run.senior_only([src("feed:a", leads), src(job_pass.HAND, [lead(title="Mitarbeiter Lager")])])
        self.assertEqual([ln and ln["title"] for ln in on[0]["fetch"]()], names[:2] + [None])  # a bad lead is counted later
        self.assertEqual([ln["title"] for ln in on[1]["fetch"]()], ["Mitarbeiter Lager"])  # the user chose it
        self.assertTrue(job_run.parse(["weekly", "--senior"]).senior)
        self.assertFalse(job_run.parse(["daily"]).senior)

    def test_the_fetch_log_is_in_the_folder_of_the_run_when_no_other_file_is_named(self):
        with mock.patch.dict(os.environ):
            os.environ.pop(robots.LOG, None)
            with job_run.fetch_log(self.tmp):
                self.assertEqual(os.environ[robots.LOG], str(self.tmp / "fetch.jsonl"))
            self.assertNotIn(robots.LOG, os.environ)
            os.environ[robots.LOG] = "named"
            with job_run.fetch_log(self.tmp):
                self.assertEqual(os.environ[robots.LOG], "named")
            self.assertEqual(os.environ[robots.LOG], "named")


PUBLIC = lambda host, port=None, **more: [(0, 0, 0, "", ("93.184.216.34", 0))]  # noqa: E731 - a public address
BOARD = "https://boards.kranwerk.example/v1/boards/kranwerk/jobs"
FEED = "https://stellen.amt.example/feed.xml"
CLOSED = "https://stellen.gesperrt.example/feed.xml"  # the service refuses the request of the reader
UNCLEAR = "https://stellen.unklar.example/feed.xml"  # not switched on
AD = "<html><main><h1>%s</h1><p>" + "Wir suchen eine Leitung für unser Lager mit zwei Schichten. " * 12 + "</p></main></html>"


def entry(address, name, state="allowed", **more):
    status = {"state": state, "quote": "The deciding sentence.", "link": address, "read": "2026-11-01"}
    return {"reader": "api", "name": name, "address": address, "country": "DE", "status": {"api": status}, **more}


class Net:
    """The network as a table: address -> (status, body). Each asked address is recorded."""

    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def __call__(self, url, body=None):
        self.calls.append(url)
        return self.pages.get(url, (404, b""))


def invented_pack(my):
    """Put four invented sources in the place of the sources of the pack, in a copy of the example person.
    Returns the network of these sources as a table."""
    items = [entry(BOARD, "Kranwerk", ats="greenhouse"), entry(FEED, "Amt", feed={"kind": "rss", "company": r"Arbeitgeber: ([^.]*)\.", "text": True}),
             entry(CLOSED, "Gesperrt", feed={"kind": "rss"}), entry(UNCLEAR, "Unklar", "unclear", feed={"kind": "rss"})]
    (Path(my) / "region" / "de" / "sources.json").write_text(json.dumps({"format": 1, "sources": items}), encoding="utf-8")
    day = dt.date.today().isoformat()
    item = ("<item><title>%s</title><link>https://stellen.amt.example/stelle/%d</link>"
            "<pubDate>" + dt.datetime.now().strftime("%a, %d %b %Y 08:00:00 +0000") + "</pubDate><description>Arbeitgeber: Hafenamt Musterstadt. " + AD[AD.index("Wir"):AD.index("<", AD.index("Wir"))] + "</description></item>")
    jobs = [{"title": "Teamleiter Lager", "absolute_url": "https://www.kranwerk.example/jobs/1",
             "location": {"name": "Musterstadt"}, "first_published": day + "T08:00:00Z"}]
    return Net({
        BOARD: (200, json.dumps({"jobs": jobs}).encode()),
        "https://www.kranwerk.example/jobs/1": (200, (AD % "Teamleiter Lager").encode()),  # the own site of the employer
        FEED: (200, ("<rss><channel>%s</channel></rss>" % (item % ("Lagerleiter", 1))).encode()),
        "https://stellen.gesperrt.example/robots.txt": (200, b"User-agent: *\nDisallow: /"),  # for pages: a feed reader does not ask it
        CLOSED: (403, b""),
    })


def no_page(url):
    raise OSError("a test opens no page")


def offline(table):
    """The patches that put the table in the place of the network: no reader opens an address. A reader of the
    optional part and the page readers are programs of their own, which no patch reaches: none is started. A reader of
    the optional part gives no job."""
    quiet = lambda seconds: None  # noqa: E731
    no_part = lambda path, *args, **more: (0, '{"status": "ok", "error": ""}')  # noqa: E731
    return [mock.patch.object(fetch_ats, "run", partial(fetch_ats.run, get=table, sleep=quiet)),
            mock.patch.object(job_sources, "run", partial(job_sources.run, get=table, sleep=quiet)),
            mock.patch.object(job_sources, "_part", no_part),
            mock.patch.object(job_fetch, "make_check", partial(job_fetch.make_check, get=table, resolve=PUBLIC,
                                                               readers=dict.fromkeys(job_fetch.READERS, no_page))),
            mock.patch.object(job_pass, "RECHECK_GAP", 0)]


class Offline(unittest.TestCase):
    def test_no_reader_of_a_job_site_starts_as_a_program_of_its_own(self):
        with tempfile.TemporaryDirectory() as folder:
            reader, mark = Path(folder) / "reader.py", Path(folder) / "started"
            reader.write_text(f"open({str(mark)!r}, 'w').close()\n", encoding="utf-8")
            patches = offline({})
            for patch in patches:
                patch.start()
                self.addCleanup(patch.stop)
            self.assertEqual(job_sources.part_search(str(reader), "de", 3), [])
            with mock.patch.object(job_sources, "part_reader", lambda items, url: str(reader)), self.assertRaises(OSError):
                job_sources.page_check([])("https://www.beispiel-logistik.example/stellen/1")
            self.assertFalse(mark.exists())
        readers = job_fetch.make_check.keywords.get("readers", {})
        self.assertEqual(sorted(readers), sorted(job_fetch.READERS))
        for reader in readers.values():
            self.assertRaises(OSError, reader, "https://www.beispiel-logistik.example/stellen/1")


class Command(unittest.TestCase):
    """The command on a copy of the example person."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.my = Path(folder.name) / "my"
        shutil.copytree(PERSON, self.my)
        self.table = invented_pack(self.my)
        scorer = types.SimpleNamespace(make_scorer=make_scorer, make_same_role=lambda log: None, rubric_warning=lambda: None,
                                       rules=lambda: "the rules")
        titles = types.SimpleNamespace(age_warning=lambda now: None)
        self.recorded = []  # (the name of the run folder, the session) of each call of run_metrics.record
        metrics = types.SimpleNamespace(render=lambda runs: "the run list",
                                        record=lambda folder, sid: self.recorded.append((folder.name, sid)))
        patches = [mock.patch.dict(os.environ, {settings.VARIABLE: str(self.my)}),
                   mock.patch.dict(sys.modules, {"job_scorer": scorer, "job_aliases": titles, "run_metrics": metrics}),
                   mock.patch.object(job_run.update, "look", lambda: "a new version"),  # no request to the remote of this clone
                   *offline(self.table)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop(robots.LOG, None)
        os.environ.pop(job_run.SESSION, None)  # a test that runs inside a session of the agent program records none
        robots.SEEN.clear()
        self.addCleanup(robots.SEEN.clear)

    def search(self, label):
        with mock.patch.object(job_run, "pass_sources", lambda label, today, folder=None: [src("feed:a", [lead()])]), \
                mock.patch.object(job_run.job_cards, "board_cli", FakeBoard()), \
                mock.patch.object(job_run.job_applied, "fetch", lambda: {}), mock.patch("builtins.print"):
            job_run.main([label])

    def test_a_search_adds_its_session_to_the_run_by_itself(self):
        self.table.pages[lead()["url"]] = (200, b"Apply now")
        self.search("daily")  # a plain shell: no session, and nothing is recorded
        self.assertEqual(self.recorded, [])
        os.environ[job_run.SESSION] = "session-one"
        self.search("daily")
        self.search("weekly")
        day = f"{dt.date.today():%Y-%m-%d}"
        self.assertEqual(self.recorded, [(f"{day}-daily-2", "session-one"), (f"{day}-weekly", "session-one")])

    def test_the_search_of_setup_makes_no_card_before_the_command_for_the_cards(self):
        self.table.pages[lead()["url"]] = (200, b"Apply now")
        board = FakeBoard()
        adds = lambda: [call for call in board.calls if call[0] == "add"]  # noqa: E731
        with mock.patch.object(job_run, "pass_sources", lambda label, today, folder=None: [src("feed:a", [lead()])]), \
                mock.patch.object(job_run.job_cards, "board_cli", board), \
                mock.patch.object(job_run.job_applied, "fetch", lambda: {}), mock.patch("builtins.print") as out:
            job_run.main(["cards"])  # before the first search: no state file, no card
            self.assertFalse(Path(settings.path("database")).exists())
            job_run.main(["daily", "--no-cards"])
            self.assertEqual(adds(), [])
            with mock.patch.object(job_run, "pass_sources", side_effect=AssertionError("a source was read")):
                job_run.main(["cards"])
                self.assertEqual(len(adds()), 1)
                job_run.main(["cards"])  # the card is there: no second one
        self.assertEqual(len(adds()), 1)
        self.assertEqual([call.args[0] for call in out.call_args_list if str(call.args[0]).startswith("new job cards")],
                         ["new job cards: 0", "new job cards: 1", "new job cards: 0"])

    def test_the_command_for_the_cards_names_the_jobs_to_judge_with_words_that_the_user_can_type(self):
        Path(settings.path("database")).parent.mkdir(parents=True, exist_ok=True)
        job_state.connect(settings.path("database")).close()
        for roles, more in (([], []), ([{}, {}], ['Jobs that you must judge: 2. Type "show the jobs to judge" to see them.'])):
            with mock.patch.object(job_run, "new_cards", lambda now: 4), \
                    mock.patch.object(job_run.job_cards, "needs_check", lambda db: roles), mock.patch("builtins.print") as out:
                job_run.main(["cards"])
            self.assertEqual([call.args[0] for call in out.call_args_list], ["new job cards: 4", *more])

    def test_the_command_for_the_cards_changes_no_role_that_waits_for_its_score(self):
        self.table.pages[lead()["url"]] = (200, b"Apply now")
        self.search("daily")  # one role with a score
        con = sqlite3.connect(settings.path("database"))
        self.addCleanup(con.close)
        ad = con.execute("select jd_path from jobs").fetchone()[0]
        with con:  # what a stopped search leaves, more than DEAD_AFTER batches of it, and one role whose ad is gone
            con.executemany("insert into jobs(key, company, title, first_seen, status, jd_path) values(?,?,?,?,'new',?)",
                            [(f"kranwerk|disponent {i}|", "Kranwerk", f"Disponent {i}", "2026-11-09T07:00:00", ad if i else ad + ".gone")
                             for i in range(job_pass.BATCH * job_pass.DEAD_AFTER + 1)])
        waiting = lambda: con.execute("select * from jobs where company='Kranwerk' order by key").fetchall()  # noqa: E731
        before = waiting()
        with mock.patch.object(job_run.job_cards, "board_cli", FakeBoard()), \
                mock.patch.object(job_run.job_applied, "fetch", lambda: {}), mock.patch("builtins.print"):
            job_run.main(["cards"])
        self.assertEqual(waiting(), before)

    def test_the_agents_search_records_no_session_and_a_failed_record_stops_no_search(self):
        os.environ[job_run.SESSION] = "session-one"
        job_run.record_session(Path("a-folder"), "agents")  # the weekly search started it: its session would count two times
        self.assertEqual(self.recorded, [])
        sys.modules["run_metrics"].record = mock.Mock(side_effect=SystemExit("session.txt of the run is not a file"))
        with mock.patch("builtins.print") as printed:
            job_run.record_session(Path("a-folder"), "daily")
        self.assertIn("the session was not added to the run: SystemExit", printed.call_args.args[0])

    def test_the_record_writes_the_session_file_of_the_run_folder(self):
        with mock.patch.dict(sys.modules):
            del sys.modules["run_metrics"]  # the stand-in: the function then loads the file of the run list
            folder = self.my / "search" / "runs" / "2026-11-09-daily"
            folder.mkdir(parents=True)
            os.environ[job_run.SESSION] = "session-one"
            job_run.record_session(folder, "daily")
            job_run.record_session(folder, "daily")  # a search that continues adds no second line
            self.assertEqual((folder / "session.txt").read_text(encoding="utf-8"), "session-one\n")

    def test_a_daily_and_a_weekly_search_make_one_backup_a_day_and_a_failure_stops_nothing(self):
        self.table.pages[lead()["url"]] = (200, b"Apply now")
        copies = tempfile.TemporaryDirectory()
        self.addCleanup(copies.cleanup)
        said = lambda out: [str(call.args[0]) for call in out.call_args_list if str(call.args[0]).startswith("Backup")]  # noqa: E731
        with mock.patch.object(job_run, "pass_sources", lambda label, today, folder=None: [src("feed:a", [lead()])]), \
                mock.patch.object(job_run.job_cards, "board_cli", FakeBoard()), \
                mock.patch.object(job_run.job_applied, "fetch", lambda: {}):
            for value, label, lines, files in (("none", "daily", 0, 0), (copies.name, "weekly", 1, 1), (copies.name, "daily", 0, 1)):
                settings.set("computer.backup_folder", value)
                with mock.patch("builtins.print") as out:
                    job_run.main([label])
                self.assertEqual((len(said(out)), len(os.listdir(copies.name))), (lines, files), (value, label))
            settings.set("computer.backup_folder", os.path.join(copies.name, "gone"))
            with mock.patch("builtins.print") as out:
                job_run.main(["daily"])
        self.assertTrue(said(out)[0].startswith("Backup failed: the backup folder is not there"), said(out))
        self.assertEqual(out.call_args.args[0], "a new version")  # the search came to its end
        self.assertIn("sources", self.log("daily", "-3"))

    def log(self, label="daily", n=""):
        return json.loads((self.my / "search" / "runs" / f"{dt.date.today():%Y-%m-%d}-{label}{n}" / "pass.json").read_text())

    def rows(self):
        con = sqlite3.connect(self.my / "search" / "job-search.db")
        con.row_factory = sqlite3.Row
        found = [dict(r) for r in con.execute("select * from jobs order by title")]
        con.close()
        return found

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_one_daily_search_of_the_example_person_ends_with_scored_candidates(self):
        settings.set("computer.tools.node", shutil.which("node"))
        with mock.patch("builtins.print"):
            job_run.main(["daily"])
        log = self.log()
        self.assertEqual({s["source"]: (s["ok"], s["leads"], s["cards"]) for s in log["sources"]},
                         {job_pass.HAND: (1, 0, 0), "ats:Kranwerk": (1, 1, 1), "feed:Amt": (1, 1, 1), "feed:Gesperrt": (0, 0, 0)})
        self.assertEqual((log["off"], log["failed"]), (["feed:Unklar"], ["feed:Gesperrt"]))
        self.assertEqual((log["open_roles"], log["new_cards"]), (2, 2))
        self.assertEqual([(r["title"], r["status"], r["fit"], r["language"]) for r in self.rows()],
                         [("Lagerleiter", "open", 80, "German"), ("Teamleiter Lager", "open", 80, "German")])
        cards = json.loads((self.my / "board.json").read_text())["tasks"]
        self.assertEqual(sorted(card["title"] for card in cards), ["Hafenamt Musterstadt application: Lagerleiter (German) 80%",
                                                                   "Kranwerk application: Teamleiter Lager (German) 80%"])
        # The log of the addresses holds each address that a reader asked for. robots.txt is asked for the ad page
        # of a lead, and not for a feed or a board: the feed of a host whose robots.txt forbids each page is asked.
        folder = self.my / "search" / "runs" / f"{dt.date.today():%Y-%m-%d}-daily"
        lines = [json.loads(line) for line in (folder / "fetch.jsonl").read_text().splitlines()]
        result = {line["address"]: line["robots"] for line in lines}
        self.assertEqual((result[BOARD], result[FEED], result[CLOSED]), (robots.INTERFACE,) * 3)
        self.assertEqual(result["https://www.kranwerk.example/jobs/1"], "permitted")  # the page reader asked the robots.txt
        self.assertIn("https://www.kranwerk.example/robots.txt", self.table.calls)
        self.assertIn(CLOSED, self.table.calls)
        self.assertNotIn("https://stellen.gesperrt.example/robots.txt", self.table.calls)
        self.assertFalse([url for url in self.table.calls if "unklar" in url])  # no request to a source that is off
        self.assertLessEqual({url for url in self.table.calls if not url.endswith("/robots.txt")},
                             {line["address"] for line in lines if line["robots"] in ("permitted", robots.INTERFACE)})

    def test_a_stopped_search_continues_in_its_folder_and_reads_only_the_sources_that_are_left(self):
        fetched, stop = [], ["s3"]

        def source(name):
            def fetch():
                fetched.append(name)
                if name in stop:
                    stop.remove(name)
                    raise KeyboardInterrupt
                return [lead(company=f"Kranwerk {name}")]
            return {"name": name, "enabled": True, "fetch": fetch}
        held = []

        def resumable(runs, today, label):  # the choice is made under the lock
            with open(runs / job_run.LOCK, "a") as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    held.append(False)
                except BlockingIOError:
                    held.append(True)
            return real(runs, today, label)
        real = job_run.resumable
        with mock.patch.object(job_run, "pass_sources", lambda label, today, folder=None: [source(n) for n in ("s1", "s2", "s3")]), \
                mock.patch.object(job_run.job_cards, "board_cli", FakeBoard()), \
                mock.patch.object(job_run.job_applied, "fetch", lambda: {}), \
                mock.patch.object(job_run, "resumable", resumable), mock.patch("builtins.print"):
            with self.assertRaises(KeyboardInterrupt):
                job_run.main(["daily"])
            fetched.clear()
            job_run.main(["daily"])
            self.assertEqual((fetched, held), (["s3"], [True, True]))
            runs = self.my / "search" / "runs"
            self.assertEqual([p.name for p in runs.iterdir() if p.is_dir()], [f"{dt.date.today():%Y-%m-%d}-daily"])  # no second folder
            log = self.log()
            self.assertEqual(([s["source"] for s in log["sources"]], log["open_roles"]), (["s1", "s2", "s3"], 3))
            self.assertIsNone(real(runs, dt.date.today(), "daily"))  # finished: the next run is a new one

    def test_the_weekly_search_runs_the_sweep_and_the_run_list_is_rebuilt(self):
        printed = []
        self.table.pages[lead()["url"]] = (200, b"Apply now")
        with mock.patch.object(job_run, "pass_sources", lambda label, today, folder=None: [src("feed:a", [lead()])]), \
                mock.patch.object(job_run.job_cards, "board_cli", FakeBoard()), \
                mock.patch.object(job_run.job_applied, "fetch", lambda: {}), \
                mock.patch("builtins.print", lambda *args, **more: printed.append(args[0])):
            job_run.main(["weekly"])
        log = self.log("weekly")
        self.assertEqual((log["pass"], log["expired"]), ("weekly", 0))  # its page is live
        self.assertEqual(printed[-2:], ["the run list", "a new version"])  # the last line of a daily and of a weekly search
        # the search prints a report for a person, and no JSON text
        shown = "\n".join(str(line) for line in printed)
        self.assertNotIn("{", shown)
        self.assertIn("Search: weekly, started ", shown)
        self.assertIn("  feed:a: 1 ad, 1 for your titles and places, job cards 101\n", shown)
        self.assertIn("Jobs that were closed as expired: 0", shown)
        self.assertRegex(shown, r"The whole log of this search: search.runs.[\w-]+.pass\.json")

    def test_the_report_names_the_jobs_by_hand_as_what_they_are_and_leaves_them_out_when_there_are_none(self):
        source = lambda name, ok, leads, error=None: {"source": name, "ok": ok, "leads": leads, "error": error, "cards": 0}  # noqa: E731
        summary = {"pass": "daily", "started": "2030-06-30T08:00:00", "off": ["feed:off"], "open_roles": 2, "new_cards": 2,
                   "card_ids": [11, 12], "needs_check": 1, "tokens": 3260, "score_errors": ["x"], "test_again": [],
                   "sources": [source(job_pass.HAND, 1, 0), source("feed:a", 1, 3), source("feed:quiet", 1, 0),
                               source("ats:Down", 0, 0, "the site gave no answer")]}
        lines = job_run.report(summary)
        self.assertEqual(lines, [
            "Search: daily, started 2030-06-30T08:00:00", "Sources read: 2 of 3. Ads taken in: 3.", "  feed:a: 3 ads",
            "  not read: ats:Down: the site gave no answer", "Sources that gave no ad: feed:quiet", "Sources that are off: feed:off",
            "Open jobs: 2. New job cards: 2 (card numbers: 11, 12). Jobs that you must judge: 1. "
            'Type "show the jobs to judge" to see them.',
            "Calls of the scorer that failed: 1", "Tokens of this search: 3,260 (its own model calls only, such as the scores)"])
        self.assertNotIn(job_pass.HAND, "\n".join(lines))  # the internal name of the source is on no line
        summary["sources"][0] = source(job_pass.HAND, 1, 1)
        self.assertIn("  jobs that you added by hand: 1 ad", job_run.report(summary))

    def test_no_search_starts_without_the_scorer_and_without_the_applied_roles(self):
        with mock.patch.dict(sys.modules, {"job_scorer": None}):
            with self.assertRaises(ImportError):
                job_run.main(["daily"])
        with mock.patch.object(job_run.job_applied, "fetch", side_effect=RuntimeError("the tracker or the board gave no list")):
            with self.assertRaises(RuntimeError):
                job_run.main(["daily"])
        self.assertFalse((self.my / "search" / "runs").exists())  # a search that cannot start leaves nothing

    def test_no_search_starts_without_scoring_rules_and_an_old_title_list_gives_a_warning(self):
        real = {name: sys.modules.pop(name, None) for name in ("job_scorer", "job_aliases")}  # the real scripts, not the stand-ins
        import job_aliases
        import job_scorer
        printed = []
        try:
            with mock.patch.object(job_run.job_applied, "fetch", side_effect=RuntimeError("stop here")), \
                    mock.patch("builtins.print", lambda *args, **more: printed.append(args[0])):
                with self.assertRaises(RuntimeError):
                    job_run.main(["daily"])
                self.assertEqual(printed, [job_aliases.age_warning(dt.datetime.now())])  # the example list has no date
                os.remove(self.my / "search" / "scoring-rules.md")
                with self.assertRaises(job_scorer.ScoringRulesError):
                    job_run.main(["daily"])
        finally:
            sys.modules.update({name: module for name, module in real.items() if module})
        self.assertIn("never built or reviewed", printed[0])
        self.assertFalse((self.my / "search" / "runs").exists())

    def test_the_sources_of_a_search_are_the_leads_by_hand_and_the_sources_of_the_pack(self):
        (self.my / "search" / "inbox.jsonl").write_text(json.dumps(
            {"company": "Nordhafen Umschlag Betrieb", "title": "Buchhalter", "url": "https://stellen.unklar.example/stelle/9"}) + "\n")
        found = job_run.pass_sources("daily", dt.date.today())
        self.assertEqual([(s["name"], s["enabled"]) for s in found],
                         [(job_pass.HAND, True), ("ats:Kranwerk", True), ("feed:Amt", True), ("feed:Gesperrt", True), ("feed:Unklar", False)])
        leads = found[0]["fetch"]()  # a lead by hand with a link to a source that is off is kept
        self.assertEqual([(ln["title"], "refused" in ln) for ln in leads], [("Buchhalter", False)])


if __name__ == "__main__":
    unittest.main()
