#!/usr/bin/env python3
"""Tests of the check of setup (scripts/setup_check.py).

Each test works in a copy of the example person. The write test runs the command under an empty
home folder (scripts/writes.py).

Run: python3 scripts/test_setup_check.py
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_check  # noqa: E402
import writes  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "person-de")
PACK = "de"  # the pack of the example person
COMMAND_FILE = os.path.join(ROOT, ".claude", "setup-text.md")


def leaves(data):
    """Each value of a JSON structure, as text."""
    if isinstance(data, (dict, list)):
        return [leaf for one in (data.values() if isinstance(data, dict) else data) for leaf in leaves(one)]
    return [str(data)]


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.my = os.path.join(self.top, "my")
        shutil.copytree(EXAMPLE, self.my)
        old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if old is None else os.environ.update({settings.VARIABLE: old}))

    def repo(self, identity=True):
        steps = [["init", "--quiet"]]
        if identity:
            steps += [["config", "user.name", "setup"], ["config", "user.email", "setup@localhost"]]
        for args in steps:
            subprocess.run(["git", "-C", self.my, *args], check=True, capture_output=True)

    def check(self, *args):
        """The exit code of the check. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = setup_check.main(list(args))
        self.out = out.getvalue()
        return code

    def needs_a_reader(self):
        """One source of the first pack gets the state "needs a reader": no shipped source has it for ever."""
        found = settings.get(f"sources.{PACK}.sources")
        found[0]["test"] = {"date": "2026-01-01", "state": "needs a reader"}
        settings.set(f"sources.{PACK}.sources", found)

    def passing(self):
        """The parts of the check that depend on this computer, each with a good answer."""
        for name, value in (("guard", lambda: []), ("not_covered", lambda: [])):
            patch = mock.patch.object(setup_check, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(setup_check.shutil, "which", lambda name: name)
        patch.start()
        self.addCleanup(patch.stop)


class Output(Case):
    def test_the_output_holds_no_value_of_the_example_profile(self):
        self.repo()
        self.check()
        with open(os.path.join(self.my, "profile.json"), encoding="utf-8") as f:
            profile = json.load(f)
        values = [value for value in leaves(profile) if len(value) > 3]  # a shorter one, like the pack name, is a part of a field name
        self.assertGreater(len(values), 10)
        for value in values:
            self.assertNotIn(value, self.out)

    def test_the_output_holds_no_value_of_the_computer_file_and_no_path(self):
        self.repo()
        self.check()
        with open(os.path.join(self.my, "computer.json"), encoding="utf-8") as f:
            computer = json.load(f)
        for value in (value for value in leaves(computer) if len(value) > 3):
            self.assertNotIn(value, self.out)
        self.assertNotIn(self.top, self.out)
        self.assertNotIn(ROOT, self.out)

    def test_the_output_has_the_version_the_steps_and_the_open_points(self):
        self.passing()
        self.check()
        lines = self.out.splitlines()
        self.assertTrue(lines[0].startswith("version: "))
        self.assertEqual(lines[1], "tests: all passed")
        for step in setup_check.setup_state.STEPS:
            self.assertRegex(self.out, rf"\n  {step}: [a-z ]+\n")
        self.assertRegex(self.out, r"\nopen points: \d+\n")

    def test_an_argument_is_refused(self):
        self.assertEqual(self.check("fix"), 2)


class Tests(Case):
    def test_the_check_fails_without_the_repo_of_the_personal_folder(self):
        with mock.patch.object(setup_check.shutil, "which", lambda name: name):
            self.assertEqual(self.check(), 1)
            self.assertIn("FAILED: the personal folder has no repo of its own", self.out)
            self.repo()
            self.check()
            self.assertNotIn("the personal folder has no repo", self.out)

    def test_a_repo_with_no_local_identity_fails(self):
        self.repo(identity=False)
        self.assertEqual(self.check(), 1)
        self.assertIn("has no local user.name", self.out)
        self.assertIn("has no local user.email", self.out)

    def test_hooks_that_are_off_fail(self):
        with mock.patch.object(setup_check, "_git", lambda folder, *args: None):
            self.assertIn("the hooks are off (core.hooksPath): run /setup computer", setup_check.guard())
        with mock.patch.object(setup_check.os, "access", lambda path, mode: False):
            self.assertIn("the hook pre-commit is missing or cannot run", setup_check.guard())

    def test_a_missing_tmux_fails(self):
        self.passing()
        self.assertEqual(self.check(), 0)
        with mock.patch.object(setup_check.shutil, "which", lambda name: None):
            self.assertEqual(self.check(), 1)
        self.assertIn("FAILED: tmux is not installed", self.out)

    def test_a_problem_of_the_settings_fails_with_the_name_of_the_field_only(self):
        self.passing()
        email = settings.get("profile.person.email")
        settings.clear("profile.person.email")
        self.assertEqual(self.check(), 1)
        self.assertIn("FAILED: settings: missing: profile.person.email", self.out)
        self.assertNotIn(email, self.out)


class Points(Case):
    def setUp(self):
        super().setUp()
        self.passing()

    def test_a_step_that_is_not_done_is_an_open_point_and_no_failure(self):
        settings.clear("profile.targets.titles")
        self.check()
        self.assertIn("  - the step targets is started: run /setup targets", self.out)
        self.assertNotIn("started, missing", self.out)  # a point names no part as a file saves it

    def test_the_open_browser_part_names_the_command_that_the_accounts_step_names(self):
        settings.set("profile.alerts.reader", "off")  # the mail question has its answer
        settings.clear("computer.forms")
        settings.set("setup-state.steps.accounts", "later")
        self.check()
        self.assertIn("  - the browser part of the accounts step is open: run /setup browser\n", self.out)
        self.assertNotIn("/setup accounts", self.out)
        self.assertNotIn("computer.forms", self.out)

    def test_the_count_of_the_job_sources_is_shown_against_three(self):
        self.assertEqual(self.check(), 0)
        self.assertIn("not enough job sources yet (0 of 3), pack de", self.out)
        with mock.patch.object(setup_check.source_works, "count", lambda items: dict.fromkeys(setup_check.source_works.READY, 3)):
            self.check()
        self.assertNotIn("not enough job sources", self.out)

    def test_a_score_check_that_waits_for_jobs_added_by_hand_is_an_open_point(self):
        with mock.patch.object(setup_check.setup_limited, "sources_on", lambda pack: 0):
            self.check()  # no source is on, so no search runs, and no job was added by hand
        self.assertIn("  - the score check is open (0 of 3), pack de: add a job by hand", self.out)
        with mock.patch.object(setup_check.setup_limited, "score_point", lambda pack: None):
            self.check()
        self.assertNotIn("the score check is open", self.out)

    def test_a_source_that_needs_a_reader_is_a_request_for_the_next_version(self):
        self.needs_a_reader()
        self.check()
        needing = [source for source in settings.get(f"sources.{PACK}.sources")
                   if (source.get("test") or {}).get("state") == "needs a reader"]
        self.assertTrue(needing)
        self.assertIn(f"request for the next version: {len(needing)} sources of the pack {PACK} need a reader", self.out)
        for source in settings.get(f"sources.{PACK}.sources"):  # no source is named: an address can show where the user looks
            self.assertNotIn(source["address"], self.out)
            self.assertNotIn(setup_check.sources._host(source["address"]), self.out)

    def test_a_newer_shipped_pack_is_named(self):
        self.check()
        self.assertNotIn("is newer than your copy", self.out)  # the example holds the date of the shipped pack
        settings.set(f"region.{PACK}.pack_date", "2000-01-01")
        self.assertEqual(self.check(), 0)
        self.assertIn("the shipped pack de is newer than your copy", self.out)

    def test_sources_that_cannot_be_read_are_an_open_point(self):
        with open(settings.path("sources", "de"), "w", encoding="utf-8") as f:
            f.write("{")
        self.check()
        self.assertIn("the job sources of the pack de cannot be read", self.out)


class SecondPack(Case):
    """A user with two packs: each pack has its own open points, and a fault of one pack hides no point of the other."""
    SECOND = "uk"

    def setUp(self):
        super().setUp()
        self.passing()
        folder = os.path.dirname(settings.path("region", self.SECOND))
        os.makedirs(folder)
        shutil.copy(os.path.join(ROOT, "regions", self.SECOND, "region.json"), folder)
        with open(settings.path("sources", self.SECOND), "w", encoding="utf-8") as f:
            json.dump({"format": settings.FORMAT, "sources": []}, f)
        settings.set("profile.regions", [PACK, self.SECOND])

    def test_the_check_passes_with_two_packs_and_names_the_count_of_the_job_sources_of_each(self):
        self.assertEqual(self.check(), 0, self.out)
        for pack in (PACK, self.SECOND):
            self.assertIn(f"not enough job sources yet (0 of 3), pack {pack}: run /setup sources", self.out)

    def test_each_pack_has_its_point_for_a_score_check_by_hand(self):
        with mock.patch.object(setup_check.setup_limited, "sources_on", lambda pack: 0):
            self.check()
        for pack in (PACK, self.SECOND):
            self.assertIn(f"  - the score check is open (0 of 3), pack {pack}: add a job by hand", self.out)
        with mock.patch.object(setup_check.setup_limited, "score_point", lambda pack: None if pack == PACK else "the point of " + pack):
            self.check()
        self.assertIn("  - the point of " + self.SECOND, self.out)  # the second pack is asked too, not only the first
        self.assertNotIn("the point of " + PACK, self.out)

    def test_a_newer_shipped_pack_is_named_for_the_pack_that_is_older_only(self):
        settings.set(f"region.{self.SECOND}.pack_date", "2000-01-01")
        self.check()
        self.assertIn(f"the shipped pack {self.SECOND} is newer than your copy", self.out)
        self.assertNotIn(f"the shipped pack {PACK} is newer", self.out)

    def test_sources_of_one_pack_that_cannot_be_read_hide_no_point_of_the_other_pack(self):
        with open(settings.path("sources", self.SECOND), "w", encoding="utf-8") as f:
            f.write("{")
        self.assertEqual(self.check(), 1)  # a file of the settings that cannot be read fails the check
        self.assertIn(f"FAILED: settings: unreadable: sources.{self.SECOND}", self.out)
        self.assertIn(f"the job sources of the pack {self.SECOND} cannot be read", self.out)
        self.assertNotIn(f"the job sources of the pack {PACK} cannot be read", self.out)
        self.assertIn(f"not enough job sources yet (0 of 3), pack {PACK}", self.out)
        # the score check has no point here: a job added by hand is judged with the sources of each pack

    def test_a_source_that_needs_a_reader_counts_for_its_own_pack(self):
        self.needs_a_reader()
        self.check()
        self.assertIn(f"sources of the pack {PACK} need a reader", self.out)
        self.assertNotIn(f"sources of the pack {self.SECOND} need a reader", self.out)


class Rules(Case):
    def test_a_command_of_a_search_with_no_allow_rule_is_named(self):
        self.passing()
        patch = mock.patch.object(setup_check, "not_covered", lambda: ["python3 scripts/job_run.py daily"])
        with patch:
            self.assertEqual(self.check(), 0)
        self.assertIn("no allow rule covers this command of a search: python3 scripts/job_run.py daily", self.out)

    def test_the_forms_of_an_allow_rule(self):
        command = "python3 scripts/job_run.py daily"
        for rule in ("Bash", "Bash(*)", "Bash(python3 scripts/job_run.py:*)", "Bash(python3 scripts/job_run.py *)", f"Bash({command})"):
            self.assertTrue(setup_check._covers(rule, command), rule)
        for rule in ("Read", "Bash(python3 scripts/limits.py:*)", "Bash(python3 scripts/job_run.py weekly)", None):
            self.assertFalse(setup_check._covers(rule, command), rule)

    def test_the_rules_come_from_the_local_settings_of_claude_code(self):
        files = {"settings.json": {"permissions": {"allow": ["Bash(python3 scripts/job_run.py daily)"]}},
                 "settings.local.json": {"permissions": {"allow": ["Bash(python3 scripts/job_run.py weekly)"]}}}
        with mock.patch.object(setup_check, "_json", lambda *names: files[names[-1]]):  # the shared file and the local one
            self.assertEqual(setup_check.not_covered(), ["python3 scripts/limits.py status"])
        for broken in (None, [], {"permissions": []}, {"permissions": {"allow": "Bash"}}):
            with mock.patch.object(setup_check, "_json", lambda *names: broken):
                self.assertEqual(setup_check.not_covered(), list(setup_check.SEARCH_COMMANDS))

    def test_each_command_of_a_search_names_a_script_that_exists(self):
        for command in setup_check.SEARCH_COMMANDS:
            self.assertTrue(os.path.exists(os.path.join(ROOT, command.split()[1])), command)


class Version(Case):
    def test_the_version_is_the_date_of_the_newest_release(self):
        with open(os.path.join(self.top, "CHANGELOG.md"), "w", encoding="utf-8") as f:
            f.write("# Changes\n\nFirst release: 2030-01-01.\n\n## 2031-02-03\n\n- a change\n\n## 2030-01-01\n")
        with mock.patch.object(settings, "ROOT", self.top):
            self.assertEqual(setup_check.version(), "2031-02-03")
            os.remove(os.path.join(self.top, "CHANGELOG.md"))
            self.assertEqual(setup_check.version(), "no release yet")


class WriteTest(Case):
    def test_the_check_changes_no_file(self):
        self.repo()
        for my in (self.my, os.path.join(self.top, "empty")):  # a full personal folder, and one that is not there yet
            code, written = writes.run([sys.executable, os.path.join(ROOT, "scripts", "setup_check.py")], my)
            self.assertIn(code, (0, 1))
            self.assertEqual(written, [])
            self.assertFalse(os.path.exists(os.path.join(self.top, "empty")))


class CommandFile(unittest.TestCase):
    def test_the_command_file_names_the_check(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            self.assertIn("python3 scripts/setup_check.py", f.read())


if __name__ == "__main__":
    unittest.main()
