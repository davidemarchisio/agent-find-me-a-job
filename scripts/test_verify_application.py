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
from unittest import mock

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

    def run_check(self, *options):
        """Start the script from a folder that holds nothing. Returns (exit code, lines)."""
        done = subprocess.run([sys.executable, "-B", SCRIPT, self.folder, *options], cwd=self.home, capture_output=True,
                              env={**os.environ, settings.VARIABLE: self.my}, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(done.stderr, "")
        return done.returncode, done.stdout.splitlines()

    def test_the_application_of_the_example_person_passes_each_check(self):
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertEqual(lines, ["passed: files", "passed: compile cv.tex", "passed: paper cv.tex",
                                 "passed: compile cover-letter.tex", "passed: paper cover-letter.tex", "passed: language", "passed: style",
                                 "passed: letter: 4 paragraphs, 212 words", "passed: fit", "passed: first words",
                                 "passed: tagline: the default line of the profile", "passed: headline", "passed: sections",
                                 "passed: tailored sections", "passed: percent", "passed: forbidden words",
                                 "passed: own words", "passed: linking words", "passed: move", "passed: avoid_phrases", "passed: gap_phrases",
                                 "passed: skills", "passed: offer_phrases", "passed: numbers", "passed: employments",
                                 "passed: wording: 2 of 10 line(s) of the tailored experience are a line of the master, word for word or with one changed word",
                                 "passed: origins: 10 line(s) of the tailored experience, each with its fact in lines.md or "
                                 "word for word from the master",
                                 "passed: years", "passed: items", "passed: main results"])
        with open(os.path.join(self.folder, "cover-letter.tex"), encoding="utf-8") as f:
            self.assertGreater(len(verify.words(verify.letter_text(f.read()))), 199)  # the counts were checked

    def test_an_application_with_its_own_line_below_the_name_passes_and_the_line_is_a_question(self):
        own = "\\cvtagline{Lagerleitung \\& Schichtplanung}\n\\cvheader"
        self.edit("cv.tex", "\\cvheader", own)
        code, lines = self.run_check()
        self.assertEqual(code, 1)  # the letter still shows the line of the profile
        self.assertEqual([line for line in lines if not line.startswith("passed")],
                         ["FAILED: tagline: the CV and the letter show different lines below the name: write the same line "
                          "with \\cvtagline in both files, or in none of them"])
        self.edit("cover-letter.tex", "\\cvheader", "\\cvtagline{Lagerleitung  \\&\n  Schichtplanung}\n\\cvheader")
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertEqual([line for line in lines if not line.startswith("passed")],
                         ["CHECK: tagline: the application has its own line below the name: good only when each role and "
                          "each title in it is a fact of the user"])
        for name in ("cv.pdf", "cover-letter.pdf"):
            shown = subprocess.run(["pdftotext", os.path.join(self.folder, name), "-"], capture_output=True, text=True).stdout
            self.assertIn("Lagerleitung & Schichtplanung", shown, name)
        # a number of the line is checked as each other number of the documents
        self.edit("cv.tex", own, "\\cvtagline{Lagerleitung, 77 Mitarbeitende}\n\\cvheader")
        self.edit("cover-letter.tex", "\\cvtagline{Lagerleitung  \\&\n  Schichtplanung}", "\\cvtagline{Lagerleitung, 77 Mitarbeitende}")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("FAILED: numbers: not in the sections, the facts or the ad: 77", lines)

    def test_a_document_with_the_date_and_the_hyphenation_of_another_language_than_its_text_fails(self):
        self.change(("region", "de", "region.json"), lambda data: data.update(latex_language="english"))
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        failed = [line for line in lines if line.startswith("FAILED")]
        self.assertEqual([line.split(":")[1].strip() for line in failed], ["language", "language"], lines)
        self.assertIn("cv.tex", failed[0])
        self.assertIn("\\newcommand{\\documentlanguage}{ngerman}", failed[1])
        for name in ("cv.tex", "cover-letter.tex"):  # the line of one document wins over the region
            self.edit(name, "\\documentclass[11pt]{article}\n",
                      "\\documentclass[11pt]{article}\n%\\newcommand{\\documentlanguage}{english}\n"
                      "\\newcommand{\\documentlanguage}{german}\n")  # an older name of the same language
        self.assertIn("passed: language", self.run_check()[1])

    def test_a_cv_with_no_place_for_the_last_line_that_the_region_asks_for_fails(self):
        self.change(("region", "de", "region.json"), lambda data: data.update(cv_closing_line={"ngerman": "Einwilligung."}))
        self.assertTrue(any(line.startswith("FAILED: last line: ") for line in self.run_check()[1]))
        self.edit("cv.tex", "\\end{document}", "\\csname cvclosing\\endcsname\n\\end{document}")
        self.assertIn("passed: last line", self.run_check()[1])

    def test_a_language_that_the_word_lists_do_not_know_is_a_question(self):
        mark, text = verify.check_language({"cover-letter.tex": ("", "Zażółć gęślą jaźń i pójdź tam.")}, "de")[0]
        self.assertEqual(mark, "CHECK")
        self.assertIn("cover-letter.tex", text)

    def test_the_line_below_the_name_is_read_from_the_command_and_not_from_a_comment(self):
        self.assertIsNone(verify.own_line("% \\cvtagline{A}\n\\cvheader\n"))
        self.assertEqual(verify.own_line("\\cvtagline{A}\n\\cvtagline {B \\textbf{C}}\n\\cvheader\n"), "B \\textbf{C}")
        self.assertEqual(verify.check_tagline("\\cvtagline{}", "\\cvheader")[0], "FAILED")
        self.assertEqual(verify.check_tagline("\\cvheader", "\\cvheader")[0], "passed")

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

    def test_the_check_runs_on_a_pack_that_the_region_builder_made(self):
        import setup_region as builder
        page = "http://service-one/apply", "http://school-one/career"
        self.change(("profile.json",), lambda data: data["person"].update(country="AT") or data.update(regions=["at"]))
        with mock.patch.dict(os.environ, {settings.VARIABLE: self.my}):
            self.assertEqual(builder.pack(), {"pack": "at", "kind": "new"})
            builder.start("at", "AT")
            check = lambda url, *more: (200, "The advice of the page.")  # noqa: E731
            check.read = lambda url, *more: "The advice of the page."
            for address in page:
                builder.fetch("at", address, check=check)
            rule = {"rule": "A letter has 4 to 6 paragraphs.", "links": list(page)}
            with self.assertRaisesRegex(builder.SetupError, "the value paragraphs is one whole number"):
                builder.rule("at", "letter_counts", {**rule, "values": {"paragraphs": "4-6"}})
            with self.assertRaisesRegex(builder.SetupError, "needs the value paragraphs"):  # a rule of a count that the letter ignores
                builder.rule("at", "letter_counts", {**rule, "values": {"words_min": "150", "words_max": "300"}})
            builder.rule("at", "letter_counts", {**rule, "values": {"paragraphs": "4", "words_min": "150", "words_max": "300"}})
            builder.documents("at", {"cv": "system", "cover-letter": "system"})
            self.assertEqual(builder.end("at")["problems"], [])
        code, lines = self.run_check()  # run_check asserts that the error output is empty: no traceback
        self.assertIn("passed: letter: 4 paragraphs, 212 words", lines)
        self.assertIn("passed: skills", lines)
        self.assertFalse([line for line in lines if "region" in line and line.startswith("FAILED")], lines)

    def test_a_value_of_the_pack_with_a_wrong_form_is_one_line_and_no_traceback(self):
        self.change(("region", "de", "region.json"), lambda data: (
            data["rules"]["letter_counts"]["values"].update(paragraphs="4-6")
            or data["rules"]["skills"]["values"].update(lines="few")))
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("FAILED: letter: the value paragraphs of the rule letter_counts of the region is no whole number: "
                      "write one number in digits into the region file of the pack", lines)
        self.assertIn("FAILED: skills: the value lines of the rule skills of the region is no whole number: "
                      "write one number in digits into the region file of the pack", lines)
        self.assertIn("passed: numbers", lines)  # the other checks ran
        # A sign that only looks like a digit, and a block of values that is no block, end the check with a line too.
        self.change(("region", "de", "region.json"), lambda data: (
            data["rules"]["letter_counts"]["values"].update(paragraphs="²")
            or data["rules"]["skills"].update(values=["4"])))
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("FAILED: letter: the value paragraphs of the rule letter_counts of the region is no whole number: "
                      "write one number in digits into the region file of the pack", lines)
        self.assertTrue(any(line.startswith("FAILED: skills: the values of the rule skills of the region have a wrong form")
                            for line in lines), lines)

    def test_a_phrase_of_the_region_fails_and_an_offer_is_a_question(self):
        self.edit("cover-letter.tex", "Gern zeige ich", "Hiermit bewerbe ich mich. Meine Kündigungsfrist ist kurz. Gern zeige ich")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("FAILED: avoid_phrases: the phrase is in the letter or the CV: hiermit bewerbe ich mich", lines)
        self.assertIn("CHECK: offer_phrases: good only when the ad asks for it: Kündigungsfrist", lines)

    def test_an_offer_to_move_fails_as_its_own_line_also_when_the_ad_asks_for_it(self):
        with open(os.path.join(ROOT, "regions", "de", "region.json"), encoding="utf-8") as f:
            pack = json.load(f)
        self.assertEqual(pack["move_phrases"], ["umzugsbereit", "bereit umzuziehen", "willing to relocate", "open to relocation"])
        self.assertFalse(set(pack["move_phrases"]) & set(pack["offer_phrases"]))
        self.edit("ad.md", "- Gutes Deutsch", "- Gutes Deutsch\n- Sie sind umzugsbereit")
        self.edit("cover-letter.tex", "Gern zeige ich", "Gern bin ich umzugsbereit, und gern zeige ich")
        code, lines = self.run_check()
        self.assertEqual((code, [line for line in lines if not line.startswith("passed")]),
                         (1, ["FAILED: move: the letter or the CV offers a move to another place: umzugsbereit. No document "
                              "offers a move. A question of a form about a move gets its answer in the form"]))

    def test_another_style_in_the_letter_a_linking_word_and_a_bare_percent_sign_fail(self):
        self.edit("cover-letter.tex", "\\usepackage{cvstyle_v2}", "\\usepackage{cvstyle}")
        self.edit("cover-letter.tex", "Gern zeige ich", "Furthermore: gern zeige ich")
        self.edit("sections/summary.tex", "Lagerleiter, seit", "Lagerleiter mit 25% mehr, seit")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         ["FAILED: style: the CV loads the style cvstyle_v2 and the letter loads cvstyle: both load the same one",
                          "FAILED: percent: 1 line(s) hold a percent sign after a number with no backslash before it: LaTeX "
                          "cuts the rest of such a line. Write \\%",
                          "FAILED: linking words: a sentence of the letter or the CV holds the word: furthermore"])

    def test_the_tailored_sections_and_the_headings_of_the_jobs_are_checked_against_the_master(self):
        heading = "\\cvrole{Schichtführer Lager}{Probe Spedition KG, Musterstadt}{2014 bis 2019}"
        self.edit("sections/experience.tex", heading, heading.replace("Schichtführer Lager", "Leiter Lager"))
        code, lines = self.run_check()
        self.assertEqual(code, 1)  # a changed title is a heading that the master does not have
        self.assertIn("FAILED: employments: 1 heading(s) of a job of the tailored experience are no heading of the master: a "
                      "title, an employer or dates were changed, or a job was added", lines)
        self.edit("sections/experience.tex", heading.replace("Schichtführer Lager", "Leiter Lager") + "\n", "")
        self.edit("cv.tex", "\\cvheader", "\\cvtagline{Lager, 25% mehr}\n\\cvheader")
        self.edit("cover-letter.tex", "\\cvheader", "\\cvtagline{Lager, 25}\n\\cvheader")
        self.assertIn("FAILED: percent: 1 line(s) hold a percent sign after a number with no backslash before it: LaTeX "
                      "cuts the rest of such a line. Write \\%", self.run_check()[1])
        self.edit("cv.tex", "\\cvtagline{Lager, 25% mehr}\n", "")
        self.edit("cover-letter.tex", "\\cvtagline{Lager, 25}\n", "")
        os.remove(os.path.join(self.folder, "sections", "skills.tex"))
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertEqual([line for line in lines if not line.startswith("passed")],
                         ["CHECK: tailored sections: the application has no copy of the section skills: good only when each "
                          "line of the master serves this ad as it is",
                          "CHECK: employments: 1 heading(s) of a job of the master are not in the tailored experience with the "
                          "same title, employer and dates: good only when the user said yes to the removal of that job"])
        first = "\\cvrole{Lagerleiter}{Musterlager GmbH, Musterstadt}{seit 2019}"
        self.edit("sections/experience.tex", first, "\\cvrole{X}{Y}{Z}")
        self.edit("sections/experience.tex", "\\cvrole{Fachkraft für Lagerlogistik}{Probe Spedition KG, Musterstadt}{2012 bis 2014}", first)
        self.edit("sections/experience.tex", "\\cvrole{X}{Y}{Z}",
                  "\\cvrole{Fachkraft für Lagerlogistik}{Probe Spedition KG,\n  Musterstadt}{2012 bis 2014}")
        os.remove(os.path.join(self.folder, "sections", "summary.tex"))
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         ["FAILED: tailored sections: the application has no file sections/summary.tex: the summary is "
                          "written for each ad",
                          "FAILED: employments: the jobs of the tailored experience have another order than in the master: the "
                          "newest job is first"])
        os.remove(os.path.join(self.folder, "sections", "experience.tex"))
        self.assertIn("FAILED: tailored sections: the application has no file sections/experience.tex: the experience is "
                      "written for each ad", self.run_check()[1])

    def test_a_copy_of_the_master_in_a_new_order_fails_and_a_cv_that_is_written_for_the_ad_passes(self):
        code, lines = self.run_check()  # the example: 2 of its 10 lines are lines of the master
        self.assertEqual(code, 0, lines)
        self.assertIn("passed: wording: 2 of 10 line(s) of the tailored experience are a line of the master, word for word or with one changed word", lines)
        with open(os.path.join(self.my, "sections", "experience.tex"), encoding="utf-8") as f:
            master = f.read()
        first, second, gone = (line + "\n" for line in master.splitlines() if "\\item" in line and any(
            word in line for word in ("{Leitung}", "{Einführung}", "{Einarbeitung}")))
        copy = master.replace(first + second, second + first.replace("\\textbf{Leitung}", "\\textbf{Leitung}  ")).replace(gone, "")
        self.change((*APPLICATION, "sections", "experience.tex"), lambda text: copy, kind=None)
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         ["FAILED: wording: 8 of 8 line(s) of the tailored experience are a line of the master, word for word or "
                          "with one changed word, and the limit is half of the lines: word each kept line toward a point that the ad asks for, "
                          "with the facts of the master and no new fact"])
        self.assertEqual(verify.same_lines("\\item A b.\n\\item \\textbf{C} d", "\\item c   D\n\\item x\n\\item \\textbf{A} B."), (2, 3))
        self.assertEqual(verify.same_lines("\\item A", "\\section*{X}"), (0, 0))
        # a line with one changed, added or removed word is still the line of the master; two words, or a short line, are not
        line = "\\item Planned the shifts of the team"
        for own, same in (("Planned all shifts of the team", 1), ("Planned the shifts of the whole team", 1),
                          ("Planned the shifts of team", 1), ("Planned all shifts of one team", 0), ("Ran the shifts of a team", 0)):
            self.assertEqual(verify.same_lines(line, "\\item " + own), (same, 1), own)
        self.assertEqual(verify.same_lines("\\item Goods and shipping", "\\item Goods and stock"), (0, 1))

    def test_two_sentences_of_the_letter_with_the_same_first_word_are_a_question(self):
        self.edit("cover-letter.tex", "Mein Team unterweise ich selbst", "Ich unterweise mein Team selbst")
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertEqual([line for line in lines if not line.startswith("passed")],
                         ["CHECK: first words: 2 sentences of the letter start with the word \"ich\": good only when a short "
                          "form with a dot made the count wrong"])

    def test_a_check_of_the_draft_gives_the_same_lines_and_is_no_check_round(self):
        code, lines = self.run_check("--draft")
        self.assertEqual((code, verify.rounds(self.folder)), (0, None))
        self.assertEqual(self.run_check(), (code, lines))
        self.assertEqual(verify.rounds(self.folder), 1)
        with mock.patch.dict(os.environ, {settings.VARIABLE: self.my}):
            self.assertFalse(verify.changed(self.folder))
            self.edit("cover-letter.tex", "25 Mitarbeitenden", "77 Mitarbeitenden")
            self.assertTrue(verify.changed(self.folder))  # one word after the last check: the trial asks for a new check
        self.assertEqual(self.run_check("--draft")[0], 1)
        self.assertEqual(verify.rounds(self.folder), 1)

    def test_each_line_names_its_fact_and_a_number_that_its_fact_does_not_hold_fails(self):
        code, lines = self.run_check()  # one writing round and one check: the example passes at the first run
        self.assertEqual(code, 0, lines)
        self.assertIn("passed: origins: 10 line(s) of the tailored experience, each with its fact in lines.md or word for "
                      "word from the master", lines)
        self.assertEqual(verify.rounds(self.folder), 1)
        # the shift had 10 people. 25 is a number of the master, but of another fact: the check of all numbers passes it
        self.edit("sections/experience.tex", "einer Schicht mit 10", "einer Schicht mit 25")
        self.edit("lines.md", "| Führung einer Schicht mit 10 Mitarbeitenden | Führung", "| Führung einer Schicht mit 25 Mitarbeitenden | Führung")
        self.edit("sections/experience.tex", "\\textbf{Arbeit} mit dem Lagerverwaltungssystem", "\\textbf{Arbeit} mit dem System des Lagers")
        self.edit("lines.md", "| Einarbeitung neuer Mitarbeitender |", "| Einarbeitung neuer Führungskräfte |")
        master = ["\\item \\textbf{Leitung} des Lagers mit 25 Mitarbeitenden\n\\item Wareneingang und Versand\n"]
        own = "\\item \\textbf{Leitung} eines Teams von 25"
        whole = "| Leitung eines Teams von 25 | Leitung des Lagers mit 25 Mitarbeitenden |"
        self.assertIsInstance(verify.check_origins(own, whole, master), str)
        for part in ("25", "des Lagers mit 25", "Mitarbeitenden Wareneingang"):  # a part of a line, or the end of one line and the start of the next
            self.assertIn("is no line of the sections", verify.check_origins(own, f"| Leitung eines Teams von 25 | {part} |", master)[0], part)
        linked = [master[0] + "\\item Artikel auf https://example.com/lager\n"]  # an address in a fact does not end it
        for fact in ("Artikel auf https://example.com/lager", "Artikel auf https://example.com/lager // Wareneingang und Versand"):
            self.assertIsInstance(verify.check_origins("\\item Autor eines Artikels", f"| Autor eines Artikels | {fact} |", linked), str, fact)
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")], [
            "FAILED: origins: line 6 of the tailored experience holds a number that its fact in lines.md does not hold: 25",
            "FAILED: origins: the fact of line 8 of the tailored experience in lines.md is no line of the sections and no "
            "row of the facts file of the personal folder, word for word",
            "FAILED: origins: line 9 of the tailored experience has no row in lines.md: add the line and the fact that it comes from"])
        self.assertEqual(verify.rounds(self.folder), 2)
        os.remove(os.path.join(self.folder, "lines.md"))
        os.remove(os.path.join(self.folder, verify.ROUNDS))
        code, lines = self.run_check()
        self.assertIn("FAILED: origins: the application has no file lines.md: it names the fact of each line of the "
                      "tailored experience", lines)
        self.assertEqual(verify.rounds(self.folder), 1)
        self.assertEqual(verify.rounds(self.my), None)  # a folder with no check

    def test_a_word_that_the_user_avoids_fails_and_a_person_with_no_words_file_has_no_such_word(self):
        self.assertEqual(verify.found(["Teamplayer", "hands-on"], "Ich bin Teamplayer."), ["Teamplayer"])
        self.edit("cover-letter.tex", "mit 25 Mitarbeitenden", "mit 25 Mitarbeitenden, als Teamplayer")
        code, lines = self.run_check()
        self.assertEqual((code, [line for line in lines if line.startswith("FAILED")]),
                         (1, ["FAILED: own words: the letter or the CV holds a word that the user avoids: Teamplayer"]))
        os.remove(os.path.join(self.my, "words.md"))
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertIn("passed: own words", lines)

    def test_a_last_page_of_the_cv_with_few_lines_is_a_question(self):
        self.edit("sections/experience.tex", "\\vspace{0.3em}\n\n\\cvrole{Schichtführer Lager}", "\\clearpage\n\n\\cvrole{Schichtführer Lager}")
        self.assertNotIn("CHECK: last page", " ".join(self.run_check()[1]))
        self.edit("cv.tex", "\\end{document}", "\\clearpage\nEine Zeile.\n\\end{document}")
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertIn("CHECK: last page: the last page of the CV holds 1 line(s) of text: good only when no line stands "
                      "alone there", lines)

    def test_a_forbidden_word_fails_in_the_letter_and_in_a_section(self):
        self.assertEqual(len(verify.FORBIDDEN), 20)
        self.edit("cover-letter.tex", "Gern zeige ich", "Das Team arbeitet seamlessly. Gern zeige ich")
        self.edit("sections/summary.tex", "Lagerleiter, seit", "Passionate Lagerleiter, seit")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         ["FAILED: forbidden words: the word is in the letter or the CV: passionate",
                          "FAILED: forbidden words: the word is in the letter or the CV: seamlessly"])

    def skills(self, *items):
        with open(os.path.join(self.folder, "sections", "skills.tex"), "w", encoding="utf-8") as f:
            f.write("\\section*{Kenntnisse}\n\n\\begin{itemize}\n%s\\end{itemize}\n" % "".join(f"  \\item {item}\n" for item in items))

    def test_the_two_limits_of_the_skills_section_fail_a_cv_that_breaks_them(self):
        self.skills("\\textbf{Lager:} Lagerverwaltungssystem, Bestandsführung (Inventur, Stichtag), Staplerschein",
                    "Deutsch: Muttersprache. Englisch: gut.")
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)  # a label and a part in brackets are no skills: 3 skills in the first line
        self.assertIn("passed: skills", lines)
        self.skills("a, b, c, d, e, f; g", "h", "i", "j", "k")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         ["FAILED: skills: the skills section has 5 lines, the region gives 4 or fewer",
                          "FAILED: skills: line 1 of the skills section has 7 skills, the region gives 6 or fewer"])
        self.change(("region", "de", "region.json"),
                    lambda data: data["rules"]["skills"]["values"].update(lines="5", skills_in_a_line="7"))
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)  # the two limits are the values of the region

    def test_a_short_form_of_a_title_with_two_meanings_fails_in_the_line_below_the_name(self):
        with open(os.path.join(ROOT, "regions", "de", "region.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["headline_avoid"], ["CPO", "CDO"])  # the pack for Germany
        for name in ("cv.tex", "cover-letter.tex"):
            self.edit(name, "\\cvheader", "\\cvtagline{Lagerleitung | CPO}\n\\cvheader")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         ["FAILED: headline: the line below the name holds a short form of a title that has two "
                          "meanings in this region: CPO. Write the title in full"])
        for name in ("cv.tex", "cover-letter.tex"):  # with no line of the application, the line of the profile is read
            self.edit(name, "\\cvtagline{Lagerleitung | CPO}\n", "")
        self.change(("profile.json",), lambda data: data["person"].update(tagline="CDO Lager"))
        self.assertIn("FAILED: headline: the line below the name holds a short form of a title that has two "
                      "meanings in this region: CDO. Write the title in full", self.run_check()[1])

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
        self.change(("sections", "education.tex"), lambda text: text.replace("\\item ", "\\item Bisher nicht: "), kind=None)
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("FAILED: gap_phrases: the phrase is in the letter or the CV: bisher nicht", lines)

    def test_a_question_alone_does_not_fail(self):
        self.edit("cover-letter.tex", "Gern zeige ich", "Meine Kündigungsfrist ist kurz, und gern zeige ich")
        code, lines = self.run_check()
        self.assertEqual((code, [line for line in lines if not line.startswith("passed")]),
                         (0, ["CHECK: offer_phrases: good only when the ad asks for it: Kündigungsfrist"]))

    def test_a_number_that_no_source_holds_fails(self):
        self.edit("cover-letter.tex", "mit 25 Mitarbeitenden", "mit 40 Mitarbeitenden und 12,5 Prozent weniger Fehlern")
        self.edit("sections/experience.tex", "einer Schicht mit 10", "einer Schicht mit 18")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         [f"FAILED: numbers: not in the sections, the facts or the ad: {n}" for n in ("12,5", "18", "40")]
                         + ["FAILED: origins: line 6 of the tailored experience has no row in lines.md: add the line and the "
                            "fact that it comes from"])

    def test_a_removed_employment_is_a_question(self):
        self.edit("sections/experience.tex", "{2012 bis 2014}", "{2014}")
        code, lines = self.run_check()
        self.assertEqual(code, 1)  # changed dates of a job fail: the heading is no heading of the master
        self.assertIn("CHECK: years: a year of the experience is not in the tailored CV: 2012", lines)
        with open(os.path.join(self.folder, "sections", "experience.tex"), encoding="utf-8") as f:
            text = f.read()
        cut = text[:text.index("\\cvrole{Fachkraft")]  # the whole job is gone: a question, and no failure
        self.change((*APPLICATION, "sections", "experience.tex"), lambda old: cut, kind=None)
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertIn("CHECK: years: a year of the experience is not in the tailored CV: 2012", lines)

    def test_a_line_of_a_job_with_no_bold_part_fails_and_a_main_result_of_the_master_stays(self):
        self.edit("sections/experience.tex", "\\item \\textbf{Führung} einer", "\\item Führung einer")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         ["FAILED: items: 1 line(s) of the tailored experience have no bold part: start each line with a "
                          "bold action, and put its result in bold"])
        self.edit("sections/experience.tex", "\\item Führung einer Schicht mit 10", "\\item Führung einer Schicht\n    mit \\textbf{10}")
        self.assertEqual(self.run_check()[0], 0)  # a bold part on the second line of an item counts

        def tag(text):
            return text.replace("  \\item \\textbf{Leitung}", "  % ALWAYS INCLUDE\n  \\item \\textbf{Leitung}")
        self.change(("sections", "experience.tex"), tag, kind=None)
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertEqual([line for line in lines if line.startswith("FAILED")],
                         ["FAILED: main results: the master has 1 line(s) with the tag ALWAYS INCLUDE, and the tailored "
                          "experience has 0: each such line stays, with its tag above it"])
        self.change((*APPLICATION, "sections", "experience.tex"), tag, kind=None)
        self.assertEqual(self.run_check()[0], 0)

    def test_the_fit_paragraph_with_one_number_and_a_paragraph_with_too_many_sentences_are_questions(self):
        self.edit("cover-letter.tex", "eine Schicht mit 10 Mitarbeitenden", "eine Schicht")
        self.edit("cover-letter.tex", "Auf Ihre\nEinladung freue ich mich.", "Auf Ihre\nEinladung. Freue ich mich. Sehr.")
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        self.assertEqual([line for line in lines if not line.startswith("passed")],
                         ["CHECK: fit: paragraph 2 holds 1 number(s) that are no year, and the rule is 2 or 3 results, each "
                          "with its number: good only when the facts hold no other number that fits the ad",
                          "CHECK: fit: paragraph 4 has 4 sentences, and the template gives 1 to 2: good only when a short "
                          "form with a dot made the count wrong"])
        self.assertEqual(verify.check_fit(LETTER.format("One.\n\nTwo.")), [])  # no letter of four paragraphs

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
