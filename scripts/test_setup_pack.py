#!/usr/bin/env python3
"""Tests of the region step of setup for a user with a shipped pack (scripts/setup_pack.py).

Each test works in an empty personal folder inside a new outer repo. The person is the Germany
person: the country of the profile is DE, and the shipped pack is regions/de/.

Run: python3 scripts/test_setup_pack.py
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
import setup_pack  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402

PACK = "de"
COMMAND_FILE = os.path.join(ROOT, ".claude", "commands", "setup.md")
LIMIT = "profile.limits.agents_week_tokens"


def shipped(name="region.json"):
    with open(os.path.join(ROOT, "regions", PACK, name), encoding="utf-8") as f:
        return f.read()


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
        self.before = shipped()

    def run_command(self, *args, stdin=""):
        """The exit code of one command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = setup_pack.main(list(args), stdin=io.StringIO(stdin))
        self.out = out.getvalue()
        return code

    def ok(self, *args, **more):
        self.assertEqual(self.run_command(*args, **more), 0, self.out)

    def copied(self):
        self.ok("approve")
        self.ok("copy")

    def own(self, name="region.json"):
        with open(os.path.join(self.my, "region", PACK, name), encoding="utf-8") as f:
            return f.read()

    def log(self):
        return subprocess.run(["git", "-C", self.my, "log", "--format=%s"], capture_output=True, text=True).stdout


class Approval(Case):
    def test_no_command_works_before_the_yes(self):
        for command in (["copy"], ["rules"], ["rule", "paper", "x"], ["photo"], ["sample"], ["documents"], ["accept"],
                        ["tokens", "5"]):
            self.assertEqual(self.run_command(*command), 1, command)
            self.assertIn("did not approve", self.out)
        self.assertFalse(os.path.exists(os.path.join(self.my, "region")))

    def test_the_notice_names_the_limit_and_both_steps(self):
        self.ok("notice")
        self.assertIn(str(settings.DEFAULTS[LIMIT]), self.out)
        self.assertIn("the region step and the sources step", self.out)
        self.assertIn("approved: no", self.out)

    def test_the_yes_saves_its_day_and_the_four_limits(self):
        self.ok("approve")
        with open(os.path.join(self.my, "profile.json"), encoding="utf-8") as f:
            limits = json.load(f)["limits"]
        self.assertEqual(limits, {name: settings.DEFAULTS[f"profile.limits.{name}"] for name in setup_pack.LIMITS})
        self.assertTrue(settings.get("setup-state.agents_approved"))
        self.ok("notice")
        self.assertNotIn("approved: no", self.out)

    def test_a_limit_of_the_user_is_kept(self):
        settings.set(LIMIT, 7)
        self.ok("approve")
        self.assertEqual(settings.get(LIMIT), 7)


class Copy(Case):
    def test_the_germany_person_gets_the_pack_with_its_date(self):
        self.copied()
        self.assertEqual(self.own(), shipped())
        self.assertEqual(self.own("sources.json"), shipped("sources.json"))
        self.assertEqual(settings.get(f"region.{PACK}.pack_date"), json.loads(shipped())["pack_date"])
        self.assertIn(f"the date of the pack: {json.loads(shipped())['pack_date']}", self.out)
        self.assertEqual(settings.get("profile.regions"), [PACK])
        self.assertIn("the shipped pack of the country is copied", self.log())
        self.assertEqual(settings.check().count("invalid"), 0)

    def test_a_country_with_no_shipped_pack_is_named(self):
        settings.set("profile.person.country", "PT")  # no folder of regions/ names it
        self.ok("approve")
        self.assertEqual(self.run_command("copy"), 1)
        self.assertIn("no shipped pack covers the country", self.out)

    def test_a_second_copy_keeps_the_files_of_the_user(self):
        self.copied()
        self.ok("rule", "paper", "Mein Papier.")
        changed = self.own()
        self.ok("copy")
        self.assertEqual(self.own(), changed)
        self.assertIn("kept: the file region.json", self.out)
        self.assertNotIn("newer", self.out)

    def test_a_newer_shipped_pack_replaces_only_after_over_and_never_the_sources(self):
        self.copied()
        settings.set(f"region.{PACK}.pack_date", "2000-01-01")
        self.ok("rule", "paper", "Mein Papier.")
        settings.set(f"sources.{PACK}.state.state", "limited")
        sources = self.own("sources.json")
        self.ok("copy")
        self.assertIn("the shipped pack is newer", self.out)
        self.assertIn("These parts differ: paper", self.out)
        self.assertIn("Mein Papier.", self.own())
        self.ok("copy", "--over")
        self.assertEqual(self.own(), shipped())
        self.assertEqual(self.own("sources.json"), sources)


class Rules(Case):
    def setUp(self):
        super().setUp()
        self.copied()
        self.rules = json.loads(shipped())["rules"]

    def test_the_first_screen_holds_the_weak_rules_only(self):
        self.ok("rules")
        for topic, rule in self.rules.items():
            self.assertEqual(f"- {topic}: " in self.out, rule["state"] != "confirmed", topic)
        self.assertIn("`rules all` shows each rule", self.out)
        self.assertLess(self.out.index(setup_pack.NO_SOURCE), self.out.index("- outreach_emails: "))  # no link
        # a weak rule with links of two hosts is not below the sentence "no page that was read"
        self.assertLess(self.out.index(setup_pack.NOT_AGREED), self.out.index("- skills: "))
        self.assertLess(self.out.index("- outreach_emails: "), self.out.index(setup_pack.NOT_AGREED))
        # the shipped pack has no weak rule with one host now: the copy of the user gets one
        self.assertNotIn(setup_pack.ONE_SOURCE, self.out)
        rule = self.rules["follow_up"]
        settings.set(f"region.{PACK}.rules.follow_up", json.dumps({**rule, "links": rule["links"][:1], "state": "not confirmed"}))
        self.ok("rules")
        one = self.out.index(setup_pack.ONE_SOURCE)
        self.assertLess(one, self.out.index("- follow_up: "))  # one host
        self.assertLess(self.out.index("- follow_up: "), self.out.index(setup_pack.NO_SOURCE))

    def test_a_copy_with_a_wrong_rule_gives_a_message_and_no_error_of_the_program(self):
        text = self.own().replace('"state": "not confirmed"', '"state": "perhaps"', 1)
        with open(os.path.join(self.my, "region", PACK, "region.json"), "w", encoding="utf-8") as f:
            f.write(text)
        self.assertEqual(self.run_command("rules"), 1)
        self.assertIn("is not valid: run `check`", self.out)
        self.assertEqual(self.run_command("check"), 1)
        self.assertIn(f"invalid: region.{PACK}.rules", self.out)

    def test_show_all_holds_each_rule(self):
        self.ok("rules", "all")
        for topic in self.rules:
            self.assertIn(f"- {topic}: ", self.out)

    def test_the_rules_of_a_cv_and_of_a_letter(self):
        self.ok("rules", "cv")
        self.assertIn("- cv_length: ", self.out)
        self.assertIn("the value page_limits", self.out)
        self.assertNotIn("- formality: ", self.out)
        self.ok("rules", "letter")
        self.assertIn("- formality: ", self.out)
        self.assertIn("the value avoid_phrases", self.out)

    def test_a_changed_rule_is_in_the_copy_of_the_user_and_not_in_the_shipped_pack(self):
        self.ok("rule", "formality", "Schreibe mit du.")
        self.ok("value", "letter_counts", "words_max", "250")
        own = json.loads(self.own())["rules"]
        self.assertEqual(own["formality"]["rule"], "Schreibe mit du.")
        self.assertEqual(own["formality"]["links"], self.rules["formality"]["links"])
        self.assertEqual(own["letter_counts"]["values"]["words_max"], "250")
        self.assertEqual(shipped(), self.before)
        self.assertIn("the user changed a rule of the region", self.log())
        self.assertEqual(settings.check().count("invalid"), 0)

    def test_an_unknown_rule_or_value_and_a_text_for_a_number_are_refused(self):
        self.assertEqual(self.run_command("rule", "no_such_rule", "x"), 1)
        self.assertIn("no rule with this name", self.out)
        self.assertEqual(self.run_command("value", "letter_counts", "no_such", "3"), 1)
        self.assertEqual(self.run_command("value", "letter_counts", "words_max", "many"), 1)
        self.assertEqual(self.run_command("value", "photo_personal_data", "photo", "1"), 1)  # a word is no number
        self.assertEqual(self.own(), shipped())

    def test_a_photo_is_asked_only_where_it_is_usual(self):
        self.ok("photo")
        self.assertIn("ask the user", self.out)
        self.ok("photo", "no")
        self.assertEqual(settings.get("profile.cv_photo"), "no")
        self.assertIn("puts no photo on a CV", self.out)
        rule = dict(self.rules["photo_personal_data"])
        del rule["values"]
        settings.set(f"region.{PACK}.rules.photo_personal_data", rule)
        self.ok("photo")
        self.assertIn("do not ask", self.out)
        self.assertEqual(self.run_command("photo", "yes"), 1)
        self.assertEqual(settings.get("profile.cv_photo"), "no")

    def test_the_sample_letter_is_checked_with_the_counts_and_the_phrases(self):
        paragraph = " ".join(["Wort"] * 60)
        self.ok("sample", stdin="\n\n".join([paragraph] * 4))
        self.assertIn("4 paragraphs, 240 words", self.out)
        self.assertEqual(self.run_command("sample", stdin="hiermit bewerbe ich mich bei Ihnen.\n\n" + paragraph), 1)
        self.assertIn("the letter has 2 paragraphs", self.out)
        self.assertIn("a phrase that the region avoids: hiermit bewerbe ich mich", self.out)

    def test_the_documents_name_what_the_system_cannot_make(self):
        self.ok("documents")
        self.assertIn("make: cover-letter, cv", self.out)
        self.assertIn("the system cannot make them: certificates", self.out)


class Limit(Case):
    def setUp(self):
        super().setUp()
        self.copied()
        settings.set(LIMIT, 1000)

    def test_the_step_stops_at_the_agents_value_with_save_and_stop(self):
        self.ok("tokens", "600")
        self.ok("rules")
        self.assertEqual(self.run_command("tokens", "400"), setup_pack.STOP)
        self.assertIn("tokens of this step: 1000 of 1000", self.out)
        self.assertIn("save and stop", self.out)
        for command in (["rules"], ["rules", "all"], ["sample"]):
            self.assertEqual(self.run_command(*command), setup_pack.STOP, command)
            self.assertIn("save and stop", self.out)
        self.assertEqual(self.own(), shipped())  # what was saved stays saved
        self.ok("rule", "paper", "Mein Papier.")  # an answer that the user gave is still saved

    def test_a_higher_limit_opens_the_step_again(self):
        self.assertEqual(self.run_command("tokens", "1000"), setup_pack.STOP)
        settings.set(LIMIT, 5000)
        self.ok("rules")


class Done(Case):
    def test_the_check_names_each_missing_part_and_passes_after_the_accept(self):
        self.assertEqual(self.run_command("check"), 1)
        for part in ("the approval", "the copy of the pack", "the accept of the user"):
            self.assertIn(f"missing: {part}", self.out)
        self.copied()
        state = dict((step, state) for step, state, _, _ in setup_state.steps())
        self.assertEqual(state["region"], "started")
        self.ok("accept")
        self.ok("check")
        state = dict((step, state) for step, state, _, _ in setup_state.steps())
        self.assertEqual(state["region"], "done")
        self.assertTrue(settings.get("setup-state.region_accepted"))

    def test_the_example_person_has_the_region_step_done(self):
        with mock.patch.dict(os.environ, {settings.VARIABLE: os.path.join(ROOT, "examples", "person-de")}):
            self.assertEqual(setup_pack.check(), [])

    def test_the_command_file_names_each_command_of_the_tool(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            text = f.read()
        for command in ("notice", "approve", "copy", "copy --over", "rules", "rules cv", "rules letter", "rules all",
                        "rule TOPIC", "value TOPIC NAME NUMBER", "photo", "photo yes", "sample", "documents",
                        "tokens", "accept", "check"):
            self.assertIn(f"python3 scripts/setup_pack.py {command}", text)


if __name__ == "__main__":
    unittest.main()
