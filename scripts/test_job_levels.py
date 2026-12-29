#!/usr/bin/env python3
"""Tests of the title levels: the one list is in the profile, and no shared file holds a second one.

Six places of the search use a title level: the level of a title, the document of the
levels, the duplicate check, the prompt of the sample, the prompt of the title list and
the filter of the higher levels. Each test reads the list of the example person.

Run: python3 scripts/test_job_levels.py
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_levels  # noqa: E402
import settings  # noqa: E402
from test_fixed_values import shared_files  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")


def profile():
    with open(os.path.join(PERSON, "profile.json"), encoding="utf-8") as f:
        return json.load(f)


def fixed_lists(files, words):
    """Each line of a shared file with two or more level words, as "path:line".

    An example and a test file may hold titles of an example person: they are not read.
    """
    word = re.compile(r"(?i)\b(" + "|".join(map(re.escape, words)) + r")\b")
    return [f"{path}:{number}" for path, text in files
            if not path.startswith("examples/") and not os.path.basename(path).startswith("test_")
            for number, line in enumerate(text.splitlines(), 1)
            if len({found.lower() for found in word.findall(line)}) > 1]


class LevelsTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: PERSON})
        patch.start()
        self.addCleanup(patch.stop)
        self.levels = profile()["targets"]["levels"]

    def test_place_1_each_word_of_the_profile_gives_its_level(self):
        for entry in self.levels:
            for word in entry["words"]:
                self.assertEqual(job_levels.level(f"{word} Lager (m/w/d)"), entry["level"], word)
        self.assertEqual(job_levels.level("Kommissionierer"), 0)
        self.assertEqual(job_levels.level(None), 0)

    def test_the_highest_level_wins_and_a_word_is_a_whole_word(self):
        high, low = self.levels[-1], self.levels[1]
        self.assertEqual(job_levels.level(f"{low['words'][0]} und {high['words'][0]}"), high["level"])
        # "Teamleiter" holds the letters of "Leiter", and it is another level
        self.assertEqual(job_levels.level("Teamleiter Lager"), 1)
        self.assertEqual(job_levels.level("LEITER Lagerlogistik"), 2)
        self.assertEqual(job_levels.level("Schichtfuehrer"), 0)
        self.assertEqual(job_levels.level("schichtführer (m/w/d)"), 1)

    def test_place_2_no_shared_file_holds_a_fixed_list_of_title_levels(self):
        words = [word for entry in self.levels for word in entry["words"]]
        files = list(shared_files())
        self.assertIn("scripts/job_levels.py", [path for path, _ in files])
        self.assertEqual(fixed_lists(files, words), [])
        planted = "LIST = ((r'" + words[0] + "', 0), (r'" + words[-1] + "', 3))\n"
        self.assertEqual(fixed_lists([("scripts/planted.py", "\n" + planted)], words), ["scripts/planted.py:2"])
        self.assertEqual(fixed_lists([("examples/person-xx/profile.json", planted)], words), [])
        self.assertEqual(fixed_lists([("scripts/test_planted.py", planted)], words), [])

    def test_place_3_the_duplicate_check_gets_the_level_words_of_a_title(self):
        one, two = self.levels[1]["words"][:2]
        self.assertEqual(job_levels.words(f"{one} Lager"), (job_levels.fold(one),))
        self.assertNotEqual(job_levels.words(f"{one} Lager"), job_levels.words(f"{two} Lager"))
        self.assertEqual(job_levels.words(f"{two} / {one}"), tuple(sorted(map(job_levels.fold, (one, two)))))
        self.assertEqual(job_levels.words("Kommissionierer"), ())

    def test_place_4_a_prompt_gets_the_words_from_a_level_up(self):
        self.assertEqual(job_levels.words_from(2), self.levels[2]["words"] + self.levels[3]["words"])
        self.assertEqual(job_levels.words_from(9), [])

    def test_place_5_the_title_list_gets_the_levels_and_the_languages_of_the_person(self):
        self.assertEqual(job_levels.words_from(job_levels.floor()),
                         [word for entry in self.levels[1:] for word in entry["words"]])
        self.assertEqual(list(settings.get("profile.languages")), list(profile()["languages"]))

    def test_an_excluded_level_is_found_in_a_title_and_a_title_with_no_level_word_is_not_excluded(self):
        self.assertIsNone(job_levels.excluded("Teamleiter Lager"))  # the example person excludes no level
        patch = mock.patch.object(job_levels, "excluded_levels", return_value=[0, 1])
        patch.start()
        self.addCleanup(patch.stop)
        self.assertEqual(job_levels.excluded("Teamleiter Lager (m/w/d)"), "Teamleiter")
        self.assertIsNone(job_levels.excluded("Teamleiter und Head of Lager"))  # the highest level counts
        self.assertIsNone(job_levels.excluded("Kommissionierer"))  # no level word: the level is not known

    def test_place_6_the_filter_of_the_higher_levels_starts_at_the_lowest_target_title(self):
        titles = profile()["targets"]["titles"]
        self.assertEqual(job_levels.floor(), min(job_levels.level(title) for title in titles))
        self.assertEqual(job_levels.floor(), 1)
        self.assertGreaterEqual(job_levels.level(titles[0]), job_levels.floor())

    def test_a_profile_with_no_list_gives_level_0_and_a_bad_list_fails_the_check(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        data = profile()
        del data["targets"]["levels"]
        with open(os.path.join(folder, "profile.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        with mock.patch.dict(os.environ, {settings.VARIABLE: folder}):
            self.assertEqual(job_levels.level("Leiter"), 0)
            self.assertEqual(job_levels.floor(), 0)
            self.assertNotIn("invalid: profile.targets.levels", settings.check())
            for bad in ([{"level": 1}], [{"level": "1", "words": ["a"]}], [{"level": 1, "words": []}],
                        [{"level": 1, "words": ["a"], "more": 1}], [["a"]], [{"level": -1, "words": ["a"]}]):
                data["targets"]["levels"] = bad
                with open(os.path.join(folder, "profile.json"), "w", encoding="utf-8") as f:
                    json.dump(data, f)
                self.assertIn("invalid: profile.targets.levels", settings.check(), bad)
            settings.set("profile.targets.levels", "[]")
            self.assertEqual(job_levels.level("Leiter"), 0)
            settings.set("profile.targets.levels", '[{"level": 2, "words": ["Leiter"]}]')
            self.assertEqual(job_levels.level("Leiter"), 2)
            self.assertNotIn("invalid: profile.targets.levels", settings.check())


if __name__ == "__main__":
    unittest.main()
