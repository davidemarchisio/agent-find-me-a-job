#!/usr/bin/env python3
"""Tests of scripts/setup_scores.py: the score check of setup.

No test opens an address and no test calls a model: the scorer of each test is a function of
the test. Each employer, title and place is invented. Each test points the personal folder at
a temporary folder with a profile written by hand.

Run: python3 scripts/test_setup_scores.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_pass  # noqa: E402
import job_state  # noqa: E402
import settings  # noqa: E402
import setup_check  # noqa: E402
import setup_limited  # noqa: E402
import setup_scores as scores  # noqa: E402

PACK = "north"
PROFILE = {"format": 1, "person": {"country": "DE"}, "targets": {"titles": ["Nurse"]}, "regions": [PACK]}
COMPANIES = ("Alder", "Birch", "Cedar", "Dogwood", "Elm", "Fir", "Ginkgo", "Hazel", "Ivy", "Juniper", "Kapok", "Larch")
TITLES = ("Nurse", "Baker", "Driver", "Welder", "Roofer", "Farmer", "Tailor", "Mason", "Glazier", "Cooper", "Potter", "Miller")


def parts(total):
    """The parts of a score with this sum (40 to 100)."""
    return {"must": 40, "work": min(25, total - 40), "level": max(0, min(15, total - 65)),
            "domain": max(0, min(10, total - 80)), "practical": max(0, total - 90)}


def no_reasons(lines):
    """The lines of a list with no line of reasons and of groups: the first line, one line for each ad, the last line."""
    return [line for line in lines if not line.startswith(("   ", "Group "))]


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.my = folder.name
        with open(os.path.join(self.my, "profile.json"), "w", encoding="utf-8") as f:
            json.dump(PROFILE, f)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        settings.set(f"region.{PACK}.countries", ["DE"])
        settings.set(f"sources.{PACK}.sources", [])
        self.search_runs(True)

    def search_runs(self, value):
        patch = mock.patch.object(setup_limited, "search_runs", lambda pack: value)
        patch.start()
        self.addCleanup(patch.stop)

    def ads(self, count=12):
        """Scored ads in the state of the search: ad n has the score 60 + n."""
        os.makedirs(os.path.dirname(settings.path("database")), exist_ok=True)
        con = job_state.connect(settings.path("database"))
        with con:
            for n in range(count):
                path = os.path.join(self.my, "search", "ad-%d.txt" % n)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("The full text of the ad with the number %d of the test." % n)
                con.execute("insert into jobs (key, company, title, location, status, fit, jd_path) values (?,?,?,?,?,?,?)",
                            ("key-%d" % n, COMPANIES[n], TITLES[n], "Town", "open", 60 + n, path))
        con.close()

    def read_all(self):
        """The session reads each ad of the check before the first list."""
        self.ok("ads")
        for number in range(1, len(self.check()["keys"]) + 1):
            self.ok("ad", str(number))

    def run_command(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = scores.main(list(args))
        self.out = out.getvalue()
        return code

    def ok(self, *args):
        self.assertEqual(self.run_command(*args), 0, self.out)

    def fails(self, text, *args):
        self.assertEqual(self.run_command(*args), 1, self.out)
        self.assertIn(text, self.out)

    def check(self):
        return scores._read()

    def fit(self, key):
        con = job_state.connect(settings.path("database"))
        row = con.execute("select status, fit from jobs where key=?", (key,)).fetchone()
        con.close()
        return tuple(row)


class List(Case):
    def test_the_list_is_the_ten_best_ads_with_the_best_first(self):
        self.ads()
        self.read_all()
        self.ok("list")
        lines = no_reasons(self.out.splitlines())
        self.assertEqual(lines[0], "Round 1 of 2. The ads, the best first:")
        self.assertEqual(lines[1], "1. 71% | Miller | Larch | Town")
        self.assertEqual(lines[10], "10. 62% | Driver | Cedar | Town")
        self.assertEqual(len(lines), 12)
        self.assertEqual(self.check()["shown"], ["key-%d" % n for n in range(11, 1, -1)])

    def test_the_line_of_an_ad_that_no_program_can_open_says_that_the_user_opens_it(self):
        self.ads()
        con = job_state.connect(settings.path("database"))
        with con:
            con.execute("update jobs set urls=? where key='key-11'", (json.dumps(["https://feed.example/go/1"]),))
        con.close()
        self.read_all()
        with mock.patch.object(scores.sources, "load_all",
                               lambda: [{"address": "https://feed.example/api?q={q}", "feed": {"by_hand": True}}]):
            self.ok("list")
        lines = no_reasons(self.out.splitlines())
        self.assertEqual(lines[1], "1. 71% | Miller | Larch | Town | the user opens this ad by hand")
        self.assertEqual(lines[10], "10. 62% | Driver | Cedar | Town")

    def test_the_line_of_an_ad_names_the_site_that_gave_it(self):
        self.ads(2)
        con = job_state.connect(settings.path("database"))
        with con:
            con.execute("update jobs set source='site:Musterjobs' where key='key-1'")
            con.execute("update jobs set source='manual' where key='key-0'")
        con.close()
        self.read_all()
        self.ok("list")
        lines = no_reasons(self.out.splitlines())
        self.assertEqual([line.endswith(" | from Musterjobs") for line in lines[1:3]], [True, False])
        self.assertNotIn("manual", self.out)

    def test_a_reason_that_fits_is_shown_only_with_its_origin_in_the_scoring_rules(self):
        self.ads(2)
        os.makedirs(os.path.dirname(settings.path("scoring-rules")), exist_ok=True)
        with open(settings.path("scoring-rules"), "w", encoding="utf-8") as f:
            f.write("## The person\nCared for the patients of a medical ward.\n")
        old = 'pay: just below your lowest pay (the ad says: "2.800 EUR im Monat")'  # the words of an older version
        reasons = {"flags": ["relocation: Town", old], "gaps": ["No night shifts"],
                   "strengths": ["Ward\ncare [from: cared for the\npatients of a medical ward]",
                                 "Led a ward [from: led a team of ten nurses]", "Kept the records"]}
        con = job_state.connect(settings.path("database"))
        with con:
            con.execute("update jobs set fit_reasons=? where key='key-1'", (json.dumps(reasons),))
            con.execute("update jobs set fit_reasons='no JSON' where key='key-0'")
        con.close()
        self.read_all()
        self.ok("list")
        self.assertEqual(self.out.splitlines()[2:9], [
            "1. 61% | Baker | Birch | Town",
            "   fits: Ward care",  # one time: its origin was tested, and it is not printed
            "   gap: No night shifts", "   flag: relocation: Town", f"   flag: {old}",
            "   not shown: 2 reason(s) of the model with no origin in the scoring rules",
            "2. 60% | Nurse | Alder | Town"])
        self.assertNotIn("Led a ward", self.out)
        self.assertNotIn("Kept the records", self.out)
        os.remove(settings.path("scoring-rules"))  # with no rules no reason has an origin
        self.ok("list")
        self.assertIn("not shown: 3 reason(s)", self.out)

    def test_the_list_prints_the_five_parts_of_a_score(self):
        self.ads(2)
        con = job_state.connect(settings.path("database"))
        with con:
            con.execute("update jobs set p_must=30, p_work=20, p_level=5, p_domain=3, p_practical=3 where key='key-1'")
        con.close()
        self.read_all()
        self.ok("list")
        self.assertEqual(self.out.splitlines()[2:5], [
            "1. 61% | " + " | ".join((TITLES[1], COMPANIES[1], "Town")),
            "   points: the main requirements 30 of 40 (no quote), the daily work 20 of 25 (no quote), the level 5 of 15 (no quote), "
            "the field 3 of 10 (no quote), place and language 3 of 10 (no quote)",
            "2. 60% | " + " | ".join((TITLES[0], COMPANIES[0], "Town"))])

    def test_a_score_below_the_sum_of_its_points_has_one_sentence_with_the_cause(self):
        self.ads(1)
        missing = 'missing specialism: customs work (the ad says: "Sie kennen den Zoll.")'
        for fit, saved, line in (
                (59, {"gaps": [missing, "small"]}, "71 points, but 59% is the most, because the ad requires customs work and your CV does not show it"),
                (59, {"gaps": [missing], "flags": ['travel: more than you take (the ad says: "x")', "place: perhaps outside your places (y)"]},
                 "71 points, but 59% is the most, because the ad requires customs work and your CV does not show it, and because it is "
                 "not sure that the place is one of yours, and because the ad asks for more travel than you take"),
                (35, {"gaps": [scores.job_pass.FAR_GAP, missing]}, "71 points, but 35% is the most, because the core of this job is outside your field"),
                (59, {}, "71 points, but 59% is the most: a rule of the score holds, and its cause is not saved"),
                (71, {"gaps": [missing]}, None)):
            con = job_state.connect(settings.path("database"))
            with con:
                con.execute("update jobs set fit=?, p_must=30, p_work=20, p_level=12, p_domain=4, p_practical=5, fit_reasons=?",
                            (fit, json.dumps(saved)))
                row = con.execute("select * from jobs").fetchone()
            con.close()
            for shown in (scores._line(1, row), scores.in_full(1, row, "")):
                self.assertEqual([part.strip() for part in shown if "is the most" in part], [line] if line else [])

    def test_the_list_marks_a_part_with_no_quote_and_the_full_job_shows_the_quotes(self):
        self.ads(1)
        saved = {"quotes": {"must": "The full text of the ad", "work": "no quote", "level": "from the title only"}}
        con = job_state.connect(settings.path("database"))
        with con:
            con.execute("update jobs set p_must=30, p_work=20, p_level=5, fit_reasons=?", (json.dumps(saved),))
        con.close()
        self.read_all()
        self.assertIn('   must 30, the ad says: "The full text of the ad"\n   work 20: no quote\n   level 5: from the title only', self.out)
        self.ok("list")
        self.assertIn("   points: the main requirements 30 of 40, the daily work 20 of 25 (no quote), the level 5 of 15 (from the title only)",
                      self.out)

    def test_with_no_scored_ad_the_command_names_the_search(self):
        self.fails("run one search first: python3 scripts/job_run.py daily", "ads")
        self.ads(0)
        self.fails("run one search first", "ads")
        self.assertEqual(self.check(), {})

    def kept_none(self):
        """A search that read the sources and kept no ad: one dropped for the place, one for the level, one with no score."""
        self.ads(0)
        con = job_state.connect(settings.path("database"))
        with con:
            con.execute("insert into source_runs values ('2026-01-05T08:00:00', 'feed:a', 1, 3, null)")
            for n, (status, why) in enumerate((("dropped", "place: Arbeitsort Graz | outside the places that the user named"),
                                               ("dropped", "level: Sie kommissionieren | level 0, a level that the user excluded"),
                                               ("score_failed", "the model gave no answer for this ad"))):
                con.execute("insert into jobs (key, company, title, location, status, drop_reason) values (?,?,?,?,?,?)",
                            ("gone-%d" % n, COMPANIES[n], TITLES[n], "Town", status, why))
        con.close()

    def test_a_search_that_kept_no_ad_is_said_in_plain_words_and_saved_as_an_open_point(self):
        settings.set("profile.places", ["Musterstadt"])
        self.kept_none()
        self.ok("ads")
        self.assertIn("I found no job in Musterstadt today: the search read 3 ads and kept none (1 for the place, "
                      "1 for the level, 1 with no score).", self.out)
        self.assertIn("You can widen the places, the lowest pay or the levels", self.out)
        for name in COMPANIES + TITLES:
            self.assertNotIn(name, self.out)
        self.assertEqual(self.check()["state"], scores.NO_AD)
        self.ok("status")
        self.assertIn("open point: the score check is open: the first search kept no job. Widen the places, the lowest "
                      "pay or the levels (/setup targets), then run /setup sources", self.out)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            setup_check.main([])
        self.assertIn("the score check is open: the first search kept no job", out.getvalue())  # the status and the last screen
        self.ok("list")  # the list says the same, and shows no ad
        self.assertIn("I found no job in Musterstadt today", self.out)

    def test_a_check_begins_when_a_later_search_keeps_an_ad(self):
        self.kept_none()
        self.ok("ads")
        self.ads(3)
        self.ok("ads")
        self.assertEqual((self.check()["state"], len(self.check()["keys"])), (scores.READ, 3))

    def test_with_no_search_and_fewer_than_three_jobs_by_hand_the_check_is_open(self):
        self.search_runs(False)
        self.ads()
        self.ok("list", PACK)
        self.assertIn("the score check is open (0 of 3)", self.out)
        self.assertEqual(self.check(), {})

    def test_a_list_that_waits_is_shown_again_with_the_same_ads(self):
        self.ads(3)
        self.read_all()
        self.ok("list")
        first = self.out
        self.ads_more()
        self.ok("list")
        self.assertEqual(self.out, first)

    def ads_more(self):
        con = job_state.connect(settings.path("database"))
        with con:
            con.execute("insert into jobs (key, company, title, status, fit) values ('late', 'Maple', 'Cook', 'open', 99)")
        con.close()


class Calibration(Case):
    def test_the_first_list_waits_until_each_ad_was_read_in_full(self):
        self.ads(3)
        self.fails("read the ads first: python3 scripts/setup_scores.py ads", "list")
        self.ok("ads")
        self.assertIn("1. 62% | Driver | Cedar | Town", self.out)
        self.ok("ad", "1")
        self.assertIn("The full text of the ad with the number 2 of the test.", self.out)
        self.ok("ad", "3")
        self.fails("not read yet: 2", "list")
        self.fails("a number names no ad", "ad", "4")
        self.ok("ad", "2")
        self.ok("list")
        self.assertIn("Round 1 of 2", self.out)

    def test_changed_rules_score_the_ads_again_before_the_first_list_and_use_no_round(self):
        self.ads(3)
        self.ok("ads")
        with self.assertRaises(scores.ScoreError):  # no change of the rules before the ads were read
            scores.again(lambda jds: [{"parts": parts(80)} for _ in jds])
        self.read_all()
        lines = scores.again(lambda jds: [{"parts": parts(80)} for _ in jds])
        self.assertEqual((lines[0], self.check()["rounds"], self.fit("key-0")), ("Round 1 of 2. The ads, the best first:", 0, ("open", 80)))

    def test_two_runs_of_one_ad_land_in_one_group_and_the_screen_says_that_close_scores_are_equal(self):
        self.ads(3)
        found = []
        for total in (81, 92):  # a stand-in of the scorer: the same ad moves by 11 points between two runs
            con = job_state.connect(settings.path("database"))
            with con:
                con.execute("update jobs set status='new', fit=null where key='key-1'")
            job_pass._score(con, lambda jds, total=total: [{"parts": parts(total)} for _ in jds])
            found.append(con.execute("select fit from jobs where key='key-1'").fetchone()[0])
            con.close()
        self.assertEqual((found, scores.groups(sorted(found, reverse=True))), ([81, 92], [1, 1]))
        self.assertEqual(scores.groups([90, 79, 78, 67, 66, None]), [1, 1, 2, 2, 3, None])
        self.read_all()
        self.ok("list")  # 92, 62 and 60
        self.assertEqual([line for line in self.out.splitlines() if line.startswith("Group")],
                         ["Group 1, 92%:", "Group 2, 62% to 60%. These scores are close: read them as equal"])
        self.assertIn("The scores of one group are close: the same ad can move by 11 points between two runs.", self.out)


class Rounds(Case):
    def setUp(self):
        super().setUp()
        self.ads()
        self.read_all()
        self.ok("list")

    def scorer(self, hard=()):
        """A scorer that turns the order round: ad n gets the score 90 - n. An ad of hard is dropped."""
        def score(jds):
            answers = []
            for jd in jds:
                n = int(jd.split("number ")[1].split()[0])
                answers.append({"hard_requirement": {"quote": "The full text of the ad", "why": "the test drops it"}}
                               if n in hard else {"parts": parts(90 - n)})
            return answers
        return score

    def test_the_user_agrees_and_the_check_is_saved(self):
        self.ok("round", "none")
        self.assertIn("the user agrees with the order", self.out)
        self.assertEqual((self.check()["state"], self.check()["rounds"], scores.point()), (scores.AGREED, 0, None))
        self.fails("no list waits for an answer", "round", "none")
        self.ok("status")
        self.assertIn("open point: none", self.out)

    def test_two_rounds_then_the_check_is_saved_with_its_open_point(self):
        self.ok("round", "2,3")
        self.assertIn("python3 scripts/setup_scores.py again", self.out)
        self.assertEqual((self.check()["state"], self.check()["wrong_keys"]), (scores.CHANGE, ["key-10", "key-9"]))
        self.assertEqual(scores.point(), "the score check is not finished: run /setup sources")
        self.fails("change the scoring rules, then run the command again", "list")  # no round 2 with the old scores
        self.assertEqual(self.check()["state"], scores.CHANGE)
        lines = no_reasons(scores.again(self.scorer()))
        self.assertEqual((lines[0], lines[1], lines[10]), ("Round 2 of 2. The ads, the best first:",
                                                           "1. 88% | Driver | Cedar | Town", "10. 79% | Miller | Larch | Town"))
        self.assertEqual(sorted(self.check()["shown"]), sorted(self.check()["keys"]))  # the same ads as in round 1
        self.assertEqual((self.fit("key-2"), self.fit("key-0")), (("open", 88), ("open", 60)))  # an ad of no check keeps its score
        self.ok("round", "4")
        self.assertIn("saved with an open point: ads in the wrong place after 2 rounds: 1. Setup goes on.", self.out)
        self.assertEqual(scores.point(), "the score check has an open point (ads in the wrong place after 2 rounds: 1): "
                                         "run /setup sources")
        self.fails("no list waits for an answer", "round", "1")
        with self.assertRaises(scores.ScoreError):
            scores.again(self.scorer())

    def test_round_two_can_end_with_the_yes_of_the_user(self):
        self.ok("round", "1")
        scores.again(self.scorer())
        self.ok("round", "none")
        self.assertEqual((self.check()["state"], self.check()["rounds"], self.check()["wrong"]), (scores.AGREED, 1, 0))

    def test_an_ad_that_the_new_rules_drop_stays_in_the_list_with_its_reason(self):
        self.ok("round", "1")
        lines = no_reasons(scores.again(self.scorer(hard=(5,))))
        self.assertEqual(len(lines), 12)
        self.assertTrue(lines[10].startswith("10. no score, dropped: "), lines[10])
        self.assertIn("| Farmer | Fir | Town", lines[10])

    def test_an_ad_with_no_answer_of_the_model_in_two_tries_is_shown_as_no_score_with_its_cause(self):
        self.ok("round", "1")
        tries = []

        def silent(jds):  # the model leaves the ad with the number 5 out of each answer
            tries.append(len(jds))
            return [None if "number 5 " in jd else {"parts": parts(90 - int(jd.split("number ")[1].split()[0]))} for jd in jds]
        lines = no_reasons(scores.again(silent))
        self.assertEqual(tries, [10, 1])  # one more try for the one ad
        self.assertEqual(lines[10], "10. no score: the model gave no answer of use for this ad in two tries (the model gave no answer "
                         "for this ad). It has no place in the order. A search does not try again: python3 scripts/job_rescore.py does"
                         " | Farmer | Fir | Town")

    def test_a_model_that_gives_no_score_leaves_the_check_waiting_for_the_next_try(self):
        self.ok("round", "1")

        def dead(jds):
            raise OSError("no answer")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(scores.ScoreError):
            scores.again(dead)
        self.assertEqual((self.check()["state"], self.fit("key-11")), (scores.CHANGE, ("new", None)))
        lines = no_reasons(scores.again(self.scorer()))  # the second try scores the ads that wait
        self.assertEqual((lines[0], lines[1]), ("Round 2 of 2. The ads, the best first:", "1. 88% | Driver | Cedar | Town"))

    def test_a_number_of_no_ad_and_a_wrong_form_change_nothing(self):
        before = self.check()
        self.fails("a number names no ad of the list", "round", "11")
        self.fails("a number names no ad of the list", "round", "0")
        self.assertEqual(self.run_command("round", "two"), 2)
        self.assertEqual(self.check(), before)

    def test_the_ads_are_scored_again_only_after_round_one_named_an_ad(self):
        with self.assertRaises(scores.ScoreError):
            scores.again(self.scorer())
        self.assertEqual(self.fit("key-11"), ("open", 71))

    def test_a_new_check_begins_after_a_saved_one(self):
        self.ok("round", "none")
        self.fails("read the ads first", "list")
        self.read_all()
        self.ok("list")
        self.assertEqual((self.check()["state"], self.check()["rounds"]), (scores.WAITS, 0))

    def test_the_check_of_setup_names_the_open_point_with_counts_only(self):
        self.ok("round", "1")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            setup_check.main([])
        self.assertIn("the score check is not finished: run /setup sources", out.getvalue())
        for name in COMPANIES + TITLES:
            self.assertNotIn(name, out.getvalue())


if __name__ == "__main__":
    unittest.main()
