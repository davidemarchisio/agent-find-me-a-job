#!/usr/bin/env python3
"""Tests of the language of an ad: the word lists are data of the packs, and no name is in code.

Run: python3 scripts/test_job_language.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_language  # noqa: E402
import settings  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
PACK = "de"
WORDS = f"region.{PACK}.{job_language.FIELD}"  # the key of the lists of the pack
ADS = {
    "German": "Wir suchen eine Leitung für unser Lager. Sie führen ein Team mit zwölf Personen und "
              "sind für den Wareneingang und die Inventur zuständig.",
    "English": "We are looking for a warehouse manager. You will lead a team of twelve and you are "
               "responsible for the goods that arrive and for the stock count.",
    "Portuguese": "Procuramos um contador para a nossa equipe. Você será responsável pelo fechamento "
                  "mensal e pela conciliação das contas, com o apoio de uma equipe que não para de crescer.",
}


class LanguageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: PERSON})
        patch.start()
        self.addCleanup(patch.stop)

    def test_each_ad_is_named_by_its_language(self):
        for name, text in ADS.items():
            self.assertEqual(job_language.language({}, text, PACK), name)

    def test_the_language_of_the_lead_wins_when_the_lists_know_it(self):
        self.assertEqual(job_language.language({"language": "Portuguese"}, ADS["German"], PACK), "Portuguese")
        self.assertEqual(job_language.language({"language": "no such language"}, ADS["German"], PACK), "German")

    def test_a_text_with_no_known_word_gets_the_first_language_of_the_lists(self):
        first = next(iter(job_language.lists(PACK)))
        self.assertEqual(job_language.language({}, "", PACK), first)
        self.assertEqual(job_language.language({}, None, PACK), first)
        self.assertEqual(job_language.language({}, "12345 qqq zzz", PACK), first)

    def test_the_shipped_lists_hold_three_languages_and_no_name_is_in_the_code(self):
        self.assertEqual(sorted(job_language.lists(PACK)), ["English", "German", "Portuguese"])
        with open(os.path.join(ROOT, "scripts", "job_language.py"), encoding="utf-8") as f:
            code = f.read()
        for name in (*job_language.lists(PACK), *settings.get("profile.languages")):
            self.assertNotIn(name.lower(), code.lower())

    def test_the_lists_of_a_pack_replace_the_shipped_lists(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        shutil.copytree(os.path.join(PERSON, "region"), os.path.join(folder, "region"))
        shutil.copy(os.path.join(PERSON, "profile.json"), folder)
        with mock.patch.dict(os.environ, {settings.VARIABLE: folder}):
            settings.set(WORDS + ".Testisch", "blip blop blup")
            self.assertEqual(list(job_language.lists(PACK)), ["Testisch"])
            self.assertEqual(job_language.language({}, "Blip blop for the team and for you", PACK), "Testisch")
            self.assertNotIn("invalid: " + WORDS, settings.check())
            with open(settings.path("region", PACK), encoding="utf-8") as f:
                pack = json.load(f)
            pack["language_words"] = {"Testisch": ["blip", "blop"]}
            with open(settings.path("region", PACK), "w", encoding="utf-8") as f:
                json.dump(pack, f)
            self.assertIn("invalid: " + WORDS, settings.check())
            pack["language_words"] = {}  # an empty field is no field
            with open(settings.path("region", PACK), "w", encoding="utf-8") as f:
                json.dump(pack, f)
            self.assertEqual(job_language.language({}, ADS["Portuguese"], PACK), "Portuguese")

    def test_the_task_title_accepts_the_languages_of_the_profile_and_of_the_lists(self):
        names = job_language.names(PACK)
        for name in (*settings.get("profile.languages"), *ADS):
            self.assertIn(name, names)
        self.assertEqual(len(names), len(set(names)))


if __name__ == "__main__":
    unittest.main()
