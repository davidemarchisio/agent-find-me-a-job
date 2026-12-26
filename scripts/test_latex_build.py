#!/usr/bin/env python3
"""Tests of the compile script and of the folder latex/.

Each test works on a copy of the example person in a temporary folder, and starts
the script from another folder.

Run: python3 scripts/test_latex_build.py
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import latex_build  # noqa: E402
import settings  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
APPLICATION = ("applications", "beispiel-logistik-lagerleiter")
SCRIPT = os.path.join(ROOT, "scripts", "latex_build.py")
TOOLS = all(shutil.which(tool) for tool in ("pdflatex", "pdftotext"))
SHORT = "\\documentclass[11pt]{article}\n\\usepackage{cvstyle}\n\\begin{document}\n\\cvheader\n%s\n\\end{document}\n"


@unittest.skipUnless(TOOLS, "pdflatex or pdftotext is not installed")
class CompileTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        self.my = os.path.join(self.home, "person")
        shutil.copytree(PERSON, self.my)
        self.folder = os.path.join(self.my, *APPLICATION)
        with open(os.path.join(self.my, "computer.json"), encoding="utf-8") as f:
            computer = json.load(f)
        computer["tools"] = {}  # the programs of this computer, found by their names
        with open(os.path.join(self.my, "computer.json"), "w", encoding="utf-8") as f:
            json.dump(computer, f)

    def compile(self, name, *more):
        """Start the script from a folder that holds nothing."""
        return subprocess.run([sys.executable, "-B", SCRIPT, "compile", os.path.join(self.folder, name), *more],
                              cwd=self.home, env={**os.environ, settings.VARIABLE: self.my},
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def write(self, name, text):
        with open(os.path.join(self.folder, name), "w", encoding="utf-8") as f:
            f.write(text)

    def region(self, field, value):
        path = os.path.join(self.my, "region", "de", "region.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data[field] = value
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def shown(self, name, tool="pdftotext"):
        args = [tool, os.path.join(self.folder, name)] + (["-"] if tool == "pdftotext" else [])
        return subprocess.run(args, capture_output=True, text=True, check=True).stdout

    def test_cv_and_letter_of_the_example_person_compile(self):
        for name in ("cv", "cover-letter"):
            result = self.compile(name + ".tex")
            self.assertEqual((result.returncode, result.stderr), (0, ""), name)
            self.assertIn("pages: 1", result.stdout)
            self.assertEqual(sorted(n for n in os.listdir(self.folder) if n.startswith(name + ".")),
                             [name + ".pdf", name + ".tex"])  # no log and no work file stays
        text = self.shown("cv.pdf")
        for word in ("Max Mustermann", "Musterstraße 12", "BERUFSERFAHRUNG", "Schichtführer", "KENNTNISSE"):
            self.assertIn(word, text)
        self.assertLess(text.index("BERUFSERFAHRUNG"), text.index("AUSBILDUNG"))
        date = datetime.date.today().strftime("%d.%m.%Y")  # the form of the region
        self.assertIn("Musterstadt, " + date, self.shown("cover-letter.pdf"))

    def test_templates_compile_for_the_person(self):
        for name in ("cv.tex", "cover-letter.tex"):
            shutil.copy(os.path.join(ROOT, "latex", name), os.path.join(self.folder, name))
            self.assertEqual(self.compile(name).returncode, 0, name)
        self.assertIn("Max Mustermann", self.shown("cover-letter.pdf"))

    def test_identity_with_few_values_compiles_with_no_empty_line(self):
        with open(os.path.join(self.my, "identity.tex"), "w", encoding="utf-8") as f:
            f.write("\\newcommand{\\personname}{Max Mustermann}\n\\newcommand{\\personcity}{Musterstadt}\n")
        for style in ("cvstyle", "cvstyle_v2"):
            self.write("short.tex", SHORT.replace("{cvstyle}", "{%s}" % style) % "Text")
            result = self.compile("short.tex", "--pages", "1")
            self.assertEqual(result.returncode, 0, style + ": " + result.stderr)
            lines = [line.strip() for line in self.shown("short.pdf").splitlines() if line.strip()]
            self.assertIn("Musterstadt", lines, style)  # the city alone: no comma of a missing street before it

    def test_application_of_the_person_with_no_phone_and_no_region_value_compiles(self):
        shutil.rmtree(self.my)
        shutil.copytree(os.path.join(ROOT, "examples", "person-br"), self.my)
        self.folder = os.path.join(self.my, "applications", "industria-exemplo-contador")
        with open(os.path.join(self.my, "computer.json"), "w", encoding="utf-8") as f:
            json.dump({"format": 1, "system": "linux"}, f)  # the programs of this computer, found by their names
        for name in ("cv", "cover-letter"):
            result = self.compile(name + ".tex", "--pages", "1")
            self.assertEqual((result.returncode, result.stderr), (0, ""), name)
        text = self.shown("cv.pdf")
        for word in ("Fulano de Tal", "Rua Exemplo, 100", "EXPERIÊNCIA PROFISSIONAL", "Contábil Modelo Ltda"):
            self.assertIn(word, text)

    def test_region_with_no_value_for_latex_compiles(self):
        path = os.path.join(self.my, "region", "de", "region.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for field in ("paper", "latex_language", "section_order", "date_format", "page_limits"):
            del data[field]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        shutil.copy(os.path.join(ROOT, "latex", "cover-letter.tex"), os.path.join(self.folder, "cover-letter.tex"))
        result = self.compile("cover-letter.tex", "--pages", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(datetime.date.today().isoformat(), self.shown("cover-letter.pdf"))

    def test_no_pdf_stays_when_a_check_fails(self):
        self.assertEqual(self.compile("cv.tex").returncode, 0)
        self.assertEqual(self.compile("cv.tex", "--pages", "0").returncode, 1)  # no limit of this kind
        self.assertTrue(os.path.exists(os.path.join(self.folder, "cv.pdf")))  # nothing was compiled
        self.write("cv.tex", SHORT % "One.\\newpage Two.")
        self.assertEqual(self.compile("cv.tex", "--pages", "1").returncode, 1)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "cv.pdf")))

    @unittest.skipUnless(shutil.which("pdfinfo"), "pdfinfo is not installed")
    def test_paper_of_the_region(self):
        for paper, size in (("a4", "595.276 x 841.89"), ("letter", "612 x 792")):
            self.region("paper", paper)
            self.assertEqual(self.compile("cv.tex").returncode, 0, paper)
            self.assertIn(size, self.shown("cv.pdf", "pdfinfo"), paper)

    def test_section_order_of_the_region(self):
        self.region("section_order", ["skills", "languages", "experience"])  # languages: the empty file of latex/
        self.assertEqual(self.compile("cv.tex").returncode, 0)
        text = self.shown("cv.pdf")
        self.assertLess(text.index("KENNTNISSE"), text.index("BERUFSERFAHRUNG"))
        self.assertNotIn("AUSBILDUNG", text)

    def test_page_count_is_a_limit(self):
        self.write("cv.tex", SHORT % "Half a page.")
        result = self.compile("cv.tex")  # the region permits 3 pages
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("pages: 1", result.stdout)
        self.write("cv.tex", SHORT % "One.\\newpage Two.")
        self.assertEqual(self.compile("cv.tex", "--pages", "2").returncode, 0)
        result = self.compile("cv.tex", "--pages", "1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("2 pages, the limit is 1", result.stderr)

    def test_a_name_with_no_limit_needs_the_option(self):
        self.write("other.tex", SHORT % "Text.")
        result = self.compile("other.tex")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no page limit", result.stderr)
        self.assertEqual(self.compile("other.tex", "--pages", "1").returncode, 0)

    def test_missing_character_fails(self):
        self.write("cv.tex", SHORT % "{\\usefont{OT1}{cmr}{m}{n}\\char200}")
        result = self.compile("cv.tex")
        self.assertEqual(result.returncode, 1)
        self.assertIn("the font has no such character", result.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.folder, "cv.log")))

    def test_text_that_cannot_be_read_fails(self):
        self.write("cv.tex", "\\documentclass{article}\n\\begin{document}\nSome text.\n\\end{document}\n")
        result = self.compile("cv.tex")
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not hold the name", result.stderr)
        self.write("cv.tex", SHORT % "\\newpage\\rule{1cm}{1cm}")
        self.assertIn("no text that can be read", self.compile("cv.tex").stderr)

    def test_latex_error_fails(self):
        self.write("cv.tex", SHORT % "\\nocommandwiththisname")
        result = self.compile("cv.tex")
        self.assertEqual(result.returncode, 1)
        self.assertIn("LaTeX stopped", result.stderr)

    def test_escaped_text_compiles_and_shows_each_sign(self):
        text = "50% & more_or_less #1 {a} $5 ~x ^y \\z 12\" wide"
        self.write("cv.tex", SHORT % latex_build.escape(text))
        result = self.compile("cv.tex")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(text, self.shown("cv.pdf"))

    def test_bad_values_of_the_region_are_refused(self):
        for field, value in (("latex_language", "ngerman}\\input{x"), ("section_order", ["../x"]), ("paper", "b5")):
            self.region(field, value)
            self.assertEqual(self.compile("cv.tex").returncode, 1, field)
            shutil.copy(os.path.join(PERSON, "region", "de", "region.json"),
                        os.path.join(self.my, "region", "de", "region.json"))


class FolderTest(unittest.TestCase):
    def test_escape_command(self):
        result = subprocess.run([sys.executable, "-B", SCRIPT, "escape"], input="A&B 5%\n",
                                capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (0, "A\\&B 5\\%\n"))

    def test_shared_files_name_no_path_and_hold_no_person(self):
        with open(os.path.join(ROOT, "examples", "invented-values.json"), encoding="utf-8") as f:
            person = next(p for p in json.load(f)["people"] if p["id"] == "person-de")
        values = [v for v in person.values() if isinstance(v, str) and len(v) > 3 and v != "person-de"]
        self.assertTrue(values)
        for folder, _, names in os.walk(os.path.join(ROOT, "latex")):
            for name in names:
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    text = f.read()
                self.assertFalse(re.search(r"\\(?:input|usepackage|RequirePackage)(?:\[[^]]*\])?\{[^}]*\.\.", text), name)
                self.assertNotIn("\\newcommand{\\personname}", text, name)
                for value in values:
                    self.assertNotIn(value, text, name)

    def test_name_is_found_in_another_written_form(self):
        self.assertIn(latex_build._fold("Jörg Weiß-Müller"), latex_build._fold("JÖRG\nWEISS - MÜLLER, Lagerleiter"))
        self.assertIn(latex_build._fold("Sofia Fischer"), latex_build._fold("Soﬁa Fischer"))  # a joined letter pair

    def test_settings_know_the_paper(self):
        self.assertEqual(settings._checked("paper", "letter"), "letter")
        with self.assertRaises(ValueError):
            settings._checked("paper", "b5")


if __name__ == "__main__":
    unittest.main()
