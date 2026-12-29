#!/usr/bin/env python3
"""Tests of the other sources of the career (scripts/career_sources.py).

Each test works in a copy of the example person. No test makes a request: a link is read by a stand-in.
Each fact of a test is invented.
Run: python3 scripts/test_career_sources.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import career_sources  # noqa: E402
import settings  # noqa: E402
import setup_cv  # noqa: E402

LINK = "https://blog.example/lager"
NEW = "Vortrag über Lagerplanung auf einer Fachtagung, 2021"
OLD = "Lagerleiter at Musterlager GmbH since 2019"  # a fact of the CV of the example person


def read_text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class Case(unittest.TestCase):
    def setUp(self):
        self.my = os.path.join(tempfile.mkdtemp(), "my")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.my))
        shutil.copytree(os.path.join(ROOT, "examples", "person-de"), self.my)
        old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if old is None
                        else os.environ.__setitem__(settings.VARIABLE, old))

    def run_main(self, *args, given=None):
        out = io.StringIO()
        old = sys.stdin
        sys.stdin = io.StringIO(json.dumps(given) if given is not None else "")
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = career_sources.main(list(args))
        finally:
            sys.stdin = old
        self.out = out.getvalue()
        return code

    def source_file(self, text, name="profile-export.txt"):
        place = os.path.join(self.my, "documents", name)
        with open(place, "w", encoding="utf-8") as f:
            f.write(text)
        return place

    def facts_file(self):
        with open(settings.path("facts"), encoding="utf-8") as f:
            return f.read()


class SourcesTest(Case):
    def test_a_source_file_with_a_new_fact_counts_only_after_the_one_answer_and_has_its_origin(self):
        place = self.source_file(f"Profil\n{NEW}\n")
        self.assertEqual(self.run_main("add", "linkedin", place), 0)
        self.assertEqual(self.run_main("read", "1"), 0)
        self.assertIn(NEW, self.out)  # a pasted profile text is read
        self.assertEqual(self.run_main("facts", "1", given=[{"use": "portfolio", "text": NEW, "link": LINK}]), 0)
        self.assertIn("not counted yet: 1 new facts, 0 questions", self.out)
        self.assertNotIn(NEW, self.facts_file())  # it does not count before the answer of the user
        self.run_main("new")
        self.assertIn(f"  1. [portfolio] {NEW} ({LINK}). From: source: linkedin, `profile-export.txt`", self.out)
        self.assertEqual(self.out.count("?"), 1)  # one list, one answer
        self.assertEqual(self.run_main("confirm"), 0)
        self.assertEqual(self.run_main("drop", "1"), 1)  # a confirmed fact is in the facts file: it is not dropped here
        self.assertIn(f"| {NEW} ({LINK}) | source: linkedin, `profile-export.txt` |\n", self.facts_file())
        self.assertIn(OLD, self.facts_file())  # the facts of the CV stay
        # A later write of the CV step keeps the row: its origin is the one of another work.
        self.assertIn(NEW, setup_cv._facts_text([(OLD, setup_cv.FROM_CV)]))
        # The list is saved in the personal folder: the portfolio and the positioning skill read it.
        self.run_main("list")
        self.assertIn(f"1. linkedin: {place} (read)", self.out)
        self.assertIn(f"portfolio: {NEW} ({LINK})", self.out)
        self.assertTrue(os.path.isfile(os.path.join(self.my, "career-sources.json")))

    def test_an_export_file_of_a_network_is_read(self):
        place = os.path.join(self.my, "documents", "export.zip")
        with zipfile.ZipFile(place, "w") as pack:
            pack.writestr("Positions.csv", f"Title,Started\n{NEW},2021\n")
            pack.writestr("photo.bin", b"\x00\x01")
        self.run_main("add", "linkedin", place)
        self.assertEqual(self.run_main("read", "1"), 0)
        self.assertIn(NEW, self.out)
        self.assertNotIn("photo.bin", self.out)
        # A DOCX file is a zip file too: it is read as a document, not as an export.
        letter = os.path.join(self.my, "documents", "reference.docx")
        with zipfile.ZipFile(letter, "w") as pack:
            pack.writestr("word/document.xml", f"<w:document><w:t>{NEW}</w:t></w:document>")
        self.run_main("add", "reference", letter)
        self.assertEqual(self.run_main("read", "2"), 0, self.out)
        self.assertIn(NEW, self.out)

    def test_a_fact_that_contradicts_the_cv_is_one_question_and_no_command_chooses_it(self):
        self.run_main("add", "cv", self.source_file("ein älterer Lebenslauf", "old-cv.txt"))
        other = "Lagerleiter at Musterlager GmbH since 2018"
        self.run_main("facts", "1", given=[{"use": "cv", "text": other, "conflict": OLD}, {"use": "cv", "text": NEW}])
        self.assertIn("1 new facts, 1 questions", self.out)
        self.run_main("new")
        self.assertIn(f"Question 1: fact 1. Your CV says: {OLD}. The source (cv) says: {other}. Which one is correct? (CV / source)",
                      self.out)
        self.assertEqual(self.run_main("confirm"), 0)  # the one answer for the list does not answer the question
        self.assertIn(NEW, self.facts_file())
        self.assertNotIn(other, self.facts_file())
        self.assertEqual(self.run_main("confirm", "1"), 1)
        self.assertIn("is a question for the user", self.out)
        self.assertEqual(self.run_main("choose", "1", "source"), 0)
        self.assertIn(f"| {other} | source: cv, `old-cv.txt`, chosen by the person |", self.facts_file())
        self.assertIn("Change that line of the CV with the user", self.out)

    def test_the_cv_can_be_the_correct_one(self):
        self.run_main("add", "cv", self.source_file("ein älterer Lebenslauf", "old-cv.txt"))
        self.run_main("facts", "1", given=[{"use": "cv", "text": "since 2018", "conflict": OLD}])
        self.assertEqual(self.run_main("choose", "1", "cv"), 0)
        self.assertNotIn("since 2018", self.facts_file())
        self.run_main("new")
        self.assertNotIn("Question", self.out)

    def test_a_source_that_is_refused_is_named_with_its_cause_and_the_one_step_and_setup_goes_on(self):
        self.run_main("add", "linkedin", "https://network.example/in/someone")

        def refused(url):
            raise PermissionError("forbidden")
        with self.assertRaises(career_sources.CareerError) as error:
            career_sources.read("1", link=refused)
        for words in ("source 1 (linkedin) is not read: PermissionError", "export it to a file, or paste its text",
                      "No login and no other tool is used", "Setup goes on"):
            self.assertIn(words, str(error.exception))
        self.run_main("list")
        self.assertIn("(not read: PermissionError)", self.out)
        # The user gives the export file: the same reading and the same confirmation.
        self.run_main("add", "linkedin", self.source_file(NEW))
        self.assertEqual(self.run_main("read", "2"), 0)

    def test_a_link_is_read_only_with_the_page_reader_of_a_link(self):
        self.run_main("add", "blog", LINK)
        asked = []

        def page(address):
            asked.append(address)
            return NEW
        self.assertEqual((career_sources.read("1", link=page), asked), (NEW, [LINK]))
        text = read_text("scripts", "career_sources.py")
        self.assertIn("setup_limited.read_link", text)
        for word in ("urllib", "requests", "cookie", "subprocess"):
            self.assertNotIn(word, text.split('"""', 2)[2])

    def test_wrong_input_is_refused(self):
        self.assertEqual(self.run_main("add", "Blog", LINK), 1)
        self.assertEqual(self.run_main("add", "blog", "no-such-file-of-the-test"), 1)
        self.run_main("add", "blog", LINK)
        for given in ({"use": "cv"}, [{"use": "letter", "text": "a"}], [{"use": "cv", "text": "a", "more": "b"}], [{"use": "cv", "text": " "}]):
            self.assertEqual(self.run_main("facts", "1", given=given), 1)
        self.assertEqual(self.run_main("read", "7"), 1)
        self.assertEqual(self.run_main("more"), 2)


class TextsTest(unittest.TestCase):
    def test_the_cv_step_asks_the_one_question_also_for_a_user_with_no_cv_file(self):
        text = read_text(".claude", "setup-text.md")
        step = text[text.index("## /setup cv"):text.index("## /setup region")]
        ask = ('"Do you have other sources that show your work? For example LinkedIn, GitHub, a blog, articles, talks, '
               'a website. Give a link or a file for each, or answer \'no\'."')
        self.assertIn(ask, step)
        part = step[step.index("### Other sources of the career"):]
        for words in ("python3 scripts/career_sources.py add", "python3 scripts/career_sources.py read",
                      "python3 scripts/career_sources.py facts", "python3 scripts/career_sources.py new",
                      "python3 scripts/career_sources.py confirm", "python3 scripts/career_sources.py choose",
                      "python3 scripts/setup_cv.py line", "after one yes", "Add no fact that the source does not say"):
            self.assertIn(words, part)
        interview = step[step.index("### The interview"):step.index("### A short CV is normal")]
        self.assertIn("Other sources of the career", interview)

    def test_the_portfolio_and_the_positioning_skill_read_the_list_and_the_docs_name_the_later_command(self):
        text = read_text(".claude", "setup-text.md")
        self.assertIn("python3 scripts/career_sources.py list", text[text.index("## /setup portfolio"):])
        self.assertIn("python3 scripts/career_sources.py list", read_text(".claude", "skills", "positioning", "SKILL.md"))
        self.assertIn("python3 scripts/career_sources.py add", read_text("docs", "daily-use.md"))
        self.assertIn("scripts/career_sources.py", read_text("docs", "reference.md"))


if __name__ == "__main__":
    unittest.main()
