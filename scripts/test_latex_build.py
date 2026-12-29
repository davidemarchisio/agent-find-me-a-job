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
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import latex_build  # noqa: E402
import settings  # noqa: E402
import setup_cv  # noqa: E402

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
        for word in ("MAX MUSTERMANN", "Musterstadt, Deutschland", "BERUFSERFAHRUNG", "Schichtführer", "KENNTNISSE"):
            self.assertIn(word, text)
        self.assertNotIn("Musterstraße", text)  # the header of the pack for Germany prints no street
        self.assertLess(text.index("BERUFSERFAHRUNG"), text.index("AUSBILDUNG"))
        self.assertIn("Musterstadt, " + self.german_date(), self.shown("cover-letter.pdf"))

    @staticmethod
    def german_date():
        """The date of today as a German letter writes it: the day, the month as a word, the year."""
        today = datetime.date.today()
        months = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
                  "November", "Dezember")
        return f"{today.day}. {months[today.month - 1]} {today.year}"

    def tool(self, *args):
        return subprocess.run([sys.executable, "-B", SCRIPT, *args], cwd=self.home, env={**os.environ, settings.VARIABLE: self.my},
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def test_a_style_of_the_personal_folder_is_used_in_place_of_the_shared_one_and_the_compile_says_so(self):
        self.assertEqual(self.compile("cv.tex").stdout.splitlines()[1], "style: the shared files of the system")
        own = os.path.join(self.my, "latex", "cvstyle_v2.sty")
        done = self.tool("own", "cvstyle_v2.sty")
        self.assertEqual((done.returncode, done.stdout.strip()),
                         (0, f"copied: {own}. Each compile uses it in place of the shared file"))
        with open(own, encoding="utf-8") as f, open(os.path.join(ROOT, "latex", "cvstyle_v2.sty"), encoding="utf-8") as shared:
            self.assertEqual(f.read(), shared.read())
        with open(own, "a", encoding="utf-8") as f:
            f.write("\\AtBeginDocument{Eigener Kopf}\n")  # the change of this user
        self.assertIn("kept, it was there", self.tool("own", "cvstyle_v2.sty").stdout)  # the change stays
        result = self.compile("cv.tex")
        self.assertEqual((result.returncode, result.stdout.splitlines()[1]),
                         (0, "style: own files of the personal folder, in place of the shared ones: cvstyle_v2.sty"))
        self.assertIn("Eigener Kopf", self.shown("cv.pdf"))
        self.assertEqual([name for name in os.listdir(self.folder) if name.endswith(".fls")], [])
        for name in ("nothing.sty", "../scripts/scan.py", "sections"):
            self.assertEqual(self.tool("own", name).returncode, 1, name)
        with open(os.path.join(ROOT, "latex", "cvstyle_v2.sty"), encoding="utf-8") as shared:
            self.assertNotIn("Eigener Kopf", shared.read())

    def test_the_template_of_the_personal_folder_is_the_one_to_copy(self):
        # the example person has an own template of the CV, and no own template of the letter
        self.assertEqual(self.tool("template", "cv.tex").stdout.strip(), os.path.join(self.my, "latex", "cv.tex"))
        self.assertEqual(self.tool("template", "latex/cv.tex").stdout.strip(), os.path.join(self.my, "latex", "cv.tex"))
        self.assertEqual(self.tool("template", "cover-letter.tex").stdout.strip(), os.path.join(ROOT, "latex", "cover-letter.tex"))
        self.assertEqual(self.tool("template", "nothing.tex").returncode, 1)
        shutil.copy(os.path.join(self.my, "latex", "cv.tex"), os.path.join(self.folder, "cv.tex"))
        self.assertEqual(self.compile("cv.tex").returncode, 0)  # the own template compiles

    def test_a_letter_has_the_date_and_the_hyphenation_of_its_own_language(self):
        with open(os.path.join(ROOT, "latex", "cover-letter.tex"), encoding="utf-8") as f:
            template = f.read().replace("PROBLEM PARAGRAPH", 'A sign "a stays as it is.')
        self.assertEqual(template.count("\n%\\newcommand{\\documentlanguage}{english}\n"), 1)
        today = datetime.date.today()
        self.write("cover-letter.tex", template)  # no line for the language: the language of the region, German
        self.assertEqual(self.compile("cover-letter.tex").returncode, 0)
        text = self.shown("cover-letter.pdf")
        self.assertIn("Musterstadt, " + self.german_date(), text)
        self.assertIn("ä stays", text)  # with German, the sign before the letter is a short form of LaTeX
        self.write("cover-letter.tex", template.replace("\n%\\newcommand{\\documentlanguage}", "\n\\newcommand{\\documentlanguage}"))
        self.assertEqual(self.compile("cover-letter.tex").returncode, 0)
        text = self.shown("cover-letter.pdf")
        self.assertIn(f"Musterstadt, {today:%B} {today.day}, {today.year}", text)
        self.assertNotIn("ä stays", text)
        with open(os.path.join(ROOT, "latex", "cv.tex"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("\n%\\newcommand{\\documentlanguage}{english}\n"), 1)

    def test_the_letter_has_the_subject_then_the_date_then_a_bold_salutation_and_the_example_differs_only_in_its_text(self):
        with open(os.path.join(ROOT, "latex", "cover-letter.tex"), encoding="utf-8") as f:
            template = f.read()
        places = [template.index(part) for part in (
            "\\cvheader\n\n\\vspace{1.5em}", "\\textbf{SUBJECT}\\\\[2.5em]", "\\personcity, \\today", "\\vspace{1.8em}",
            "\\textbf{SALUTATION}\n\n\\vspace{0.6em}", "PROBLEM PARAGRAPH\n\n\\vspace{0.5em}", "FIT PARAGRAPH\n\n\\vspace{0.5em}",
            "VALUE PARAGRAPH\n\n\\vspace{0.5em}", "CLOSE PARAGRAPH", "\\vspace{1.5em}\nCLOSING\\\\[1ex]\n\\personname")]
        self.assertEqual(places, sorted(places))
        for gone in ("EMPLOYER", "CONTACT PERSON", "regiondate"):
            self.assertNotIn(gone, template)

        def shape(text):  # the lines that are no comment, with one line for each text
            lines = [line for line in text.splitlines() if not re.match(r"%(?!%)", line)]
            return re.sub(r"\n{2,}", "\n\n", "\n".join(lines)).strip()
        pattern = re.escape(shape(template))
        for word in sorted(("SUBJECT", "SALUTATION", "CLOSING", "PROBLEM PARAGRAPH", "FIT PARAGRAPH", "VALUE PARAGRAPH",
                            "CLOSE PARAGRAPH"), key=len, reverse=True):
            pattern = pattern.replace(re.escape(word), r"[^\n\\]+(?:\n[^\n\\]+)*")
        with open(os.path.join(PERSON, *APPLICATION, "cover-letter.tex"), encoding="utf-8") as f:
            example = f.read()
        self.assertRegex(shape(example), "^" + pattern + "$")

    def test_templates_compile_for_the_person(self):
        for name in ("cv.tex", "cover-letter.tex"):
            shutil.copy(os.path.join(ROOT, "latex", name), os.path.join(self.folder, name))
            self.assertEqual(self.compile(name).returncode, 0, name)
        self.assertIn("MAX MUSTERMANN", self.shown("cover-letter.pdf"))

    def test_identity_with_few_values_compiles_with_no_empty_line(self):
        with open(os.path.join(self.my, "identity.tex"), "w", encoding="utf-8") as f:
            f.write("\\newcommand{\\personname}{Max Mustermann}\n\\newcommand{\\personcity}{Musterstadt}\n")
        for style in ("cvstyle", "cvstyle_v2"):
            self.write("short.tex", SHORT.replace("{cvstyle}", "{%s}" % style) % "Text")
            result = self.compile("short.tex", "--pages", "1")
            self.assertEqual(result.returncode, 0, style + ": " + result.stderr)
            lines = [line.strip() for line in self.shown("short.pdf").splitlines() if line.strip()]
            self.assertIn("Musterstadt", lines, style)  # the city alone: no comma of a missing street before it

    def identity(self, person):
        """Make identity.tex of the copy from a profile with these values of the person."""
        path = os.path.join(self.my, "profile.json")
        with open(path, encoding="utf-8") as f:
            profile = json.load(f)
        profile["person"] = {"name": "Max Mustermann", "country": "DE", "city": "Musterstadt", **person}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(profile, f)
        with mock.patch.dict(os.environ, {settings.VARIABLE: self.my}):
            text = setup_cv.identity_text()
        with open(os.path.join(self.my, "identity.tex"), "w", encoding="utf-8") as f:
            f.write(text)

    @unittest.skipUnless(shutil.which("pdfinfo"), "pdfinfo is not installed")
    def test_each_optional_line_of_the_header_shows_in_both_styles_and_an_empty_field_shows_nothing(self):
        values = {"phone": "+49 30 23125 000", "email": "max.mustermann@mustermann.example",
                  "linkedin": "https://www.linkedin.com/in/max-mustermann-example/",
                  "github": "github.com/max_mustermann-example",
                  "website": "www.mustermann.example/lager~1?a=1&b=2#top",
                  "extra": ["Portfolio & Proben: 100 %", "Zweite Zeile"]}
        shown = {"phone": ["+49 30 23125 000"], "email": ["max.mustermann@mustermann.example"],
                 "linkedin": ["linkedin.com/in/max-mustermann-example"], "github": ["github.com/max_mustermann-example"],
                 "website": ["mustermann.example/lager~1?a=1&b=2#top"], "extra": values["extra"],
                 "place": ["Musterstadt, Deutschland"]}
        links = {"linkedin": "https://www.linkedin.com/in/max-mustermann-example/",
                 "github": "https://github.com/max_mustermann-example",
                 "website": "https://www.mustermann.example/lager~1?a=1&b=2#top"}
        for style in ("cvstyle", "cvstyle_v2"):
            self.write("short.tex", SHORT.replace("{cvstyle}", "{%s}" % style) % "Text")
            for empty in (None, *values):
                with self.subTest(style=style, empty=empty):
                    self.identity({name: value for name, value in values.items() if name != empty})
                    result = self.compile("short.tex", "--pages", "1")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    lines = [line.strip() for line in self.shown("short.pdf").splitlines() if line.strip()]
                    # the order of the header: the email, LinkedIn, the phone, the place, then the other lines
                    want = [line for name in ("email", "linkedin", "phone", "place", "github", "website", "extra")
                            if name != empty for line in shown[name]]
                    self.assertEqual([line for line in lines if line in want], want)
                    for name in ([empty] if empty else []):
                        for line in shown[name]:
                            self.assertNotIn(line, "\n".join(lines))
                    urls = subprocess.run(["pdfinfo", "-url", os.path.join(self.folder, "short.pdf")],
                                          capture_output=True, text=True, check=True).stdout.split()
                    # the first style prints an address of the web as a link; the second style prints plain text
                    self.assertEqual([url for url in urls if ":" in url],
                                     [link for name, link in links.items() if name != empty and style == "cvstyle"])

    def test_the_date_of_an_employment_stays_on_one_line_in_both_styles(self):
        date = "Januar 2014 bis Dezember 2019"
        for style in ("cvstyle", "cvstyle_v2"):
            # each length of the employer puts the end of the line at another word of the date
            roles = "\n\n".join("\\cvrole{Lagerleiter}{Musterlager GmbH, %sMusterstadt}{%s}" % ("Probe Spedition KG, " * 2 + "x" * n + " ", date)
                                for n in range(1, 40, 2))
            self.write("short.tex", SHORT.replace("{cvstyle}", "{%s}" % style) % roles)
            result = self.compile("short.tex", "--pages", "2")
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = self.shown("short.pdf").splitlines()
            with self.subTest(style=style):
                self.assertEqual(sum(date in line for line in lines), 20)
                self.assertTrue(any(line.strip() == "| " + date for line in lines))  # the whole date moved to the next line

    def test_the_header_has_the_name_in_capital_letters_and_the_street_only_when_the_region_asks_for_it(self):
        path = os.path.join(self.my, "region", "de", "region.json")
        with open(path, encoding="utf-8") as f:
            pack = json.load(f)
        self.assertEqual(pack["rules"]["photo_personal_data"]["values"]["address"], "city")  # the pack for Germany
        for name in sorted(os.listdir(os.path.join(ROOT, "regions"))):  # no shipped pack prints a street in the header
            if os.path.isfile(os.path.join(ROOT, "regions", name, "region.json")):
                with open(os.path.join(ROOT, "regions", name, "region.json"), encoding="utf-8") as f:
                    values = json.load(f).get("rules", {}).get("photo_personal_data", {}).get("values", {})
                self.assertIn(values.get("address"), ("city", None), name)
        for style in ("cvstyle", "cvstyle_v2"):
            self.write("short.tex", SHORT.replace("{cvstyle}", "{%s}" % style) % "Text")
            for address in ("full", "city", None):
                with self.subTest(style=style, address=address):
                    pack["rules"]["photo_personal_data"].pop("values", None)
                    if address:
                        pack["rules"]["photo_personal_data"]["values"] = {"address": address}
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(pack, f)
                    self.assertEqual(self.compile("short.tex", "--pages", "1").returncode, 0)
                    lines = [line.strip() for line in self.shown("short.pdf").splitlines() if line.strip()]
                    self.assertIn("MAX MUSTERMANN", lines)
                    self.assertNotIn("Max Mustermann", "\n".join(lines))
                    if address == "full":
                        self.assertLess(lines.index("Musterstraße 12"), lines.index("12345 Musterstadt, Deutschland"))
                    else:
                        self.assertIn("Musterstadt, Deutschland", lines)
                        self.assertNotIn("Musterstraße", "\n".join(lines))
                        self.assertNotIn("12345", "\n".join(lines))

    def test_each_pdf_gets_a_copy_with_a_name_of_the_person_the_employer_and_the_role(self):
        for name in ("cv.pdf", "cover-letter.pdf"):
            with open(os.path.join(self.folder, name), "wb") as f:
                f.write(b"%PDF " + name.encode())
        done = subprocess.run([sys.executable, "-B", SCRIPT, "named", self.folder, "--company", "Beispiel Logistik AG",
                               "--role", 'Lagerleiter (m/w/d): Süd/Nord? <"*|\\>'], cwd=self.home, capture_output=True,
                              text=True, env={**os.environ, settings.VARIABLE: self.my}, stdin=subprocess.DEVNULL)
        names = ["CV_Max_Mustermann_Beispiel_Logistik_AG_Lagerleiter_m_w_d_Süd_Nord.pdf",
                 "Anschreiben_Max_Mustermann_Beispiel_Logistik_AG_Lagerleiter_m_w_d_Süd_Nord.pdf"]
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout.splitlines(), [os.path.join(self.folder, name) for name in names])
        for plain, name in zip(("cv.pdf", "cover-letter.pdf"), names):  # the plain file stays, and the copy is equal
            with open(os.path.join(self.folder, plain), "rb") as old, open(os.path.join(self.folder, name), "rb") as new:
                self.assertEqual(old.read(), new.read())
        with mock.patch.dict(os.environ, {settings.VARIABLE: self.my}):
            long = latex_build.named(self.folder, "A" * 300, "../../etc: " + "b" * 300)
        for name in long.values():  # a long text is cut, and no sign of a path stays
            self.assertRegex(name, r"^(CV|Anschreiben)_Max_Mustermann_A{40}_etc_b{36}\.pdf$")
        # the name of the letter follows the language of the letter: its own line, if not the language of the region
        place = os.path.join(self.folder, "cover-letter.tex")
        with open(place, encoding="utf-8") as f:
            tex = f.read()
        own = "\\newcommand{\\documentlanguage}{%s}\n"
        for first, start in ((own % "english", "Cover_Letter_"), (own % "italian", "Lettera_di_"), (own % "finnish", "Cover_Letter_"),
                             ("%" + own % "english", "Anschreiben_"), ("", "Anschreiben_")):
            with open(place, "w", encoding="utf-8") as f:
                f.write(first + tex)
            with mock.patch.dict(os.environ, {settings.VARIABLE: self.my}):
                self.assertTrue(latex_build.names("A", "B", self.folder)["cover-letter.pdf"].startswith(start), first)
        # a compile after a correction makes each named copy of its document again: no old copy reaches an employer
        with open(os.path.join(self.folder, "cv.pdf"), "wb") as f:
            f.write(b"%PDF corrected")
        self.assertEqual(latex_build.again(os.path.join(self.folder, "cv.pdf")), sorted([names[0], long["cv.pdf"]]))
        for name, text in ((names[0], b"%PDF corrected"), (names[1], b"%PDF cover-letter.pdf")):
            with open(os.path.join(self.folder, name), "rb") as f:
                self.assertEqual(f.read(), text)
        self.assertEqual(latex_build.again(os.path.join(self.my, "cv.pdf")), [])  # the master CV has no named copy
        os.remove(os.path.join(self.folder, "cv.pdf"))
        os.remove(os.path.join(self.folder, "cover-letter.pdf"))
        done = subprocess.run([sys.executable, "-B", SCRIPT, "named", self.folder, "--company", "A", "--role", "B"],
                              capture_output=True, text=True, env={**os.environ, settings.VARIABLE: self.my})
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("no PDF", done.stderr)

    def test_the_header_has_the_lengths_of_its_two_forms(self):
        with open(os.path.join(ROOT, "latex", "cvstyle.sty"), encoding="utf-8") as f:
            first = f.read()
        with open(os.path.join(ROOT, "latex", "cvstyle_v2.sty"), encoding="utf-8") as f:
            second = f.read()
        for length in ("\\vspace{1.0em}", "\\\\[0.7em]", "\\vspace{0.9em}", "\\vspace*{-0.2em}"):
            self.assertIn(length, first)
        self.assertIn("\\vspace*{0.35em}", second)
        self.assertNotIn("mailto", first)  # the email is plain text
        # the first style: a web address of the contact data is a link in the blue of a link. The second: plain text
        self.assertIn("\\hypersetup{colorlinks=true,linkcolor=PrimaryBlue,urlcolor=PrimaryBlue,", first)
        self.assertNotIn("urlcolor=TextGray", first)
        self.assertIn("\\newcommand{\\cv@link}[2]{\\href{#1}{#2}}", first)
        self.assertIn("\\renewcommand{\\cv@link}[2]{#2}", second)

    def test_one_application_shows_its_own_line_below_the_name_and_the_other_ones_the_line_of_the_profile(self):
        self.identity({"tagline": "Lagerleitung"})
        for style in ("cvstyle", "cvstyle_v2"):
            short = SHORT.replace("{cvstyle}", "{%s}" % style) % "Text"
            self.write("short.tex", short)
            self.assertEqual(self.compile("short.tex", "--pages", "1").returncode, 0, style)
            self.assertIn("Lagerleitung", self.shown("short.pdf"), style)
            self.write("short.tex", short.replace("\\cvheader", "\\cvtagline{Schichtplanung \\& Versand}\n\\cvheader"))
            self.assertEqual(self.compile("short.tex", "--pages", "1").returncode, 0, style)
            text = self.shown("short.pdf")
            self.assertIn("Schichtplanung & Versand", text, style)
            self.assertNotIn("Lagerleitung", text, style)
        for name in ("cv.tex", "cover-letter.tex"):  # the line of the template, with its sign % removed
            with open(os.path.join(ROOT, "latex", name), encoding="utf-8") as f:
                template = f.read()
            self.assertEqual(template.count("\n%\\cvtagline{"), 1, name)
            self.write(name, template.replace("\n%\\cvtagline{LINE BELOW THE NAME}", "\n\\cvtagline{Versand}"))
            self.assertEqual(self.compile(name).returncode, 0, name)
            text = self.shown(name[:-4] + ".pdf")
            self.assertIn("Versand", text, name)
            self.assertNotIn("Lagerleitung", text, name)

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
        for word in ("FULANO DE TAL", "EXPERIÊNCIA PROFISSIONAL", "Contábil Modelo Ltda"):
            self.assertIn(word, text)
        self.assertNotIn("Rua Exemplo", text)  # the pack has no rule that asks for the street

    def test_a_letter_with_a_shipped_pack_that_names_no_language_has_the_date_of_the_language_of_the_user(self):
        shutil.copytree(os.path.join(ROOT, "regions", "it"), os.path.join(self.my, "region", "it"))
        self.profile(lambda data: data.update(regions=["it"], document_language="Italiano"))
        shutil.copy(os.path.join(ROOT, "latex", "cover-letter.tex"), os.path.join(self.folder, "cover-letter.tex"))
        result = self.compile("cover-letter.tex")
        self.assertEqual(result.returncode, 0, result.stderr)
        today = datetime.date.today()
        month = ("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre").split()[today.month - 1]
        self.assertRegex(self.shown("cover-letter.pdf"), rf"Musterstadt, {today.day}\S* {month} {today.year}")
        with mock.patch.dict(os.environ, {settings.VARIABLE: self.my}):
            self.assertTrue(latex_build.names("A", "B", self.folder)["cover-letter.pdf"].startswith("Lettera_di_"))

    def test_a_cv_ends_with_the_line_of_the_region_in_its_language_and_with_none_when_the_region_names_none(self):
        consent = "Autorizzo il trattamento dei miei dati personali"
        shutil.copy(os.path.join(ROOT, "latex", "cv.tex"), os.path.join(self.folder, "cv.tex"))
        self.assertEqual(self.compile("cv.tex").returncode, 0)
        self.assertNotIn("Autorizzo", self.shown("cv.pdf"))  # the pack for Germany has no such rule
        shutil.copytree(os.path.join(ROOT, "regions", "it"), os.path.join(self.my, "region", "it"))
        self.profile(lambda data: data.update(regions=["it"], document_language="Italiano"))
        for language, line in ((None, consent), ("english", "I authorise the processing of my personal data"), ("french", None)):
            with open(os.path.join(ROOT, "latex", "cv.tex"), encoding="utf-8") as f:
                text = f.read()
            self.write("cv.tex", text.replace("%\\newcommand{\\documentlanguage}{english}",
                                              f"\\newcommand{{\\documentlanguage}}{{{language}}}") if language else text)
            result = self.compile("cv.tex")
            self.assertEqual(result.returncode, 0, result.stderr)
            last = " ".join(self.shown("cv.pdf").split())[-160:]
            (self.assertIn(line, last) if line else self.assertNotIn("196/2003", last))
        shutil.copy(os.path.join(ROOT, "latex", "cover-letter.tex"), os.path.join(self.folder, "cover-letter.tex"))
        self.assertEqual(self.compile("cover-letter.tex").returncode, 0)
        self.assertNotIn(consent, self.shown("cover-letter.pdf"))

    def profile(self, action):
        path = os.path.join(self.my, "profile.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        action(data)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_region_with_no_value_for_latex_compiles(self):
        self.profile(lambda data: data.pop("document_language"))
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
        today = datetime.date.today()  # with no language of the region and of the user: English, and its form of the date
        self.assertIn(f"{today:%B} {today.day}, {today.year}", self.shown("cover-letter.pdf"))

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

    def test_the_pack_for_germany_has_seven_sections_in_a_fixed_order_and_no_page_limit_for_the_cv(self):
        order = ["summary", "differentiators", "experience", "education", "certifications", "languages", "skills"]
        for path in (os.path.join(ROOT, "regions", "de", "region.json"), os.path.join(self.my, "region", "de", "region.json")):
            with open(path, encoding="utf-8") as f:
                pack = json.load(f)
            self.assertEqual(pack["section_order"], order)
            self.assertEqual(pack["page_limits"], {"cover-letter": "1"})
        names = order + ["volunteering", "education-extended", "certifications-extended", "languages-1line"]
        for name in names:  # each section and each variant has its empty file, so a CV can load it
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "latex", "sections", name + ".tex")), name)
        self.write("cv.tex", SHORT % "One.\\newpage Two.\\newpage Three.")
        result = self.compile("cv.tex")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertIn("pages: 3", result.stdout)
        # the differentiators are on the first page, before the experience
        self.write(os.path.join("sections", "differentiators.tex"), "\\section*{Besonderheiten}\nErste Seite.\n")
        shutil.copy(os.path.join(ROOT, "latex", "cv.tex"), os.path.join(self.folder, "cv.tex"))
        self.assertEqual(self.compile("cv.tex").returncode, 0)
        text = self.shown("cv.pdf")
        self.assertLess(text.index("BESONDERHEITEN"), text.index("BERUFSERFAHRUNG"))

    def test_page_count_is_a_limit(self):
        self.region("page_limits", {"cv": "3", "cover-letter": "1"})
        self.write("cv.tex", SHORT % "Half a page.")
        result = self.compile("cv.tex")  # the region permits 3 pages
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("pages: 1", result.stdout)
        self.write("cv.tex", SHORT % "One.\\newpage Two.")
        self.assertEqual(self.compile("cv.tex", "--pages", "2").returncode, 0)
        result = self.compile("cv.tex", "--pages", "1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("2 pages, the limit is 1", result.stderr)

    def test_a_long_master_cv_is_cut_to_the_page_limit_of_the_pack_by_text_only(self):
        self.region("page_limits", {"cv": "2", "cover-letter": "1"})
        jobs = (("Lagerleiter", "Musterlager GmbH, Musterstadt", "seit 2019"),
                ("Schichtführer Lager", "Probe Spedition KG, Musterstadt", "2014 bis 2019"),
                ("Fachkraft für Lagerlogistik", "Probe Spedition KG, Musterstadt", "2012 bis 2014"))

        def experience(lines):  # each employment with this number of lines, in the form of a section of the system
            return "\\section*{Berufserfahrung}\n\n" + "".join(
                "\\cvrole{%s}{%s}{%s}\n\\begin{itemize}\n%s\\end{itemize}\n\n\\vspace{0.3em}\n\n" % (*job, "".join(
                    "  \\item \\textbf{Aufgabe} Nummer %d im Lager mit Wareneingang, Kommissionierung und Versand\n" % n
                    for n in range(1, lines + 1))) for job in jobs)
        with open(os.path.join(self.my, "sections", "experience.tex"), "w", encoding="utf-8") as f:
            f.write(experience(60))  # the master of the career: a long CV
        os.remove(os.path.join(self.folder, "sections", "experience.tex"))  # no cut yet: the application shows the master
        with open(os.path.join(self.folder, "cv.tex"), encoding="utf-8") as f:
            before = f.read()
        result = self.compile("cv.tex")
        found = re.search(r"(\d+) pages, the limit is 2", result.stderr)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertGreaterEqual(int(found.group(1)), 4, result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "cv.pdf")))
        # the cut: a copy of the section with fewer lines. Each employment stays, and no file of the look changes
        self.write(os.path.join("sections", "experience.tex"), experience(8))
        result = self.compile("cv.tex")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertRegex(result.stdout, r"pages: [12]\b")
        text = " ".join(self.shown("cv.pdf").split())
        for title, employer, dates in jobs:
            self.assertIn(dates, text, title)
        self.assertEqual(text.count("Nummer 8 im Lager"), 3)
        with open(os.path.join(self.folder, "cv.tex"), encoding="utf-8") as f:
            self.assertEqual(f.read(), before)
        with open(os.path.join(ROOT, ".claude", "skills", "application-tailor", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        # the two sentences of the skill about a CV that is too long say the same thing as the rule of the system
        self.assertEqual(skill.count("cut text. Never change a margin or a font size to make it fit"), 2)
        self.assertNotIn("Never cut a line to reach a count of pages", skill)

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
