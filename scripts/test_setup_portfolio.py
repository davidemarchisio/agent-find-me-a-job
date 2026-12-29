#!/usr/bin/env python3
"""Tests of the optional part "portfolio" of setup, and of its templates in latex/.

Each test works on a copy of the example person in a temporary folder.

Run: python3 scripts/test_setup_portfolio.py
"""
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
import settings  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
SCRIPT = os.path.join(ROOT, "scripts", "setup_portfolio.py")
TOOLS = all(shutil.which(tool) for tool in ("pdflatex", "pdftotext"))
FIELDS = ("TITLE", "TYPE", "ROLE", "DURATION", "LOCATION", "SCOPE", "CUSTOMERS", "DESCRIPTION", "FEATURES", "TECHNOLOGY",
          "SKILLS", "RESULTS")


class PortfolioTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        self.my = os.path.join(self.home, "person")
        shutil.copytree(PERSON, self.my)
        self.folder = os.path.join(self.my, "portfolio")
        with open(os.path.join(self.my, "computer.json"), encoding="utf-8") as f:
            computer = json.load(f)
        computer["tools"] = {}  # the programs of this computer, found by their names
        with open(os.path.join(self.my, "computer.json"), "w", encoding="utf-8") as f:
            json.dump(computer, f)

    def run_script(self, *args):
        """Start the script from a folder that holds nothing."""
        return subprocess.run([sys.executable, "-B", SCRIPT, *args], cwd=self.home,
                              env={**os.environ, settings.VARIABLE: self.my},
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def read(self, *parts):
        with open(os.path.join(self.folder, *parts), encoding="utf-8") as f:
            return f.read()

    def test_start_makes_the_main_file_and_keeps_it(self):
        self.assertEqual(self.run_script("start").returncode, 0)
        with open(os.path.join(self.folder, "portfolio.tex"), "a", encoding="utf-8") as f:
            f.write("% a line of the user\n")
        again = self.run_script("start")
        self.assertEqual(again.returncode, 0)
        self.assertIn("kept", again.stdout)
        self.assertIn("% a line of the user", self.read("portfolio.tex"))

    def test_project_copies_the_template_and_adds_one_line(self):
        self.run_script("start")
        self.assertEqual(self.run_script("project", "first-project").returncode, 0)
        self.assertEqual(self.run_script("project", "second").returncode, 0)
        main = self.read("portfolio.tex")
        self.assertLess(main.index("\\portfolioproject{first-project}"), main.index("\\portfolioproject{second}"))
        self.assertLess(main.index("\\portfolioproject{second}"), main.index("%% projects end"))
        with open(os.path.join(ROOT, "latex", "portfolio-project.tex"), encoding="utf-8") as f:
            self.assertEqual(self.read("projects", "second.tex"), f.read())

    def test_the_project_template_holds_each_field(self):
        with open(os.path.join(ROOT, "latex", "portfolio-project.tex"), encoding="utf-8") as f:
            commands = [line for line in f.read().splitlines() if not line.startswith("%")]
        for field in FIELDS:
            self.assertEqual(sum(field in re.findall(r"[A-Z]+", line) for line in commands), 1, field)

    def test_the_style_has_the_colours_the_header_in_two_boxes_and_the_headings_of_a_portfolio(self):
        with open(os.path.join(ROOT, "latex", "portfoliostyle.sty"), encoding="utf-8") as f:
            style = f.read()
        for part in ("\\definecolor{PrimaryBlue}{HTML}{9033C0}", "\\definecolor{AccentTeal}{HTML}{32A9BD}",
                     "\\definecolor{Yellow}{HTML}{FFFF33}", "linkcolor=TextGray,urlcolor=TextGray",
                     "\\begin{minipage}[t]{0.6\\textwidth}", "\\begin{minipage}[t]{0.38\\textwidth}",
                     "\\fontsize{24}{24}\\selectfont \\MakeUppercase{\\personname}", "\\fontsize{12}{12}\\selectfont #1",
                     "\\titlespacing*{\\section}{0pt}{2em}{1ex}", "\\titleformat{\\subsection}", "\\titleformat{\\subsubsection}",
                     "\\titleformat{\\paragraph}", "\\vspace*{-0.5ex}", "\\newcommand{\\portfolioproject}[1]{\\input{projects/#1}\\par\\vspace*{1em}}"):
            self.assertIn(part, style, part)
        self.assertNotIn("\\clearpage", style)  # a project follows the project before it on the same page
        # each value of the person comes from identity.tex: the style holds the commands, never a value
        self.assertIn("\\cvcontact", style)
        self.assertNotRegex(style, r"@|https?:|\+\d")

    def test_a_step_that_cannot_be_done_is_refused(self):
        self.assertEqual(self.run_script("project", "first").returncode, 1)  # no main file yet
        self.run_script("start")
        self.assertEqual(self.run_script("compile").returncode, 1)  # no project yet
        for name in ("Big", "a/b", "../a", "a b", "-a", ""):
            self.assertEqual(self.run_script("project", name).returncode, 1, name)
        self.assertEqual(os.listdir(os.path.join(self.folder, "projects")), [])
        self.run_script("project", "first")
        done = self.run_script("project", "first")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(self.read("portfolio.tex").count("\\portfolioproject{first}"), 1)
        self.assertNotIn(self.home, done.stderr)
        self.assertEqual(self.run_script("other").returncode, 2)

    def test_no_end_mark_adds_no_project(self):
        self.run_script("start")
        with open(os.path.join(self.folder, "portfolio.tex"), "w", encoding="utf-8") as f:
            f.write("\\documentclass{article}\n\\begin{document}\n\\end{document}\n")
        self.assertEqual(self.run_script("project", "first").returncode, 1)
        with open(os.path.join(self.folder, "portfolio.tex"), "w", encoding="utf-8") as f:
            f.write("% keep the mark %% projects end\n")  # the mark is not alone on its line
        self.assertEqual(self.run_script("project", "first").returncode, 1)
        self.assertEqual(os.listdir(os.path.join(self.folder, "projects")), [])

    @unittest.skipUnless(TOOLS, "pdflatex or pdftotext is not installed")
    def test_the_example_person_gets_a_portfolio_with_the_header_a_group_and_three_projects_on_two_pages(self):
        self.run_script("start")
        self.run_script("project", "first")
        self.run_script("project", "second")
        self.run_script("project", "third")
        done = self.run_script("compile")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("pages: 2", done.stdout)  # three projects on two pages: a project follows on the same page
        self.assertIn("not finished: 3 project file(s)", done.stdout)
        self.assertIn("not finished: the header of the main file", done.stdout)
        path = os.path.join(self.folder, "portfolio.tex")
        with open(path, encoding="utf-8") as f:
            main = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(main.replace("{LINE OF THE PORTFOLIO}", "{Projekte im Lager}")
                    .replace("\\portfolioproject{first}", "\\portfoliogroup{Lagerprojekte}\n\\portfolioproject{first}"))
        done = self.run_script("compile")
        self.assertNotIn("the header of the main file", done.stdout)
        shown = subprocess.run(["pdftotext", os.path.join(self.folder, "portfolio.pdf"), "-"],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout
        for text in ("Projekte im Lager", "LAGERPROJEKTE", "Key features:", "Technology used:", "Results:"):
            self.assertIn(text, shown)
        with open(os.path.join(self.my, "profile.json"), encoding="utf-8") as f:
            self.assertIn(json.load(f)["person"]["email"], shown)  # the contact data of the profile is in the header
        for field in FIELDS[1:]:  # the style writes the title in capital letters: it is there in each case
            self.assertIn(field, shown)
        with open(os.path.join(self.my, "profile.json"), encoding="utf-8") as f:
            self.assertIn(json.load(f)["person"]["name"].upper(), " ".join(shown.split()))  # the header has capital letters
        for name, left in (("first", "not finished: 2 project file(s)"), ("second", "not finished: 1 project file(s)"), ("third", None)):
            path = os.path.join(self.folder, "projects", name + ".tex")
            with open(path, encoding="utf-8") as f:
                head, body = f.read().split("\n\n", 1)  # the comment lines of the template name the fields in small letters
            with open(path, "w", encoding="utf-8") as f:
                f.write(head + "\n\n" + re.sub("|".join(FIELDS), lambda found: found.group().lower(), body))
            done = self.run_script("compile").stdout
            self.assertIn(left, done) if left else self.assertNotIn("not finished", done)

    @unittest.skipUnless(TOOLS, "pdflatex or pdftotext is not installed")
    def test_a_project_that_is_too_long_does_not_pass(self):
        self.run_script("start")
        self.run_script("project", "first")
        with open(os.path.join(self.folder, "projects", "first.tex"), "a", encoding="utf-8") as f:
            f.write("\\projectfield{More}{%s}\n" % ("word " * 2000))
        done = self.run_script("compile")
        self.assertEqual(done.returncode, 1)
        self.assertIn("cut text", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "portfolio.pdf")))
        path = os.path.join(self.my, "region", "de", "region.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("page_limits", {})["portfolio"] = 9
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertEqual(self.run_script("compile").returncode, 0)  # the limit of the region wins


if __name__ == "__main__":
    unittest.main()
