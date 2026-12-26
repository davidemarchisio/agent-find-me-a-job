#!/usr/bin/env python3
"""Tests of the check of one application (scripts/verify_application.py).

The tests with a PDF work on a copy of the example person in a temporary folder.

Run: python3 scripts/test_verify_application.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import verify_application as verify  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
APPLICATION = ("applications", "beispiel-logistik-lagerleiter")
SCRIPT = os.path.join(ROOT, "scripts", "verify_application.py")
TOOLS = all(shutil.which(tool) for tool in ("pdflatex", "pdftotext", "pdfinfo"))
COUNTS = {"paragraphs": "2", "words_min": "4", "words_max": "8"}
LETTER = "Dear reader,\n" + verify.START + "\n{}\n" + verify.END + "\nRegards\n"


class TextTest(unittest.TestCase):
    def test_the_text_of_a_tex_file_has_no_comment_and_no_layout_number(self):
        text = verify.plain("\\documentclass[11pt]{article}\n\\setlength{\\parskip}{8pt}\n% 77 words\n"
                            "\\textbf{Team of 25}\\\\[1ex] and 100\\% \\vspace{1.5em} done\n")
        self.assertEqual(verify.NUMBER.findall(text), ["25", "100"])
        self.assertIn("Team of 25", text)

    def test_the_letter_is_counted_between_the_marks(self):
        good = LETTER.format("One two three.\n\n\\vspace{1em}\n\n% a comment\nFour five six.")
        self.assertEqual(verify.check_letter(good, COUNTS), "2 paragraphs, 6 words")
        self.assertEqual(verify.check_letter(good, {}), "2 paragraphs, 6 words")
        self.assertEqual(verify.check_letter(LETTER.format("In 2019 I led 25.\n\nMUSTERLAGER GMBH DE."), COUNTS),
                         "2 paragraphs, 8 words")  # a number is a word, and a line in capital letters is no problem  # a region with no counts
        cases = {"One two three four five six.": "1 paragraphs",
                 "One two.\n\nThree.": "3 words",
                 "One two three four five.\n\nSix seven eight nine.": "9 words",
                 "One two three.\n\nFour five six.\n\nCLOSE PARAGRAPH": "left in the letter: CLOSE PARAGRAPH",
                 "One two three.\n\nFour five six.\n\nSUBJECT": "left in the letter: SUBJECT"}
        for body, problem in cases.items():
            with self.subTest(body=body):
                self.assertIn(problem, " ".join(verify.check_letter(LETTER.format(body), COUNTS)))

    def test_a_letter_with_a_missing_mark_is_not_counted(self):
        for text in ("One two.", verify.START + "\nOne two.", verify.END + "\nOne\n" + verify.START):
            with self.subTest(text=text):
                self.assertIn("marks of the template", verify.check_letter(text, COUNTS)[0])

    def test_a_phrase_matches_as_whole_words_in_any_case_and_over_a_line_end(self):
        phrases = ["ich würde", "No experience in"]
        self.assertEqual(verify.found(phrases, "Gern\nIch   würde\nkommen, with no\nexperience in it."), phrases)
        self.assertEqual(verify.found(phrases, "Dich würden wir, no experience inside."), [])


@unittest.skipUnless(TOOLS, "pdflatex, pdftotext or pdfinfo is not installed")
class ApplicationTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        self.my = os.path.join(self.home, "person")
        shutil.copytree(PERSON, self.my)
        self.folder = os.path.join(self.my, *APPLICATION)
        self.change(("computer.json",), lambda data: data.update(tools={}))  # the programs of this computer

    def change(self, parts, action, kind=json):
        path = os.path.join(self.my, *parts)
        with open(path, encoding="utf-8") as f:
            data = kind.load(f) if kind else f.read()
        data = action(data) or data
        with open(path, "w", encoding="utf-8") as f:
            kind.dump(data, f) if kind else f.write(data)

    def edit(self, name, old, new):
        def action(text):
            self.assertIn(old, text)
            return text.replace(old, new)
        self.change((*APPLICATION, *name.split("/")), action, kind=None)

    def run_check(self):
        """Start the script from a folder that holds nothing. Returns (exit code, lines)."""
        done = subprocess.run([sys.executable, "-B", SCRIPT, self.folder], cwd=self.home, capture_output=True,
                              env={**os.environ, settings.VARIABLE: self.my}, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(done.stderr, "")
        return done.returncode, done.stdout.splitlines()

    def test_the_application_of_the_example_person_passes_each_check(self):
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertEqual(lines, ["passed: files", "passed: compile cv.tex", "passed: paper cv.tex",
                                 "passed: compile cover-letter.tex", "passed: paper cover-letter.tex",
                                 "passed: letter: 4 paragraphs, 210 words", "passed: sections", "passed: avoid_phrases", "passed: gap_phrases",
                                 "passed: offer_phrases", "passed: numbers", "passed: years"])
        with open(os.path.join(self.folder, "cover-letter.tex"), encoding="utf-8") as f:
            self.assertGreater(len(verify.words(verify.letter_text(f.read()))), 199)  # the counts were checked

    def test_a_missing_file_stops_the_check(self):
        os.remove(os.path.join(self.folder, "ad.md"))
        self.assertEqual(self.run_check(), (1, ["FAILED: files: the file is missing: ad.md"]))

    def test_the_counts_come_from_the_region(self):
        self.change(("region", "de", "region.json"),
                    lambda data: data["rules"]["letter_counts"]["values"].update(paragraphs="3", words_max="50"))
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("FAILED: letter: the letter has 4 paragraphs, the region gives 3", lines)
        self.assertTrue(any("the region gives 50 or fewer" in line for line in lines), lines)

    def test_a_phrase_of_the_region_fails_and_an_offer_is_a_question(self):
        self.edit("cover-letter.tex", "Gern zeige ich", "Hiermit bewerbe ich mich. Ich bin umzugsbereit. Gern zeige ich")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("FAILED: avoid_phrases: the phrase is in the letter or the CV: hiermit bewerbe ich mich", lines)
        self.assertIn("CHECK: offer_phrases: good only when the ad asks for it: umzugsbereit", lines)

    def test_a_section_file_that_the_cv_does_not_load_fails(self):
        """A new section file that neither the order of the region nor a line of the CV names is not in the PDF."""
        with open(os.path.join(self.folder, "sections", "profile.tex"), "w", encoding="utf-8") as f:
            f.write("Lagerleiter mit Erfahrung in der Schichtplanung.\n")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        failed = [line for line in lines if line.startswith("FAILED: sections: ")]
        self.assertEqual(len(failed), 1, lines)
        self.assertIn("sections/profile.tex", failed[0])
        self.assertIn("\\input{sections/profile}", failed[0])
        self.edit("cv.tex", "\\cvsections", "% \\input{sections/profile}\n\\cvsections")  # a comment loads nothing
        self.assertEqual(self.run_check()[0], 1)
        self.edit("cv.tex", "% \\input{sections/profile}", "\\input{sections/profile.tex}")
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertIn("passed: sections", lines)

    def test_a_cv_with_no_command_of_the_style_loads_only_the_named_sections(self):
        self.assertEqual(verify.not_loaded("\\input{sections/skills}\n\\input {experience}", ["skills.tex", "experience.tex", "summary.tex"], {}),
                         ["summary.tex"])
        self.assertEqual(verify.not_loaded("\\cvsections", ["skills.tex", "profile.tex"], {}), ["profile.tex"])

    def test_a_phrase_in_a_section_with_no_copy_is_found(self):
        self.change(("sections", "skills.tex"), lambda text: text.replace("Staplerschein,", "Bisher nicht: Staplerschein,"), kind=None)
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("FAILED: gap_phrases: the phrase is in the letter or the CV: bisher nicht", lines)

    def test_a_question_alone_does_not_fail(self):
        self.edit("cover-letter.tex", "Gern zeige ich", "Ich bin umzugsbereit. Gern zeige ich")
        code, lines = self.run_check()
        self.assertEqual((code, [line for line in lines if not line.startswith("passed")]),
                         (0, ["CHECK: offer_phrases: good only when the ad asks for it: umzugsbereit"]))

    def test_a_number_that_no_source_holds_fails(self):
        self.edit("cover-letter.tex", "mit 25 Mitarbeitenden", "mit 40 Mitarbeitenden und 12,5 Prozent weniger Fehlern")
        self.edit("sections/experience.tex", "einer Schicht mit zehn", "einer Schicht mit 18")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         [f"FAILED: numbers: not in the sections, the facts or the ad: {n}" for n in ("12,5", "18", "40")])

    def test_a_removed_employment_is_a_question(self):
        self.edit("sections/experience.tex", "\\hfill 2012 bis 2014", "\\hfill 2014")
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertIn("CHECK: years: a year of the experience is not in the tailored CV: 2012", lines)

    def test_a_document_that_does_not_compile_fails_and_the_other_checks_run(self):
        self.edit("cv.tex", "\\cvsections", "\\nosuchcommand")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertTrue(lines[1].startswith("FAILED: compile cv.tex: LaTeX stopped"), lines)
        self.assertIn("passed: paper cover-letter.tex", lines)
        self.assertIn("passed: numbers", lines)

    def test_a_page_of_another_paper_size_fails(self):
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(os.environ.pop, settings.VARIABLE)
        pdf = os.path.join(self.folder, "cv.pdf")
        self.assertEqual(self.run_check()[0], 0)
        self.assertEqual(verify.check_paper(pdf, "a4"), [])
        self.assertEqual(verify.check_paper(pdf, "letter"), ["a page has not the paper size of the region: letter"])

    def test_a_wrong_call_shows_the_use(self):
        done = subprocess.run([sys.executable, "-B", SCRIPT, os.path.join(self.home, "none")], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout), (2, ""))
        self.assertIn("verify_application.py FOLDER", done.stderr)


if __name__ == "__main__":
    unittest.main()
