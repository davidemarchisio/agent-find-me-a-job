#!/usr/bin/env python3
"""Tests of the parity check (scripts/parity_check.py): the example application against the expectations.

Each test works on a copy of the example person in a temporary folder. No test calls a model.

Run: python3 scripts/test_parity_check.py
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
import parity_check  # noqa: E402
import settings  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
APPLICATION = ("applications", "beispiel-logistik-lagerleiter")
SCRIPT = os.path.join(ROOT, "scripts", "parity_check.py")
TOOLS = all(shutil.which(tool) for tool in ("pdflatex", "pdftotext"))


class ExpectationsTest(unittest.TestCase):
    def test_the_expectations_are_one_file_with_each_part_and_no_value_of_a_person(self):
        want = parity_check.expectations()
        self.assertEqual(sorted(want), ["about", "content", "cv_page_limit", "header", "job", "letter", "pdf_names",
                                        "sections", "summary"])
        self.assertEqual(want["sections"][:3], ["summary", "differentiators", "experience"])
        self.assertEqual(want["sections"][-1], "skills")
        self.assertEqual(want["header"]["contact_order"], ["email", "linkedin", "phone", "place"])
        with open(parity_check.EXPECTED, encoding="utf-8") as f:
            text = f.read()
        for word in ("Mustermann", "Musterstadt", "@"):
            self.assertNotIn(word, text)

    def test_the_layout_of_a_letter_is_compared_with_the_order_of_the_template(self):
        want = parity_check.expectations()["letter"]
        with open(os.path.join(ROOT, "latex", "cover-letter.tex"), encoding="utf-8") as f:
            template = f.read()
        self.assertEqual(parity_check.check_letter(template, 1, want), [])
        block = template.replace("\\textbf{SUBJECT}", "Employer\\\\Street\n\n\\textbf{SUBJECT}")
        self.assertEqual(parity_check.check_letter(block, 2, want),
                         ["letter: between the header and the date is not the one bold subject line: no address block",
                          "letter: 2 pages, not 1"])
        self.assertEqual(parity_check.check_letter(template.replace("\\textbf{SALUTATION}", "SALUTATION")
                                                   .replace("\\personname\n", "\\personname\n\nAttachments\n"), 1, want),
                         ["letter: the salutation is not bold", "letter: a line stands after the name"])
        moved = template.replace("\\personcity, \\today", "").replace("\\cvheader\n", "\\cvheader\n\\today\n")
        self.assertIn("the parts have not the order of the template", parity_check.check_letter(moved, 1, want)[0])


@unittest.skipUnless(TOOLS, "pdflatex or pdftotext is not installed")
class ParityTest(unittest.TestCase):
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

    def run_tool(self, *args):
        done = subprocess.run([sys.executable, "-B", SCRIPT, *args], cwd=self.home, capture_output=True, text=True,
                              env={**os.environ, settings.VARIABLE: self.my}, stdin=subprocess.DEVNULL)
        self.assertEqual(done.stderr, "")
        return done.returncode, done.stdout.splitlines()

    def test_the_example_application_has_no_difference(self):
        self.assertEqual(self.run_tool("check", self.folder), (0, ["0 difference(s) from the expectations"]))

    def test_a_document_with_another_look_fails_and_each_difference_is_one_line(self):
        region = ("region", "de", "region.json")
        self.change(region, lambda data: data.update(section_order=["experience", "education", "skills"],
                                                     page_limits={"cv": "2", "cover-letter": "1"}))
        self.change(region, lambda data: data["rules"]["photo_personal_data"]["values"].update(address="full"))
        self.edit("sections/experience.tex", "\\cvrole{Lagerleiter}{Musterlager GmbH, Musterstadt}{seit 2019}",
                  "\\textbf{Lagerleiter}, Musterlager GmbH \\hfill seit 2019")
        self.edit("sections/experience.tex", "\\item \\textbf{Führung} einer", "\\item Führung einer")
        self.edit("sections/summary.tex", "\\section*{Profil}\n", "")
        self.edit("cover-letter.tex", "\\cvheader\n", "\\cvheader\n\nBeispiel Logistik AG\\\\Musterstadt\n")
        code, lines = self.run_tool("check", self.folder)
        self.assertEqual(code, 1)
        self.maxDiff = None
        self.assertEqual(lines, [
            "differs: header: the street is shown",
            "differs: sections: the order of the region is experience, education, skills, not summary, differentiators, "
            "experience, education, certifications, languages, skills",
            "differs: summary: the summary is not a section with its heading",
            "differs: job: a job has no heading of the form \\cvrole{title}{employer}{dates}",
            "differs: job: 1 list line(s) do not start with a bold word",
            "differs: cv: the region sets a page limit of 2 for the CV, and the expectation is: none",
            "differs: letter: between the header and the date is not the one bold subject line: no address block",
            "differs: content: 1 job(s) of the master are not in the tailored experience",
            "8 difference(s) from the expectations"])

    def test_a_lost_job_a_lost_certificate_and_a_lost_fact_that_the_ad_asks_for_are_differences(self):
        self.edit("sections/experience.tex", "  \\item \\textbf{Einführung} einer laufenden Inventur und fester Lagerplätze im Bestand\n", "")
        for folder, lines in ((("sections",), 2), ((*APPLICATION, "sections"), 1)):
            with open(os.path.join(self.my, *folder, "certifications.tex"), "w", encoding="utf-8") as f:
                f.write("\\section*{Zertifikate}\n\n\\begin{itemize}\n%s\\end{itemize}\n" % ("  \\item Staplerschein\n" * lines))
        code, lines = self.run_tool("check", self.folder)
        self.assertEqual(code, 1)
        self.assertEqual(lines, [
            "differs: content: the tailored certifications hold 1 line(s), and the master holds 2",
            "differs: content: a line of the master matches the ad with the word 'inventur', and the tailored CV does not "
            "hold that word",
            "2 difference(s) from the expectations"])

    def test_the_counts_of_two_folders_show_numbers_only(self):
        self.assertEqual(self.run_tool("check", self.folder)[0], 0)  # it makes the two PDF files
        other = os.path.join(self.home, "other")
        os.mkdir(other)
        shutil.copy(os.path.join(self.folder, "cover-letter.pdf"), os.path.join(other, "Cover_Letter_A_B.pdf"))
        code, lines = self.run_tool("counts", self.folder, other)
        self.assertEqual(code, 0)
        self.assertRegex(lines[0], r"^folder 1, cv: pages 1, headings \d+, list lines 14, list lines below each heading "
                                   r"[\d ]+, words \d+$")
        self.assertRegex(lines[1], r"^folder 1, letter: pages 1, headings \d+, list lines 0, .*words \d+$")
        self.assertEqual(lines[2], "folder 2, cv: no PDF")
        self.assertEqual(lines[3], lines[1].replace("folder 1", "folder 2"))
        self.assertEqual(len(lines), 4)  # the two letters are equal, and a CV of one folder alone is no difference
        for line in lines:
            for word in ("Mustermann", "MUSTERMANN", "Musterstadt", "Lager"):
                self.assertNotIn(word, line)

    def test_a_wrong_call_shows_the_use(self):
        done = subprocess.run([sys.executable, "-B", SCRIPT, "check", os.path.join(self.home, "none")], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout), (2, ""))
        self.assertIn("parity_check.py check FOLDER", done.stderr)


if __name__ == "__main__":
    unittest.main()
