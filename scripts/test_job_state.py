#!/usr/bin/env python3
"""Tests of scripts/job_state.py: the text fold, the key of a job, the database and its copies.

Each employer, title and place is invented. The fold keeps each letter and digit of
the Latin script: seven languages in Latin letters are tested. Text in another script
is not compared in this version: the six tests of the class OtherScripts show the
limit and are marked as known failures. They pass when a later version repairs it.

Run: python3 scripts/test_job_state.py
"""
import datetime
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_state  # noqa: E402
import settings  # noqa: E402

# For each language: titles and the text that the fold must give.
LATIN = {
    "German": [("Straßenbauer für Brücken", "strassenbauer fur brucken"),
               ("Geschäftsführer Großküche", "geschaftsfuhrer grosskuche")],
    "Portuguese": [("Técnico de Manutenção", "tecnico de manutencao"),
                   ("Auxiliar de Escritório Sênior", "auxiliar de escritorio senior")],
    "Polish": [("Główny Księgowy", "glowny ksiegowy"),
               ("Specjalista ds. Sprzedaży w Łodzi", "specjalista ds sprzedazy w lodzi")],
    "Turkish": [("Satış Müdürü", "satis muduru"),
                ("İnşaat Mühendisi", "insaat muhendisi"),
                ("IŞIK TEKNİSYENİ", "isik teknisyeni")],
    "Norwegian": [("Kjøkkensjef", "kjokkensjef"),
                  ("Sjåfør til Tromsø", "sjafor til tromso")],
    "Icelandic": [("Þjónustufulltrúi", "thjonustufulltrui"),
                  ("Hjúkrunarfræðingur", "hjukrunarfraedingur")],
    "Croatian": [("Voditelj skladišta", "voditelj skladista"),
                 ("Računovođa", "racunovoda")],
}
# For each script: two titles that are not the same job.
OTHER = {
    "Japanese": ("倉庫管理者", "経理担当者"),
    "Greek": ("Υπεύθυνος Αποθήκης", "Λογιστής"),
    "Arabic": ("مدير مستودع", "محاسب"),
    "Russian": ("Начальник склада", "Бухгалтер"),
    "Chinese": ("仓库主管", "会计"),
    "Korean": ("창고 관리자", "회계 담당자"),
}
EMPLOYER = "Musterlager"


class LatinFold(unittest.TestCase):
    def check(self, language):
        for title, folded in LATIN[language]:
            with self.subTest(title=title):
                self.assertEqual(job_state._fold(title), folded)
                # no word is split and none is lost
                self.assertEqual(len(folded.split()), len(title.replace(".", "").split()))
                # capital and small letters give one key
                self.assertEqual(job_state.dedup_key(EMPLOYER, title.upper(), "Musterstadt"),
                                 job_state.dedup_key(EMPLOYER, title.lower(), "Musterstadt"))

    def test_german(self):
        self.check("German")

    def test_portuguese(self):
        self.check("Portuguese")

    def test_polish(self):
        self.check("Polish")

    def test_turkish(self):
        self.check("Turkish")

    def test_norwegian(self):
        self.check("Norwegian")

    def test_icelandic(self):
        self.check("Icelandic")

    def test_croatian(self):
        self.check("Croatian")

    def test_a_latin_letter_that_the_table_does_not_hold_stays(self):
        self.assertEqual(job_state._fold("Baş Mühəndis"), "bas muhəndis")

    def test_a_ligature_and_a_letter_with_a_stroke_and_an_accent(self):
        self.assertEqual(job_state._fold("Chef d'Œuvre Ǿ 2"), "chef d oeuvre o 2")

    def test_marks_and_empty_text(self):
        self.assertEqual(job_state._fold("  Lager-/Versandleiter:in (50%)  "), "lager versandleiter in 50")
        self.assertEqual(job_state._fold(None), "")


class OtherScripts(unittest.TestCase):
    """The limit of this version: two different titles in another script get one key."""

    def check(self, script):
        first, second = OTHER[script]
        self.assertNotEqual(job_state.dedup_key(EMPLOYER, first, "Musterstadt"),
                            job_state.dedup_key(EMPLOYER, second, "Musterstadt"))

    @unittest.expectedFailure
    def test_japanese(self):
        self.check("Japanese")

    @unittest.expectedFailure
    def test_greek(self):
        self.check("Greek")

    @unittest.expectedFailure
    def test_arabic(self):
        self.check("Arabic")

    @unittest.expectedFailure
    def test_russian(self):
        self.check("Russian")

    @unittest.expectedFailure
    def test_chinese(self):
        self.check("Chinese")

    @unittest.expectedFailure
    def test_korean(self):
        self.check("Korean")


class Key(unittest.TestCase):
    def test_the_legal_form_and_the_gender_mark_are_not_in_the_key(self):
        self.assertEqual(job_state.dedup_key("Musterlager GmbH", "Lagerleiter (m/w/d)", "Musterstadt, Hessen"),
                         "musterlager|lagerleiter|musterstadt")
        self.assertEqual(job_state.dedup_key("Musterlager", "Lagerleiter (all genders)", "Musterstadt"),
                         "musterlager|lagerleiter|musterstadt")

    def test_a_missing_place_is_its_own_value(self):
        self.assertEqual(job_state.dedup_key(EMPLOYER, "Lagerleiter", None), "musterlager|lagerleiter|-")
        self.assertNotEqual(job_state.dedup_key(EMPLOYER, "Lagerleiter", None),
                            job_state.dedup_key(EMPLOYER, "Lagerleiter", "Musterstadt"))

    def test_two_names_of_one_city_give_one_key(self):
        # the spellings of a city are data of a pack: here the pack of the example person
        with mock.patch.dict(os.environ, {settings.VARIABLE: os.path.join(ROOT, "examples", "person-de")}):
            names = job_state.pack_words("city_names")
            self.assertTrue(names)
            for other, name in names.items():
                self.assertEqual(job_state.dedup_key(EMPLOYER, "Lagerleiter", other),
                                 job_state.dedup_key(EMPLOYER, "Lagerleiter", name))

    def test_a_pack_adds_its_words_to_the_shipped_words(self):
        form, tag = "ltda", "h"  # a legal form and a gender tag of another country
        self.assertEqual(job_state.dedup_key(f"Musterlager {form}", "Lagerleiter (m/h)", None), f"musterlager {form}|lagerleiter m h|-")
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        os.makedirs(os.path.join(folder, "region", "br"))
        for name, data in (("profile.json", {"regions": ["br"]}),
                           (os.path.join("region", "br", "region.json"),
                            {"countries": ["BR"], "company_forms": [form], "gender_tags": [tag]})):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                json.dump({"format": settings.FORMAT, **data}, f)
        with mock.patch.dict(os.environ, {settings.VARIABLE: folder}):
            self.assertEqual(job_state.dedup_key(f"Musterlager {form}", "Lagerleiter (m/h)", None), "musterlager|lagerleiter|-")
            self.assertEqual(job_state.dedup_key("Musterlager GmbH", "Lagerleiter (m/w/d)", None), "musterlager|lagerleiter|-")


class Database(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = os.path.join(self.folder.name, "jobs.db")

    def add(self, key):
        con = job_state.connect(self.path)
        with con:
            con.execute("insert into jobs (key, urls, status) values (?, ?, ?)",
                        (key, '["https://musterlager.example/1"]', "new"))
        con.close()

    def test_a_new_file_gets_the_tables_and_the_version(self):
        con = job_state.connect(self.path)
        self.addCleanup(con.close)
        tables = {row["name"] for row in con.execute("select name from sqlite_master where type='table'")}
        self.assertEqual(tables, {"jobs", "source_runs", "found", "same_role", "swept"})
        self.assertEqual(con.execute("pragma user_version").fetchone()[0], job_state.VERSION)

    def test_a_row_is_read_by_name_and_its_addresses_as_a_list(self):
        self.add("a|b|c")
        con = job_state.connect(self.path)
        self.addCleanup(con.close)
        row = con.execute("select * from jobs").fetchone()
        self.assertEqual((row["key"], row["status"], row["low_competition"]), ("a|b|c", "new", 0))
        self.assertEqual(job_state.urls(row), ["https://musterlager.example/1"])

    def test_an_old_file_with_no_source_column_gets_it(self):
        old = sqlite3.connect(self.path)
        old.execute("create table jobs (key text primary key not null, urls text not null default '[]',"
                    " status text not null)")
        old.commit()
        old.close()
        con = job_state.connect(self.path)
        self.addCleanup(con.close)
        self.assertLessEqual({"source", "open_check"}, {row["name"] for row in con.execute("pragma table_info(jobs)")})

    def test_a_copy_holds_the_rows_and_only_the_newest_copies_stay(self):
        self.add("a|b|c")
        copies = os.path.join(self.folder.name, "copies")
        start = datetime.datetime(2001, 2, 3, 4, 5, 6)
        made = [job_state.backup(self.path, copies, start + datetime.timedelta(days=day), keep=2) for day in range(3)]
        self.assertEqual(sorted(os.listdir(copies)), ["jobs-20010204-040506.db", "jobs-20010205-040506.db"])
        self.assertEqual(os.path.basename(str(made[0])), "jobs-20010203-040506.db")
        con = sqlite3.connect(str(made[2]))
        self.addCleanup(con.close)
        self.assertEqual(con.execute("select key from jobs").fetchall(), [("a|b|c",)])

    def test_no_file_gives_no_copy(self):
        self.assertIsNone(job_state.backup(self.path, os.path.join(self.folder.name, "copies"), datetime.datetime.now()))
        self.assertFalse(os.path.exists(os.path.join(self.folder.name, "copies")))


if __name__ == "__main__":
    unittest.main()
