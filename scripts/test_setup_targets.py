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
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import fetch_ats  # noqa: E402
import job_flags  # noqa: E402
import job_levels  # noqa: E402
import job_run  # noqa: E402
import job_scorer  # noqa: E402
import job_sources  # noqa: E402
import settings  # noqa: E402
import setup_rules  # noqa: E402
import setup_scores  # noqa: E402
import setup_start  # noqa: E402
import setup_state  # noqa: E402
import setup_targets  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "person-de")
COMMAND_FILE = os.path.join(ROOT, ".claude", "setup-text.md")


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

    def test_the_help_holds_one_full_proposal_and_says_how_a_title_is_compared(self):
        head = setup_targets.__doc__
        self.ok("propose", stdin=head.split("One full proposal, with invented values:\n")[1].split("\n\n")[0])
        self.assertTrue(fetch_ats.on_track("Lagerist", ["Lager"], []))
        self.assertFalse(fetch_ats.on_track("Mitarbeit im Team", ["IT"], []))
        self.assertTrue(fetch_ats.unwanted("Leiter Logistik (m/w/d)", [], ["Leiter Logistik"]))
        self.assertFalse(fetch_ats.unwanted("Lagerleiter Logistik", [], ["Leiter Logistik"]))
        self.assertIn(f"the daily search {job_run.DAILY_DAYS} days, the weekly search {job_run.WEEKLY_DAYS} days", head)
        self.assertIn(f"{{days}} gets {job_sources.DAYS}", head)
        self.assertTrue(setup_scores.SEARCH.endswith(" daily"))  # the first search of setup

    def test_a_title_of_the_title_list_that_holds_no_title_word_is_a_title_word_itself(self):
        lists = {"Lager": ["Lagerleiter", "Bereichsleiter Kommissionierung", "Standortleiter"]}
        self.assertEqual(self.propose(titles=["Lagerleiter"], title_words=["Lager", "Warehouse"], tracks={"Lager": "The warehouse."},
                                      title_list=lists), 0, self.out)
        self.assertIn("2 titles of the title list held none of the title words: each one is a title word now", self.out)
        self.ok("show")
        self.assertIn("title words (one of these words in the title of an ad is enough): "
                      "Lager, Warehouse, Bereichsleiter Kommissionierung, Standortleiter\n", self.out)
        self.ok("accept")
        words = settings.get("profile.targets.title_words")
        for title in lists["Lager"]:
            self.assertTrue(fetch_ats.on_track(f"{title} (m/w/d)", words, []), title)
        self.assertFalse(fetch_ats.on_track("Bereichsleiter Vertrieb", words, []))  # the whole title, not each of its words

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

    def test_a_removed_title_is_on_no_list_of_the_screen_but_the_list_of_the_unwanted_titles(self):
        gone, data = "Logistikleiter", proposal()
        track = next(iter(data["title_list"]))
        data["title_list"][track] = [*data["title_list"][track], gone, "Logistikleiter Mitte"]
        data["title_words"] = [*data["title_words"], gone]
        data["levels"] = [*data["levels"], {"level": 8, "words": ["Direktor", gone]}, {"level": 9, "words": [gone]}]
        self.assertEqual(self.propose(**data), 0, self.out)
        self.ok("show")
        self.assertIn(f"- 8: Direktor, {gone}\n- 9: {gone}\n", self.out)  # before the user removes it
        self.assertEqual(self.propose(**data, unwanted_titles=[gone]), 0, self.out)
        self.ok("show")
        self.assertIn(f"- 8: Direktor, {gone}\n- 9: {gone}\n", self.out)  # a word of a level stays
        self.assertIn(f"titles that you do not want: {gone}\n", self.out)
        self.assertNotIn(gone, [title for line in self.out.splitlines() if not line.startswith(("- 8", "- 9", "titles that you do not"))
                                for title in re.split("[:,.] |^- |$", line)])
        self.assertIn("Logistikleiter Mitte", self.out)  # another title that holds the removed one
        self.ok("accept")
        self.assertNotIn(gone, [*settings.get("profile.targets.titles"), *settings.get("profile.targets.title_words")])
        self.assertEqual(settings.get("profile.targets.levels"), data["levels"])
        # a title in capitals is a whole word, as in the title filter: "CTO" takes no "Director" away
        self.assertEqual(self.propose(**{**data, "titles": [*data["titles"], "Director"], "title_words": [*data["title_words"], "Director", "CTO"]},
                                      unwanted_titles=["CTO"]), 0, self.out)
        self.ok("show")
        self.assertEqual([line for line in self.out.splitlines() if "CTO" in line], ["titles that you do not want: CTO"])
        self.assertIn("Director", self.out)
        data["title_list"][track] = [gone]  # a direction with no title left is said, not saved as an empty list
        self.assertEqual(self.propose(**data, unwanted_titles=[gone]), 1)
        self.assertIn("title_list", self.out)

    def test_the_senior_level_follows_the_wanted_titles_and_a_removed_title_reaches_the_title_filter(self):
        settings.set("profile.targets.skip_words", ["Praktikum"])  # a word that another work saved
        gone = "Standortleiter Logistik"  # the user removed the title of the highest level from the proposal
        self.assertEqual(self.propose(unwanted_titles=[gone]), 0, self.out)
        self.ok("show")
        self.assertIn(f"titles that you do not want: {gone}\n", self.out)
        self.ok("accept")
        # the list has the levels 0 to 3, and no wanted title is above level 2
        self.assertIn("the senior level: 2, the highest level of a title that you want\n", self.out)
        self.assertEqual(settings.get("profile.targets.senior_level"), 2)
        self.assertEqual(settings.get("profile.targets.unwanted_titles"), [gone])
        self.assertEqual(settings.get("profile.targets.skip_words"), ["Praktikum"])  # a skip word is found in a part of a word too
        self.assertFalse(fetch_ats.on_track(gone + " (m/w/d)", *map(settings.get, (
            "profile.targets.title_words", "profile.targets.skip_words"))))
        # a new accept with another answer: the old title leaves the filter, and the word of the other work stays
        self.assertEqual(self.propose(unwanted_titles=["Leiter Fuhrpark"]), 0, self.out)
        self.ok("accept")
        self.assertEqual(settings.get("profile.targets.unwanted_titles"), ["Leiter Fuhrpark"])
        self.assertTrue(fetch_ats.on_track(gone, *map(settings.get, ("profile.targets.title_words", "profile.targets.skip_words"))))
        self.assertEqual(self.propose(), 0, self.out)
        self.ok("accept")
        self.assertEqual(settings.get("profile.targets.skip_words"), ["Praktikum"])
        self.assertEqual(setup_targets._optional("profile.targets.unwanted_titles"), [])
        # a title that the user wants is not dropped by a title that the user does not want
        self.assertEqual(self.propose(unwanted_titles=["Lagerleiter"]), 1)
        self.assertIn("unwanted_titles", self.out)

    def test_an_unwanted_title_takes_no_wanted_title_away_that_holds_it_as_a_part_of_a_word(self):
        data = proposal()
        track = next(iter(data["title_list"]))
        data["titles"] = ["Lagerleiter", "Lagerleiter Logistik"]
        data["title_words"] = ["Leiter"]
        data["title_list"][track] = ["Lagerleiter Logistik", "Leiter Logistik"]
        self.assertEqual(self.propose(**data, unwanted_titles=["Leiter Logistik", "Leiter"]), 0, self.out)
        self.ok("accept")
        self.assertEqual(self.titles(), data["titles"])
        self.assertEqual(job_flags.load_aliases(settings.path("titles"))[track], ["Lagerleiter Logistik"])
        filters = settings.get("profile.targets.title_words"), setup_targets._optional("profile.targets.skip_words")
        for title in data["titles"]:  # also when the unwanted title was the title word of the wanted one
            self.assertTrue(fetch_ats.on_track(f"{title} (m/w/d)", *filters), title)
        self.assertFalse(fetch_ats.on_track("Leiter Logistik (m/w/d)", *filters))

    def test_a_removed_title_changes_no_number_of_a_level_and_a_near_title_can_be_searched_too(self):
        data = proposal()
        data["levels"] = [*data["levels"], {"level": 4, "words": ["Logistikleiter"]}, {"level": 5, "words": ["Direktor"]}]
        self.fails("no proposal", "remove", "Logistikleiter")
        self.assertEqual(self.propose(**data), 0, self.out)
        self.ok("show")
        near = next(line for line in self.out.splitlines() if line.startswith("near titles that no search by title asks for: "))
        self.assertIn("Schichtleiter Lager", near)
        self.assertNotIn("Teamleiter Lager,", near)  # it is a target title
        self.ok("remove", "Logistikleiter", "teamleiter lager")
        self.assertIn("- 4: Logistikleiter\n- 5: Direktor\n", self.out)  # a word of a level stays
        self.assertIn("titles: Lagerleiter, Leiter Lagerlogistik\n", self.out)
        self.assertIn("titles that you do not want: Logistikleiter, teamleiter lager\n", self.out)
        self.fails("no list of the proposal holds this title: Koch", "remove", "Koch")
        self.fails("no title is left", "remove", "Lagerleiter", "Leiter Lagerlogistik")
        self.ok("search", "Schichtleiter Lager", "Teamleiter Lager", "Disponent")  # a removed title can come back
        self.assertIn("titles: Lagerleiter, Leiter Lagerlogistik, Schichtleiter Lager, Teamleiter Lager, Disponent\n", self.out)
        self.assertNotIn("Schichtleiter Lager", next(line for line in self.out.splitlines() if line.startswith("near titles")))
        self.ok("accept")
        self.assertEqual(settings.get("profile.targets.unwanted_titles"), ["Logistikleiter"])
        self.assertTrue(fetch_ats.on_track("Disponent (m/w/d)", settings.get("profile.targets.title_words"), []))

    def test_a_near_title_of_a_lower_level_than_its_track_is_left_out_and_named(self):
        data = {"titles": ["Capo turno magazzino"], "title_words": ["magazzino", "magazziniere"], "tracks": {"Turno": "Guida di un turno"},
                "levels": [{"level": 0, "words": ["magazziniere", "addetto"]}, {"level": 1, "words": ["capo", "caporeparto"]}],
                "title_list": {"Turno": ["Capo turno magazzino", "Magazzinieri", "Capo magazziniere", "Caporeparto", "Coordinatore magazzino"]}}
        self.assertEqual(self.propose(**data), 0, self.out)
        self.assertIn("they name a lower level than their track: Magazzinieri. ", self.out)
        self.ok("show")
        self.assertIn("asks for: Capo magazziniere, Caporeparto, Coordinatore magazzino. ", self.out)  # with no level word, a title stays
        self.ok("remove", "Magazziniere")  # the word is a title word and a word of a level
        self.assertIn("- 0: magazziniere, addetto\n- 1: capo, caporeparto\n", self.out)
        self.assertIn("asks for: Capo magazziniere, Caporeparto, Coordinatore magazzino. ", self.out)
        self.ok("accept")
        words = settings.get("profile.targets.title_words")
        self.assertTrue(fetch_ats.on_track("Capo magazziniere (m/f)", words, []))
        self.assertFalse(fetch_ats.on_track("Magazziniere magazzino Nord", words, []))

    def test_the_level_of_a_near_title_is_compared_in_its_own_track(self):
        data = {"titles": ["Lagerleiter", "Teamleiter Lager"], "title_words": ["Lager"], "tracks": {"A": "One.", "B": "Two.", "C": "Three.", "D": "Four."},
                "levels": [{"level": 0, "words": ["Helfer"]}, {"level": 1, "words": ["Teamleiter"]}, {"level": 2, "words": ["Lagerleiter"]}],
                "title_list": {"A": ["Lagerleiter", "Teamleiter Umschlag"], "B": ["Teamleiter Lager", "Teamleiter Umschlag"],
                               "C": ["Lagerleiter Nord", "Helfer Lager"], "D": ["Helfer Umschlag"]}}  # C and D repeat no target title
        self.assertEqual(self.propose(**data), 0, self.out)
        self.assertIn("than their track: Teamleiter Umschlag, Helfer Lager. ", self.out)
        self.ok("accept")
        self.assertEqual(job_flags.load_aliases(settings.path("titles")), {
            "A": ["Lagerleiter"], "B": ["Teamleiter Lager", "Teamleiter Umschlag"], "C": ["Lagerleiter Nord"], "D": ["Helfer Umschlag"]})

    def test_a_removal_takes_one_title_and_names_the_similar_titles_that_stay(self):
        data = proposal()
        track = next(iter(data["title_list"]))
        data["title_list"][track] = ["Lagerleiter", "Leiter Logistik", "Leiter Logistik Nord", "Standortleiter Logistik",
                                     "Leitung Logistik", "Logistikleitung", "Disponent"]
        self.assertEqual(self.propose(**data), 0, self.out)
        for args, more in ((("remove", "Leiter Logistik"), {}), (("propose",), {"stdin": json.dumps({**data, "unwanted_titles": ["Leiter Logistik"]})})):
            self.ok(*args, **more)
            lines = self.out.splitlines()
            stay = next(line for line in lines if line.startswith("Similar titles stay"))
            for title in ("Standortleiter Logistik", "Leitung Logistik", "Logistikleitung", "Leiter Logistik Nord"):
                self.assertIn(title, stay)
            self.assertNotIn("Disponent", stay)
        self.ok("accept")
        filters = settings.get("profile.targets.title_words"), []
        self.assertTrue(fetch_ats.on_track("Leiter Logistik Nord (m/w/d)", *filters))
        self.assertFalse(fetch_ats.on_track("Leiter Logistik (m/w/d)", *filters))

    def test_the_form_of_the_proposal_is_printed_with_exit_0(self):
        self.ok()  # the step tells the session to run the tool with no argument
        self.assertIn("The proposal is one JSON object", self.out)
        self.assertEqual(self.run_command("nothing"), 2)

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


class Exclude(Case):
    def test_the_excluded_levels_are_saved_and_said_back_in_one_line(self):
        self.fails("accept", "exclude", "0")
        self.accepted()
        self.ok("exclude", "1,0")
        self.assertEqual(job_levels.excluded_levels(), [0, 1])
        self.assertEqual(self.out, "excluded levels: 0 (Helfer, Fachkraft, Mitarbeiter), 1 (Schichtführer, Schichtleiter, "
                                   "Teamleiter, Gruppenleiter). A job of such a level gets no job card\n")
        self.fails("7", "exclude", "0,7")
        self.assertEqual(job_levels.excluded_levels(), [0, 1])
        self.ok("exclude", "none")
        self.assertEqual((job_levels.excluded_levels(), self.out), ([], "excluded levels: none\n"))

    def test_the_step_is_open_until_the_user_answered_and_a_new_list_of_levels_asks_again(self):
        self.accepted()
        self.fails("the excluded levels", "check")
        self.ok("exclude", "0")
        self.run_command("check")
        self.assertNotIn("the excluded levels", self.out)
        self.accepted()  # the same levels: the answer stays
        self.assertEqual(job_levels.excluded_levels(), [0])
        self.assertEqual(self.propose(levels=[{"level": 0, "words": ["Leiter"]}]), 0, self.out)
        self.ok("accept")
        self.fails("the excluded levels", "check")


class Places(Case):
    def test_the_places_are_said_back_in_one_line(self):
        self.fails("profile.places", "places")
        settings.set("profile.places", "Germany, remote within the EU")
        self.ok("places")
        self.assertEqual(self.out, "places: Germany, remote within the EU. A job that its ad ties to a place outside them gets no "
                                   "job card, and a job that its source lists for another country is not read\n")

    def test_a_town_stands_for_its_neighbours_too(self):
        settings.set("profile.places", "Musterstadt, remote")
        self.ok("places")
        self.assertIn("remote. The towns around a town of yours count too. ", self.out)


class Pay(Case):
    def test_a_pay_is_saved_with_its_currency_and_its_period(self):
        self.ok("pay", "42000", "eur", "year")
        self.assertEqual([settings.get(f"profile.targets.pay_floor.{name}") for name in ("amount", "currency", "period")],
                         [42000, "EUR", "year"])
        self.assertIn("Pay floor: 42000 EUR for each year, before tax", job_scorer.person())
        # the answer shows how a pay for one month is compared, with the count of the region pack
        self.assertIn(f"a pay that an ad states for one month counts {job_scorer.payments_year()} times for one year", self.out)
        self.assertIn("An ad that names its own number of payments counts with that number", self.out)

    def test_the_answer_calls_the_default_count_no_rule_of_the_region(self):
        self.ok("pay", "42000", "EUR", "year")
        self.assertIn("counts 12 times for one year. This is the usual count: no rule of the region gives another one", self.out)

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
        self.ok("exclude", "none")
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
        for command in ("propose", "show", "remove", "search", "accept", "accept --over", "exclude", "places", "pay", "pay skip", "rules", "rules show", "check"):
            self.assertIn(f"python3 scripts/setup_targets.py {command}", self.section())
        for words in ("keep the number of each level", "Each job title of the CV", "Say the line \"Similar titles stay\""):
            self.assertIn(words, self.section())

    def test_the_pay_question_says_the_effect_and_the_step_asks_for_no_token_limit(self):
        text = self.section()
        self.assertIn(setup_targets.PAY_EFFECT, text)
        self.assertIn(job_scorer.PAY_RULE, setup_targets.PAY_EFFECT)  # the scorer and the step use the same words
        self.assertIn("Ask for no token limit", text)
        self.assertIn("for no approval of the scoring rules", text)


if __name__ == "__main__":
    unittest.main()
