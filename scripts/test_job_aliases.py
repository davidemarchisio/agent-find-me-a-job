#!/usr/bin/env python3
"""Tests of the builder and the review of the title list (scripts/job_aliases.py), with a stand-in of the model.

The settings are those of the example person. Each title list is in a temporary folder. No test
calls a model. Each title is invented.

Run: python3 scripts/test_job_aliases.py
"""
import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_aliases  # noqa: E402
import job_flags  # noqa: E402
import job_levels  # noqa: E402
import model_call  # noqa: E402
from test_job_flags import ExamplePerson, example, make_person  # noqa: E402

NOW = dt.datetime(2026, 11, 9, 12, 0, 0)
TRACKS = list(example("profile.json")["targets"]["tracks"])


class FakeAsk:
    """It answers each prompt with the next reply (a text) and records the prompts."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def built(path, when, *replies):
    """A build. With no list yet it writes the list; over a list it is a proposal, and this accepts it."""
    first = not path.exists()
    tracks = job_aliases.build(FakeAsk(*replies or ['["x"]'] * len(TRACKS)), when, path)
    return tracks if first else job_aliases.accept(when, path)


class TitleListTest(ExamplePerson):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "title-list.json"

    def saved(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_the_first_build_asks_one_time_for_each_track_and_writes_the_list_with_no_accept(self):
        ask = FakeAsk(*[f'Here you go:\n```json\n["Leiter {t}", "Leiter {t}", " "]\n```' for t in TRACKS])
        job_aliases.build(ask, NOW, self.path)
        self.assertEqual(len(ask.prompts), len(TRACKS))
        profile = example("profile.json")
        for track, prompt in zip(TRACKS, ask.prompts):  # each value of the prompt is a value of the profile
            self.assertIn(f'"{track}": {profile["targets"]["tracks"][track]}', prompt)
            self.assertIn(", ".join(profile["languages"]), prompt)
            self.assertIn(", ".join(profile["targets"]["titles"]), prompt)
            self.assertIn(", ".join(job_levels.words_from(job_levels.floor())), prompt)
        # there was no list: the build wrote it at once, and a search can read it. No title two times, no blank title
        self.assertEqual(job_flags.load_aliases(self.path), {t: [f"Leiter {t}"] for t in TRACKS})
        self.assertEqual((self.saved()["built"], self.saved()["reviewed"]), (NOW.date().isoformat(),) * 2)
        self.assertFalse(job_aliases.proposal_path(self.path).exists())
        self.assertIsNone(job_aliases.age_warning(NOW, self.path))

    def test_build_with_a_bad_answer_writes_nothing(self):
        with self.assertRaises(ValueError):
            job_aliases.build(FakeAsk('["ok"]', "no json here"), NOW, self.path)
        self.assertFalse(self.path.exists())
        self.assertFalse(job_aliases.proposal_path(self.path).exists())

    def test_build_keeps_a_title_in_the_first_track_only_and_removes_an_old_proposal(self):
        job_aliases.proposal_path(self.path).write_text('{"add": {"A": ["Stale"]}, "remove": {}}', encoding="utf-8")
        tracks = built(self.path, NOW, '["Shared", "Only one"]', '["shared", "Only two"]')
        self.assertEqual(tracks, {TRACKS[0]: ["Shared", "Only one"], TRACKS[1]: ["Only two"]})
        self.assertEqual(job_flags.load_aliases(self.path), tracks)
        self.assertFalse(job_aliases.proposal_path(self.path).exists())  # a proposal with no list is applied to no list

    def test_a_build_over_a_list_changes_nothing_before_accept(self):
        built(self.path, NOW)
        job_aliases.build(FakeAsk(*['["y"]'] * len(TRACKS)), NOW, self.path)
        self.assertEqual(job_flags.load_aliases(self.path)[TRACKS[0]], ["x"])  # the second build is a proposal
        self.assertEqual(json.loads(job_aliases.proposal_path(self.path).read_text(encoding="utf-8"))["tracks"][TRACKS[0]], ["y"])
        job_aliases.accept(NOW, self.path)
        self.assertEqual(job_flags.load_aliases(self.path)[TRACKS[0]], ["y"])

    def test_a_profile_with_no_tracks_builds_nothing(self):
        make_person(self, profile={"targets.tracks": None})
        ask = FakeAsk()
        with self.assertRaisesRegex(job_aliases.settings.SettingsError, "missing: profile.targets.tracks"):
            job_aliases.build(ask, NOW, self.path)
        self.assertEqual(ask.prompts, [])

    def test_review_proposes_and_accept_applies(self):
        self.path.write_text(json.dumps({"format": 1, "tracks": {"A": ["Old Title", "Keep Title"], "B": ["Other"]}}), encoding="utf-8")
        ask = FakeAsk('{"add": {"A": ["New Title"], "Z": ["Bogus"]}, "remove": {"A": ["Old Title", "Not In List"]}}')
        proposal = job_aliases.review(ask, NOW, self.path)
        self.assertEqual(proposal, {"add": {"A": ["New Title"]}, "remove": {"A": ["Old Title"]}})  # no unknown track, no unknown title
        self.assertEqual(self.saved()["tracks"]["A"], ["Old Title", "Keep Title"])  # the list waits for the user
        job_aliases.accept(NOW, self.path)
        self.assertEqual(self.saved(), {"format": 1, "tracks": {"A": ["Keep Title", "New Title"], "B": ["Other"]},
                                        "reviewed": NOW.date().isoformat()})
        self.assertFalse(job_aliases.proposal_path(self.path).exists())

    def test_review_and_accept_take_an_odd_answer_and_an_odd_proposal(self):
        self.path.write_text(json.dumps({"tracks": {"A": ["One"]}}), encoding="utf-8")
        self.assertEqual(job_aliases.review(FakeAsk('{"add": ["x"], "remove": null}'), NOW, self.path), {"add": {}, "remove": {}})
        job_aliases.proposal_path(self.path).write_text('{"add": {"Z": ["x"]}}', encoding="utf-8")  # unknown track, no "remove"
        self.assertEqual(job_aliases.accept(NOW, self.path), {"A": ["One"]})

    def test_the_age_warning_comes_after_four_weeks_or_with_no_date(self):
        self.assertIn("never", job_aliases.age_warning(NOW, self.path))
        built(self.path, NOW - dt.timedelta(days=28))
        self.assertIsNone(job_aliases.age_warning(NOW, self.path))
        built(self.path, NOW - dt.timedelta(days=29))
        self.assertIn("29 days", job_aliases.age_warning(NOW, self.path))
        job_aliases.review(FakeAsk('{"add": {}, "remove": {}}'), NOW, self.path)
        job_aliases.accept(NOW, self.path)  # a review starts the time again
        self.assertIsNone(job_aliases.age_warning(NOW, self.path))
        self.assertEqual(self.saved()["built"], (NOW - dt.timedelta(days=29)).date().isoformat())
        for bad in ("null", "[]", '{"reviewed": null}', "{"):
            self.path.write_text(bad, encoding="utf-8")
            self.assertIn("never", job_aliases.age_warning(NOW, self.path))

    def command(self, *args, ask=None):
        """(exit code, the text of stdout, the text of stderr) of the command on the list of the test."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = job_aliases.main(list(args), ask=ask or FakeAsk(), path=self.path)
        return code, out.getvalue(), err.getvalue()

    def test_a_command_that_fails_prints_one_line_and_ends_with_exit_1(self):
        def no_model(prompt):
            raise model_call.ModelCallError("the model call gave no answer in 5 seconds")
        cases = [(("accept",), None, "there is no proposal to apply"), (("review",), None, "there is no title list to review"),
                 (("build",), no_model, "the model call gave no answer"), (("build",), FakeAsk("no json here"), "did not answer with a JSON list")]
        for args, ask, words in cases:
            with self.subTest(args=args, words=words):
                code, out, err = self.command(*args, ask=ask)
                self.assertEqual((code, out), (1, ""))
                self.assertRegex(err, r"\Ajob_aliases: [^\n]*%s[^\n]*\n\Z" % words)
        job_aliases.proposal_path(self.path).write_text("{", encoding="utf-8")
        self.assertEqual(self.command("accept")[::2], (1, "job_aliases: the title list or the proposal is not a JSON file\n"))
        self.assertFalse(self.path.exists())

    def test_the_commands_end_with_exit_0_and_a_wrong_call_prints_the_usage(self):
        code, out, err = self.command("build", ask=FakeAsk(*['["x"]'] * len(TRACKS)))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("The title list is written.", out)  # the first build: no accept step
        self.assertNotIn("accept", out)
        self.assertEqual(self.command("accept")[0], 1)  # there is no proposal
        code, out, err = self.command("build", ask=FakeAsk(*['["y"]'] * len(TRACKS)))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("accept", out)  # over a list: a proposal
        self.assertEqual(self.command("accept"), (0, "Applied.\n", ""))
        self.assertEqual(self.command("check"), (0, "The title list is current.\n", ""))
        with self.assertRaises(SystemExit) as stop:
            job_aliases.main(["other"], path=self.path)
        self.assertEqual(stop.exception.code, job_aliases.__doc__)

    def test_the_list_of_the_example_person_has_the_tracks_of_its_profile(self):
        self.assertEqual(list(job_flags.load_aliases()), TRACKS)

    def test_the_model_of_the_builder_is_the_one_function_for_model_calls(self):
        with mock.patch.object(model_call, "ask", return_value=("the answer", {})) as ask:
            self.assertEqual(job_aliases.model_ask("the prompt"), "the answer")
        ask.assert_called_once_with("the prompt", source="title-list")


if __name__ == "__main__":
    unittest.main()
