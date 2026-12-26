#!/usr/bin/env python3
"""Tests of the targets step of setup (scripts/setup_targets.py).

Each test works in an empty personal folder inside a new outer repo. The person is the Germany
person: the proposal holds the targets of the example person (examples/person-de/).

Run: python3 scripts/test_setup_targets.py
"""
import contextlib
import hashlib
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
import job_flags  # noqa: E402
import job_levels  # noqa: E402
import job_scorer  # noqa: E402
import settings  # noqa: E402
import setup_rules  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402
import setup_targets  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "person-de")
COMMAND_FILE = os.path.join(ROOT, ".claude", "commands", "setup.md")


def example(*names):
    with open(os.path.join(EXAMPLE, *names), encoding="utf-8") as f:
        return f.read()


def proposal():
    """The proposal that the agent makes for the Germany person."""
    targets = json.loads(example("profile.json"))["targets"]
    return {"titles": targets["titles"], "title_words": targets["title_words"], "levels": targets["levels"],
            "tracks": targets["tracks"], "title_list": json.loads(example("search", "title-list.json"))["tracks"]}


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.outer = os.path.join(self.top, "outer")
        self.my = os.path.join(self.outer, "my")
        os.mkdir(self.outer)
        subprocess.run(["git", "-C", self.outer, "init", "--quiet"], capture_output=True)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        setup_start.repo()
        settings.set("profile.person.country", "DE")
        os.makedirs(settings.path("sections"))
        with open(os.path.join(settings.path("sections"), "experience.tex"), "w", encoding="utf-8") as f:
            f.write(example("sections", "experience.tex"))

    def run_command(self, *args, stdin=""):
        """The exit code of one command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = setup_targets.main(list(args), stdin=io.StringIO(stdin))
        self.out = out.getvalue()
        return code

    def ok(self, *args, **more):
        self.assertEqual(self.run_command(*args, **more), 0, self.out)

    def fails(self, text, *args, **more):
        self.assertEqual(self.run_command(*args, **more), 1, self.out)
        self.assertIn(text, self.out)

    def propose(self, **changes):
        return self.run_command("propose", stdin=json.dumps({**proposal(), **changes}))

    def accepted(self):
        self.assertEqual(self.propose(), 0, self.out)
        self.ok("accept")

    def titles(self):
        try:
            return settings.get("profile.targets.titles")
        except settings.SettingsError:
            return None

    def log(self):
        return subprocess.run(["git", "-C", self.my, "log", "--format=%s"], capture_output=True, text=True).stdout


class Proposal(Case):
    def test_the_title_list_is_not_saved_before_the_accept(self):
        self.assertEqual(self.propose(), 0, self.out)
        self.assertFalse(os.path.exists(settings.path("titles")))
        self.assertIsNone(self.titles())
        self.assertEqual(job_levels._list(), [])
        self.ok("show")
        self.assertIn("Lagerleiter", self.out)
        self.assertFalse(os.path.exists(settings.path("titles")))
        self.fails("accept", "check")

    def test_the_germany_person_accepts_and_the_profile_holds_the_titles_and_the_levels(self):
        self.accepted()
        wanted = proposal()
        self.assertEqual(self.titles(), wanted["titles"])
        self.assertEqual(settings.get("profile.targets.title_words"), wanted["title_words"])
        self.assertEqual(settings.get("profile.targets.levels"), wanted["levels"])
        self.assertEqual(settings.get("profile.targets.tracks"), wanted["tracks"])
        self.assertEqual(job_flags.load_aliases(settings.path("titles")), wanted["title_list"])
        self.assertFalse(os.path.exists(setup_targets.proposal_path()))
        self.assertIn("accepted the titles", self.log())
        self.assertEqual(settings.check(), [line for line in settings.check() if "targets" not in line])

    def test_an_accept_with_no_proposal_saves_nothing(self):
        self.fails("no proposal", "accept")
        self.assertIsNone(self.titles())

    def test_a_proposal_with_a_wrong_part_is_refused_and_not_saved(self):
        for text, changes in (
                ("titles", {"titles": []}),
                ("title_words", {"title_words": ["Vertrieb"]}),  # no target title holds the word
                ("levels", {"levels": [{"level": "high", "words": ["Leiter"]}]}),
                ("levels", {"levels": []}),
                ("tracks", {"tracks": {}}),
                ("tracks", {"tracks": {"a.b": "a track"}, "title_list": {"a.b": ["Lagerleiter"]}}),
                ("tracks", {"tracks": {" a ": "a track"}, "title_list": {" a ": ["Lagerleiter"]}}),
                ("title_list", {"title_list": {"Lagerleitung": ["Lagerleiter"]}}),  # a track has no titles
                ("title_list", {"title_list": {**proposal()["title_list"], "Teamleitung": []}})):
            self.assertEqual(self.propose(**changes), 1, changes)
            self.assertIn(text, self.out)
            self.assertFalse(os.path.exists(setup_targets.proposal_path()))
        self.assertEqual(self.run_command("propose", stdin="no JSON"), 1)

    def test_a_second_accept_replaces_the_tracks(self):
        self.accepted()
        new = {"tracks": {"Lager": "Leitung eines Lagers"}, "title_list": {"Lager": ["Leiter Lager"]}}
        self.assertEqual(self.propose(**new), 0, self.out)
        self.ok("accept")
        self.assertEqual(settings.get("profile.targets.tracks"), new["tracks"])
        self.assertEqual(job_flags.load_aliases(settings.path("titles")), new["title_list"])

    def test_a_title_list_that_the_user_edited_is_not_replaced(self):
        self.accepted()
        with open(settings.path("titles"), "a", encoding="utf-8") as f:
            f.write("\n")
        self.assertEqual(self.propose(), 0, self.out)
        self.fails("edited since the last record", "accept")
        self.ok("accept", "--over")


class Pay(Case):
    def test_a_pay_is_saved_with_its_currency_and_its_period(self):
        self.ok("pay", "42000", "eur", "year")
        self.assertEqual([settings.get(f"profile.targets.pay_floor.{name}") for name in ("amount", "currency", "period")],
                         [42000, "EUR", "year"])
        self.assertIn("Pay floor: 42000 EUR for each year", job_scorer.person())

    def test_skip_means_no_limit(self):
        self.ok("pay", "42000", "EUR", "year")
        self.ok("pay", "skip")
        self.assertIn("Pay floor: none", job_scorer.person())

    def test_a_wrong_pay_is_not_saved(self):
        for answer in (["much", "EUR", "year"], ["42000", "Euro", "year"], ["42000", "EUR", "week"], ["0", "EUR", "year"]):
            self.assertEqual(self.run_command("pay", *answer), 1, answer)
        self.assertIn("Pay floor: none", job_scorer.person())


class Rules(Case):
    def test_the_rules_need_the_accept_of_the_titles(self):
        self.fails("accept", "rules", stdin=example("search", "scoring-rules.md"))
        self.assertFalse(os.path.exists(settings.path("scoring-rules")))

    def test_the_rules_are_saved_with_the_state_of_their_sources(self):
        self.accepted()
        self.ok("rules", stdin=example("search", "scoring-rules.md"))
        self.assertEqual(job_scorer.rules(), example("search", "scoring-rules.md"))
        self.assertIsNone(job_scorer.rubric_warning())
        self.ok("rules", "show")
        self.assertIn("## Hard requirements", self.out)
        self.fails("the rules file of the user", "check")
        setup_rules.make()
        self.ok("check")
        self.assertIn("targets: done", self.status())

    def status(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            setup_state.main(["status"])
        return out.getvalue()

    def test_rules_with_a_missing_part_are_not_saved(self):
        self.accepted()
        text = example("search", "scoring-rules.md").replace("## Hard requirements", "## Other")
        self.fails("## Hard requirements", "rules", stdin=text)
        self.fails("## The user must judge", "rules", stdin=example("search", "scoring-rules.md").replace("## The user must", "## You"))
        self.fails("no text", "rules", stdin=" \n")
        self.assertFalse(os.path.exists(settings.path("scoring-rules")))
        self.fails("scoring rules", "check")

    def test_rules_that_the_user_edited_are_not_replaced(self):
        self.accepted()
        self.ok("rules", stdin=example("search", "scoring-rules.md"))
        with open(settings.path("scoring-rules"), "a", encoding="utf-8") as f:
            f.write("- One more line.\n")
        self.fails("edited since the last record", "rules", stdin=example("search", "scoring-rules.md"))
        self.assertIn("One more line", job_scorer.rules())
        self.ok("rules", "--over", stdin=example("search", "scoring-rules.md"))

    def test_the_two_answers_on_work_change_no_state_before_they_are_given(self):
        self.accepted()
        before = job_scorer.rule_sources()["profile targets"]
        names = ("titles", "levels", "tracks", "pay_floor.amount", "pay_floor.currency", "pay_floor.period")
        old = {name: job_flags._optional(f"profile.targets.{name}") for name in names}
        self.assertEqual(before, hashlib.sha256(json.dumps(old, sort_keys=True).encode()).hexdigest())

    def test_a_changed_answer_on_wanted_work_makes_the_rules_old(self):
        self.accepted()
        self.ok("rules", stdin=example("search", "scoring-rules.md"))
        settings.set("profile.targets.unwanted", "Nachtschicht")
        self.assertIn("profile targets", job_scorer.rubric_warning())


class CommandFile(Case):
    def section(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            return f.read().split("## /setup targets")[1].split("## /setup sources")[0]

    def test_the_command_file_names_each_command_of_the_step(self):
        for command in ("propose", "show", "accept", "accept --over", "pay", "pay skip", "rules", "rules show", "check"):
            self.assertIn(f"python3 scripts/setup_targets.py {command}", self.section())

    def test_the_pay_question_says_the_effect_and_the_step_asks_for_no_token_limit(self):
        text = self.section()
        self.assertIn(setup_targets.PAY_EFFECT, text)
        self.assertIn("Ask for no token limit", text)
        self.assertIn("for no approval of the scoring rules", text)


if __name__ == "__main__":
    unittest.main()
