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
import re
import shlex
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
COMMAND_FILE = os.path.join(ROOT, ".claude", "setup-text.md")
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

    def test_the_notice_gives_the_size_for_the_case_of_the_user(self):
        for country, tokens, dollars in (("DE", "about 400,000 tokens", "about 11 US dollars"),  # a shipped pack
                                         ("PT", "about 600,000 to 2 million tokens", "about 30 to 40 US dollars")):
            settings.set("profile.person.country", country)
            self.ok("notice")
            size = next(line for line in self.out.splitlines() if line.startswith("the size: "))
            cost = next(line for line in self.out.splitlines() if line.startswith("the cost: "))
            self.assertIn(tokens, size)
            self.assertIn("This is no exact measure", size)
            self.assertIn(dollars, cost)
            self.assertEqual(self.out.splitlines()[-1], "approved: no")
            with open(os.path.join(ROOT, "docs", "states.md"), encoding="utf-8") as f:
                self.assertIn(tokens, f.read())  # where the number comes from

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

    def test_a_shipped_pack_with_no_language_gets_that_of_the_documents_also_in_a_copy_of_an_older_setup(self):
        settings.set("profile.person.country", "IT")
        settings.set("profile.document_language", "Italiano")
        self.copied()
        key = "region.it.latex_language"
        self.assertEqual(settings.get(key), "italian")
        settings.clear(key)  # an older setup saved none: the next run of the step does
        self.ok("copy")
        self.assertEqual(settings.get(key), "italian")
        settings.set(key, "english")  # the value of the user stays, also after the conventions are replaced
        self.ok("copy", "--over")
        self.assertEqual(settings.get(key), "english")
        settings.clear(key)
        settings.set("profile.document_language", "Polski")
        self.ok("copy")
        self.assertIn("settings.py set region.it.latex_language", self.out)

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
            # a confirmed rule shows only when the documents of this version do not follow it in full
            self.assertEqual(f"- {setup_pack.plain(topic)}: " in self.out, rule["state"] != "confirmed" or "not_applied" in rule, topic)
            self.assertNotIn(f"{topic}:", self.out)  # no name of a topic as the file saves it
        self.assertIn("`rules all` shows each rule", self.out)
        self.assertLess(self.out.index(setup_pack.NO_SOURCE), self.out.index("- An email to a person at an employer: "))  # no link
        # a weak rule with links of two hosts is not below the sentence "no page that was read"
        self.assertLess(self.out.index(setup_pack.NOT_AGREED), self.out.index("- The skills part of a CV: "))
        self.assertLess(self.out.index("- An email to a person at an employer: "), self.out.index(setup_pack.NOT_AGREED))
        # the shipped pack has no weak rule with one host now: the copy of the user gets one
        self.assertNotIn(setup_pack.ONE_SOURCE, self.out)
        rule = self.rules["follow_up"]
        settings.set(f"region.{PACK}.rules.follow_up", json.dumps({**rule, "links": rule["links"][:1], "state": "not confirmed"}))
        self.ok("rules")
        one = self.out.index(setup_pack.ONE_SOURCE)
        self.assertLess(one, self.out.index("- A question about a sent application: "))  # one host
        self.assertLess(self.out.index("- A question about a sent application: "), self.out.index(setup_pack.NO_SOURCE))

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
            self.assertIn(f"- {setup_pack.plain(topic)}: ", self.out)
            self.assertIn(topic, setup_pack.NAMES)  # each topic of a shipped pack has a plain name
        # A number that the text of the rule holds is not said a second time. A new number is, in plain words.
        letter = next(line for line in self.out.splitlines() if line.startswith("- The paragraphs and the words of a letter: "))
        self.assertEqual([letter.count(number) for number in (" 200 ", " 280 ", "words or")], [1, 1, 0])
        self.ok("value", "letter_counts", "words_max", "250")
        self.ok("rules", "all")
        self.assertIn("(250 words or fewer)", self.out)
        self.assertNotRegex(self.out, r"the value [a-z_.]+")  # plain words, and no name of the file
        for pack in os.listdir(os.path.join(ROOT, "regions")):  # each value that a rule of a shipped pack names has a plain name
            place = os.path.join(ROOT, "regions", pack, "region.json")
            for rule in json.load(open(place, encoding="utf-8")).get("rules", {}).values() if os.path.exists(place) else ():
                self.assertNotRegex(setup_pack.said(rule["rule"]) + rule.get("not_applied", ""), r"the value [a-z]+(_|\.[a-z])|the value address")
        self.assertIn("(a photo is usual, the header shows the town only)", self.out)
        self.assertNotRegex(self.out, r"\(values:| = \d|words_m|skills_in_a_line|second_email_days")

    def test_the_rules_of_a_cv_and_of_a_letter(self):
        self.ok("rules", "cv")
        self.assertIn("- The length of a CV: ", self.out)
        self.assertIn("the value page_limits", self.out)
        self.assertNotIn("- The tone: ", self.out)
        self.ok("rules", "letter")
        self.assertIn("- The tone: ", self.out)
        self.assertIn("the value avoid_phrases", self.out)

    def test_a_changed_rule_is_in_the_copy_of_the_user_and_not_in_the_shipped_pack(self):
        self.ok("rule", "The tone", "Schreibe mit du.")  # the name of the rule as the screen shows it
        self.ok("value", "letter_counts", "words_max", "250")  # or its name in the file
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

    def test_a_rule_that_the_templates_do_not_follow_is_marked_and_the_screen_says_it_in_one_line(self):
        marked = [topic for topic, rule in self.rules.items() if "not_applied" in rule]
        self.assertIn("dates", marked)  # a table with two columns, and a line with the signature: the CV has none
        self.ok("rules")
        sentence = self.out.index(setup_pack.NOT_APPLIED)
        for topic in marked:
            line = f"- {setup_pack.plain(topic)}: {self.rules[topic]['not_applied']}"
            self.assertEqual(self.out.count(line), 1, topic)
            self.assertLess(sentence, self.out.index(line))
        with open(COMMAND_FILE, encoding="utf-8") as f:  # the user reads this sentence: it speaks to the user
            self.assertIn('not-applied dates "You gave no months for some entries: the CV shows the years as you gave them."', f.read())
        self.ok("rules", "cv")
        self.assertIn(" Not applied by this version: " + self.rules["dates"]["not_applied"], self.out)
        # A value that the user does not have is saved in the same way, in the copy of the user.
        self.ok("not-applied", "formality", "The user has no value for it.")
        self.assertEqual(json.loads(self.own())["rules"]["formality"]["not_applied"], "The user has no value for it.")
        # A rule that the pack marks already keeps its sentence: the sentence of the user is added, one time.
        for _ in range(2):
            self.ok("not-applied", "dates", "The user has no months.")
        self.assertEqual(json.loads(self.own())["rules"]["dates"]["not_applied"],
                         self.rules["dates"]["not_applied"] + " The user has no months.")
        self.ok("rules")
        self.assertEqual(self.out.count("- The dates of a CV: "), 1)
        self.assertEqual(self.run_command("not-applied", "no_such_rule", "x"), 1)
        self.assertEqual(self.run_command("not-applied", "formality", " "), 1)
        self.assertEqual(settings.check().count("invalid"), 0)
        self.assertEqual(shipped(), self.before)

    def test_the_texts_say_what_a_mark_means_and_ask_one_question_for_a_value_of_the_user(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            text = f.read()
        region = text[text.index("## /setup region"):text.index("## /setup targets")]
        for words in ("Do you have the months? (I give them / I have none)", "python3 scripts/setup_pack.py not-applied dates",
                      setup_pack.NOT_APPLIED):
            self.assertIn(words, region)
        with open(os.path.join(ROOT, ".claude", "commands", "setup-region.md"), encoding="utf-8") as f:
            builder = f.read()
        self.assertIn('"not_applied"', builder)
        self.assertIn("What the documents of this version do", builder)
        with open(os.path.join(ROOT, ".claude", "skills", "application-verifier", "SKILL.md"), encoding="utf-8") as f:
            self.assertIn("`not_applied`", f.read())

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

    def test_the_rules_of_the_letter_show_the_example_letter_of_the_pack_and_it_fits_the_rules_of_its_pack(self):
        self.ok("rules", "letter")
        self.assertNotIn(setup_pack.EXAMPLE, self.out)  # the pack for Germany has none
        with open(os.path.join(ROOT, "regions", "it", "region.json"), encoding="utf-8") as f:
            pack = json.load(f)
        letter = "\n\n".join(pack["example_letter"])
        settings.set(f"region.{PACK}.example_letter", pack["example_letter"])
        self.ok("rules", "letter")
        self.assertTrue(self.out.rstrip().endswith(f"{setup_pack.EXAMPLE}\n\n{letter}"))
        self.ok("rules", "cv")
        self.assertNotIn(setup_pack.EXAMPLE, self.out)
        settings.set(f"region.{PACK}.rules.letter_counts", pack["rules"]["letter_counts"])
        self.ok("sample", stdin=letter)
        for phrase in re.findall(r'"([^"]+)"', pack["rules"]["words_to_avoid"]["rule"]):
            self.assertNotIn(phrase.lower(), letter.lower())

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
        self.assertIn("tokens of this step: 1,000 of 1,000", self.out)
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


class NewPack(Case):
    """A country with no shipped pack: the pack that the region builder made."""
    PAGES = ["http://service-one/apply", "http://school-one/career"]

    def setUp(self):
        super().setUp()
        import setup_region
        settings.set("profile.person.country", "PT")
        self.pack = setup_region.pack()["pack"]
        setup_region.start(self.pack, "PT")
        check = lambda url, *more: (200, "The advice of the page.")  # noqa: E731
        check.read = lambda url, *more: "The advice of the page."
        for address in self.PAGES:
            setup_region.fetch(self.pack, address, check=check)
        setup_region.rule(self.pack, "photo_personal_data", {"rule": "A photo is usual.", "links": self.PAGES,
                                                             "values": {"photo": "usual"}})
        setup_region.rule(self.pack, "certificates", {"rule": "Send none.", "links": self.PAGES, "other": "Send each one."})
        setup_region.rule(self.pack, "dates", {"rule": "Month and year. The CV ends with the signature.", "links": self.PAGES,
                                               "not_applied": "The CV has no line for a signature."})
        setup_region.documents(self.pack, {"cv": "system", "cover-letter": "system", "certificates": "user"})

    def section(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            text = f.read()
        return text[text.index("### A country with no shipped pack"):text.index("## /setup targets")]

    def test_each_command_of_the_section_for_a_new_pack_runs_on_a_new_pack(self):
        self.assertEqual(self.pack, "pt")
        commands = list(dict.fromkeys(re.findall(r"`(python3 scripts/[^`]+)`", self.section())))
        self.assertGreater(len(commands), 9, commands)
        self.assertIn("python3 scripts/setup_pack.py photo", commands)
        words = {"PACK": self.pack, "TOPIC": "certificates", "XX": "EE", "'<the new text>'": "'Send the copies.'"}
        settings.set("profile.person.name", "Max Mustermann")  # the CV step comes before the region step
        for name in ("cv.tex", "identity.tex"):
            shutil.copy(os.path.join(ROOT, "examples", "person-de", name), self.my)
        shutil.copytree(os.path.join(ROOT, "examples", "person-de", "sections"), os.path.join(self.my, "sections"), dirs_exist_ok=True)
        if not all(shutil.which(tool) for tool in ("pdflatex", "pdftotext")):
            commands.remove("python3 scripts/setup_cv.py compile")
        for command in commands:
            for word, value in words.items():
                command = re.sub(rf"(?<![\w<]){re.escape(word)}(?![\w>])", lambda _: value, command)
            self.assertNotRegex(command, r"[A-Z]{4}|<", "the test has no value for a word of this command")
            done = subprocess.run([sys.executable, "-B", *shlex.split(command)[1:]], cwd=ROOT, capture_output=True,
                                  text=True, stdin=subprocess.DEVNULL, env={**os.environ, settings.VARIABLE: self.my})
            self.assertEqual(done.returncode, 0, f"{command}\n{done.stdout}{done.stderr}")
            self.assertNotIn("Traceback", done.stderr, command)

    def test_the_builder_saves_the_mark_of_a_rule_that_the_templates_do_not_follow_and_the_screen_shows_it(self):
        import setup_region
        saved = settings.get(f"region.{self.pack}.rules.dates")
        self.assertEqual((saved["state"], saved["not_applied"]), ("confirmed", "The CV has no line for a signature."))
        lines = setup_region.screen(self.pack)  # a confirmed rule is not in the short list: its mark is
        self.assertEqual(lines[lines.index(setup_pack.NOT_APPLIED) + 1], "- The dates of a CV: The CV has no line for a signature.")
        self.assertTrue(any(line.endswith(" Not applied by this version: The CV has no line for a signature.")
                            or " Not applied by this version: The CV has no line for a signature. Sources:" in line
                            for line in setup_region.screen(self.pack, True)))
        with self.assertRaises(setup_region.SetupError):
            setup_region.rule(self.pack, "paper", {"rule": "A4.", "links": self.PAGES, "not_applied": " "})
        self.assertEqual([line for line in settings.check() if "invalid" in line], [])

    def test_the_photo_question_is_asked_and_saved_for_a_pack_that_the_builder_made(self):
        import setup_region
        self.ok("approve")
        self.assertEqual(self.run_command("photo"), 1)  # the run of the builder has not ended
        self.assertIn("the run of the builder has not ended", self.out)
        setup_region.end(self.pack)
        self.ok("photo")
        self.assertIn("ask the user", self.out)
        self.ok("photo", "yes")
        self.assertEqual(settings.get("profile.cv_photo"), "yes")
        self.ok("rule", "formality", "Write with the first name.")
        self.assertEqual(settings.get(f"region.{self.pack}.rules.formality")["rule"], "Write with the first name.")
        self.ok("documents")
        self.assertIn("the system cannot make them: certificates", self.out)
        # The sample letter of a new pack: the rules of a letter, and the check with the counts of the pack.
        self.assertIn("python3 scripts/setup_pack.py rules letter", self.section())
        self.assertIn("part 7 of the parts for a shipped pack", self.section())
        self.ok("rules", "letter")
        self.assertIn("Write with the first name.", self.out)
        self.ok("sample", stdin="\n\n".join([" ".join(["word"] * 60)] * 4))
        self.assertIn("4 paragraphs, 240 words", self.out)
        self.assertEqual(self.run_command("sample", stdin="Two words."), 1)
        self.assertIn("the letter has 1 paragraphs", self.out)
        setup_region.accept(self.pack)
        self.ok("check")
        self.assertEqual(self.run_command("copy"), 1)  # a copy is of a shipped pack only
        self.assertIn("no shipped pack covers the country", self.out)


if __name__ == "__main__":
    unittest.main()
