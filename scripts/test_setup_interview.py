#!/usr/bin/env python3
"""Tests of the interview of the CV step (scripts/setup_interview.py) and of the rules of a short CV.

The test session is a user with no CV file and with no job: one training only. Each test works in
an empty personal folder inside a new outer repo. The answers are invented values of the repo, and
none of them is an example answer of a question.

Run: python3 scripts/test_setup_interview.py
"""
import contextlib
import io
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
import setup_interview  # noqa: E402
import setup_start  # noqa: E402

COMMAND_FILE = os.path.join(ROOT, ".claude", "setup-text.md")
TOOLS = all(shutil.which(tool) for tool in ("pdflatex", "pdftotext"))
NAME = "Erika Musterfrau"
ANSWERS = {
    "name": NAME,
    "contact": "erika.musterfrau@beispiel-logistik.example, +49 30 23125 101",
    "training": "Ausbildung zur Kauffrau für Büromanagement, Berufskolleg Beispielstadt, 2021 to 2024",
    "languages": "Deutsch: Muttersprache",
    "skills": "Tabellen, Ablage, Telefon",
}
LATER = ("town", "certificates")
EXAMPLES = [example for examples in (*setup_interview.GERMAN_EXAMPLES.values(), *(
    row[2] for row in (*setup_interview.QUESTIONS, *setup_interview.JOB_QUESTIONS))) for example in examples]
CV = "\\documentclass[11pt]{article}\n\\usepackage{cvstyle_v2}\n\\begin{document}\n\\cvheader\n\\cvsections\n\\end{document}\n"


class Case(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.outer = os.path.join(self.top, "outer")
        self.my = os.path.join(self.outer, "my")
        os.mkdir(self.outer)
        subprocess.run(["git", "-C", self.outer, "init", "--quiet"], check=True)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(setup_start.main(["repo"]), 0)

    def run_command(self, *args, stdin=""):
        """The exit code of one command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), mock.patch("sys.stdin", io.StringIO(stdin)):
            code = setup_interview.main(list(args))
        self.out = out.getvalue()
        return code

    def saved(self):
        with open(os.path.join(self.my, "interview.json"), encoding="utf-8") as f:
            return json.load(f)

    def records(self):
        done = subprocess.run(["git", "-C", self.my, "log", "--format=%s"], capture_output=True, text=True)
        return done.stdout.splitlines()

    def interview(self):
        for key, text in ANSWERS.items():
            self.assertEqual(self.run_command("answer", key, text), 0, self.out)
        for key in LATER:
            self.assertEqual(self.run_command("later", key), 0, self.out)


class Questions(Case):
    def test_seven_fixed_questions_and_two_for_each_job(self):
        self.assertEqual((len(setup_interview.QUESTIONS), len(setup_interview.JOB_QUESTIONS)), (7, 2))
        self.assertEqual(self.run_command("questions"), 0)
        self.assertEqual(len(re.findall(r"^\w[\w.]* \[open\]", self.out, re.M)), 7)
        self.assertEqual(self.run_command("job"), 0)
        self.assertIn("job.1.what, job.1.did", self.out)
        self.run_command("questions")
        self.assertEqual(len(re.findall(r"^\w[\w.]* \[open\]", self.out, re.M)), 9)

    def test_each_answer_is_saved_and_recorded_when_it_is_given(self):
        before = len(self.records())
        self.assertEqual(self.run_command("answer", "name", NAME), 0)
        self.assertEqual(self.saved()["answers"], {"name": NAME})
        self.assertEqual(len(self.records()), before + 1)
        self.assertNotIn(NAME, "\n".join(self.records()))  # a record names the question, never the answer
        self.assertNotIn(NAME, self.out)

    def test_each_question_can_be_later_and_an_answer_ends_the_later(self):
        for key in setup_interview.KEYS:
            self.assertEqual(self.run_command("later", key), 0)
        self.assertEqual(self.saved()["later"], sorted(setup_interview.KEYS))
        self.run_command("answer", "name", NAME)
        self.assertNotIn("name", self.saved()["later"])
        self.run_command("later", "name")
        self.assertEqual(self.saved()["answers"], {})

    def test_the_examples_are_english_and_german_only_for_a_user_in_a_german_speaking_country(self):
        german = [example for examples in setup_interview.GERMAN_EXAMPLES.values() for example in examples]
        self.assertEqual(sorted(setup_interview.GERMAN_EXAMPLES),
                         sorted(row[0] for row in (*setup_interview.QUESTIONS, *setup_interview.JOB_QUESTIONS)))
        for country in ("", "GB", "BR"):  # no country yet, and a country with another language
            if country:
                settings.set("profile.person.country", country)
            self.run_command("job")
            self.assertEqual(self.run_command("questions"), 0)
            self.assertIn("Sampleford", self.out)
            for example in german:
                self.assertNotIn(example, self.out, country)
        for country in ("DE", "at"):
            settings.set("profile.person.country", country)
            self.run_command("questions")
            for example in german:
                self.assertIn(example, self.out)
            self.assertNotIn("Sampleford", self.out)

    def test_an_example_is_never_saved(self):
        for example in EXAMPLES:
            for text in (example, example.upper() + " "):
                self.assertEqual(self.run_command("answer", "name", text), 1, text)
                self.assertNotIn(example, self.out)
        self.assertFalse(os.path.exists(os.path.join(self.my, "interview.json")))

    def test_the_word_later_and_an_empty_text_are_no_answer(self):
        for text in ("later", " Later ", "", "  ", "-", "..."):
            self.assertEqual(self.run_command("answer", "name", text), 1)

    def test_a_contact_holds_an_address_or_a_number(self):
        for text in ("none", "by post"):
            self.assertEqual(self.run_command("answer", "contact", text), 1)
        for text in ANSWERS["contact"].split(", "):
            self.assertEqual(self.run_command("answer", "contact", text), 0)

    def test_a_key_that_no_question_has_is_refused(self):
        for key in ("phone", "job.1.what", "job.0.what", "job.1.pay"):
            self.assertEqual(self.run_command("answer", key, "x"), 1, key)
            self.assertEqual(self.run_command("later", key), 1, key)

    def test_a_pasted_text_is_saved_and_shown_for_the_one_read(self):
        self.assertEqual(self.run_command("paste", stdin="  "), 1)
        self.assertEqual(self.run_command("paste", stdin="Zeugnis\nBerufskolleg Musterstadt\n"), 0)
        self.run_command("answer", "name", NAME)
        self.run_command("later", "town")
        self.assertEqual(self.run_command("show"), 0)
        self.assertIn("Zeugnis\nBerufskolleg Musterstadt", self.out)
        self.assertIn(NAME, self.out)
        self.assertRegex(self.out, r"town: .*\n  later\n")
        self.assertNotIn("skills", self.out)  # a question that was not asked is not in the read

    def test_no_personal_folder_repo_saves_nothing(self):
        shutil.rmtree(os.path.join(self.my, ".git"))
        self.assertEqual(self.run_command("answer", "name", NAME), 1)
        self.assertFalse(os.path.exists(os.path.join(self.my, "interview.json")))

    def test_a_saved_file_that_is_broken_gives_a_message_with_no_path(self):
        good = {"format": 1, "text": "", "answers": {}, "later": [], "jobs": 0}
        broken = ["{", *(json.dumps({**good, **change}) for change in (
            {"answers": {"name": 1}}, {"later": [1]}, {"jobs": 10 ** 9}, {"jobs": -1}, {"jobs": True}, {"text": None}))]
        for text in broken:
            with open(os.path.join(self.my, "interview.json"), "w", encoding="utf-8") as f:
                f.write(text)
            for command in ("questions", "show", "ready", "open"):
                self.assertEqual(self.run_command(command), 1, text)
                self.assertNotIn(self.my, self.out)
                self.assertNotIn("Traceback", self.out)

    def test_a_write_leaves_no_work_file(self):
        self.run_command("answer", "name", NAME)
        self.assertEqual(sorted(name for name in os.listdir(self.my) if "interview" in name), ["interview.json"])


class End(Case):
    def test_the_interview_ends_with_a_name_one_contact_and_one_training_with_a_year(self):
        self.assertEqual(self.run_command("ready"), 1)
        self.assertEqual(self.out.count("missing:"), 3)
        self.run_command("answer", "name", NAME)
        self.run_command("answer", "contact", ANSWERS["contact"])
        self.run_command("answer", "training", "Ausbildung zur Kauffrau für Büromanagement")
        self.assertEqual(self.run_command("ready"), 1)  # a training with no year
        self.assertEqual(self.out.count("missing:"), 1)
        self.run_command("answer", "training", ANSWERS["training"])
        self.assertEqual(self.run_command("ready"), 0)

    def test_one_job_with_a_year_is_enough_too(self):
        self.run_command("answer", "name", NAME)
        self.run_command("answer", "contact", ANSWERS["contact"])
        self.run_command("job")
        self.run_command("answer", "job.1.what", "Aushilfe im Büro, Musterstadt, 2024")
        self.assertEqual(self.run_command("ready"), 0)

    def test_what_the_user_can_add_later(self):
        self.interview()
        self.run_command("job")
        self.run_command("answer", "job.1.what", "Aushilfe im Büro, Musterstadt, 2024")
        self.run_command("answer", "job.1.did", "Ablage und Telefon")
        self.assertEqual(self.run_command("open"), 0)
        lines = [line.split(":")[0] for line in self.out.splitlines()]
        self.assertEqual(lines, ["town", "certificates", "job.1.did"])
        for text in ANSWERS.values():
            self.assertNotIn(text, self.out)

    def test_for_a_user_with_a_cv_file_the_list_names_only_what_the_cv_does_not_hold(self):
        self.assertEqual(self.run_command("open"), 0)  # no interview and no CV yet: each fixed question is open
        self.assertEqual(len(self.out.splitlines()), 7)
        for name, value in (("name", NAME), ("email", "erika.musterfrau@musterfrau.example"), ("city", "Musterstadt")):
            settings.set(f"profile.person.{name}", value)
        settings.set("profile.languages.Deutsch", "Muttersprache")
        os.makedirs(settings.path("sections"))
        for name in ("experience", "education", "skills"):  # the sections that the read of the CV file wrote
            with open(os.path.join(settings.path("sections"), name + ".tex"), "w", encoding="utf-8") as f:
                f.write("\\section*{x}\n")
        self.assertEqual(self.run_command("open"), 0)
        # The CV can hold a certificate in the section of the skills, so the line does not ask if the user has one.
        self.assertEqual(self.out, "certificates: a licence, a registration or a certificate that is not on your CV yet\n")
        with open(os.path.join(settings.path("sections"), "certifications.tex"), "w", encoding="utf-8") as f:
            f.write("\\section*{x}\n")
        self.assertEqual(self.run_command("open"), 0)
        self.assertEqual(self.out, "no question is open\n")

    def test_with_little_work_history_training_comes_first(self):
        self.interview()
        self.assertEqual(self.run_command("order"), 0)
        self.assertEqual(settings.get(setup_interview.EARLY), ["education"])
        for number in (1, 2):
            self.run_command("job")
            self.run_command("answer", f"job.{number}.what", f"Aushilfe im Büro, Musterstadt, 202{number}")
        self.assertEqual(self.run_command("order"), 0)
        with self.assertRaises(settings.SettingsError):
            settings.get(setup_interview.EARLY)

    def test_a_placement_is_no_job_in_the_count_of_the_order(self):
        """A new graduate with one job and two placements: training comes first."""
        self.interview()
        self.assertEqual(self.run_command("job"), 0)
        for number in (2, 3):
            self.assertEqual(self.run_command("job", "placement"), 0)
            self.assertIn(f"placement {number}: job.{number}.what, job.{number}.did", self.out)
        for number in (1, 2, 3):
            self.run_command("answer", f"job.{number}.what", f"Station im Krankenhaus Beispielstadt, 202{number}")
        self.assertEqual(self.saved()["placements"], [2, 3])
        self.assertEqual(self.run_command("order"), 0)
        self.assertIn("training comes first", self.out)
        self.assertEqual(settings.get(setup_interview.EARLY), ["education"])
        self.run_command("open")  # a placement keeps its place on the CV and its open points
        self.assertIn("job.3.did", self.out)
        self.assertEqual(self.run_command("job", "other"), 2)
        self.run_command("job")  # a second job: the work history is no longer little
        self.run_command("answer", "job.4.what", "Pflegehelferin, Krankenhaus Beispielstadt, 2025")
        self.assertEqual(self.run_command("order"), 0)
        self.assertIn("the order of the region", self.out)

    def test_a_saved_interview_of_an_older_version_has_no_placement(self):
        self.interview()
        data = self.saved()
        del data["placements"]
        with open(os.path.join(self.my, "interview.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertEqual(self.run_command("job"), 0)
        self.assertEqual(self.saved()["placements"], [])


class Order(Case):
    def sections(self, order, early=None):
        folder = os.path.join(self.my, "region", "test")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "region.json"), "w", encoding="utf-8") as f:
            json.dump({"format": 1, "countries": ["DE"], "section_order": order}, f)
        if early:
            settings.set(setup_interview.EARLY, early)
        return re.search(r"\\def\\regionsections\{([^}]*)\}", latex_build.region_commands("test")).group(1).split(",")

    def test_an_early_section_comes_just_before_the_experience(self):
        order = ["summary", "experience", "education", "skills"]
        self.assertEqual(self.sections(order), order)
        self.assertEqual(self.sections(order, ["education"]), ["summary", "education", "experience", "skills"])

    def test_an_early_section_adds_no_section_and_needs_the_experience(self):
        self.assertEqual(self.sections(["experience", "skills"], ["education"]), ["experience", "skills"])
        self.assertEqual(self.sections(["skills", "education"], ["education"]), ["skills", "education"])
        self.assertEqual(self.sections(["experience", "education"], ["experience"]), ["experience", "education"])


@unittest.skipUnless(TOOLS, "pdflatex or pdftotext is not installed")
class Session(Case):
    """A session with no CV file, to the compiled CV. The test does the one read by hand: each line is an answer."""

    def write(self, name, text):
        place = os.path.join(self.my, name)
        os.makedirs(os.path.dirname(place), exist_ok=True)
        with open(place, "w", encoding="utf-8") as f:
            f.write(text)
        return place

    def session(self):
        self.interview()
        self.assertEqual(self.run_command("ready"), 0, self.out)
        self.assertEqual(self.run_command("order"), 0, self.out)
        shutil.copytree(os.path.join(ROOT, "regions", "de"), os.path.join(self.my, "region", "de"))
        settings.set("profile.regions", ["de"])
        settings.set("profile.person.name", ANSWERS["name"])
        email, phone = ANSWERS["contact"].split(", ")
        settings.set("profile.person.email", email)
        esc = latex_build.escape
        self.write("identity.tex", "\\newcommand{\\personname}{%s}\n\\newcommand{\\personphone}{%s}\n\\newcommand{\\personemail}{%s}\n"
                   % (esc(ANSWERS["name"]), esc(phone), esc(email)))
        title, where, dates = ANSWERS["training"].split(", ")
        self.write("sections/education.tex", "\\section*{Ausbildung}\n\n\\textbf{%s} \\hfill %s\\\\\n%s\n" % (esc(title), esc(dates), esc(where)))
        self.write("sections/skills.tex", "\\section*{Kenntnisse}\n\n%s\\\\\n%s\n" % (esc(ANSWERS["skills"]), esc(ANSWERS["languages"])))
        return latex_build.build(self.write("cv.tex", CV))

    def test_the_session_ends_with_a_compiled_cv_of_less_than_one_page(self):
        pdf, pages = self.session()
        self.assertEqual(pages, 1)
        shown = subprocess.run(["pdftotext", "-bbox", pdf, "-"], capture_output=True, text=True, check=True).stdout
        height = float(re.search(r'<page width="[\d.]+" height="([\d.]+)"', shown).group(1))
        words = re.findall(r'yMax="([\d.]+)">([^<]*)</word>', shown)
        lowest = max(float(value) for value, word in words if not word.isdigit())  # a number alone: the page number
        self.assertLess(lowest, height / 2)  # the text ends in the upper half: the limit is no target
        text = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True, check=True).stdout.casefold()
        self.assertLess(text.index("ausbildung"), text.index("kenntnisse"))
        self.assertNotIn("berufserfahrung", text)  # no job was given: the CV has no section for one

    def test_no_example_answer_is_in_the_personal_folder(self):
        pdf, _ = self.session()
        texts = [subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True, check=True).stdout,
                 subprocess.run(["git", "-C", self.my, "log", "-p", "--all"], capture_output=True, text=True, check=True).stdout]
        for folder, names, files in os.walk(self.my):
            names[:] = [name for name in names if name != ".git"]
            for name in files:
                with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                    texts.append(f.read())
        self.assertGreater(len(texts), 6)
        for example in EXAMPLES:
            for text in texts:
                self.assertNotIn(example.casefold(), text.casefold())
        for text in ANSWERS.values():  # the comparison finds a text that is there
            self.assertTrue(any(text in found for found in texts[2:]), text)


class CommandText(unittest.TestCase):
    def test_the_setup_command_holds_the_interview_and_the_rules_of_a_short_cv(self):
        with open(COMMAND_FILE, encoding="utf-8") as f:
            text = f.read()
        for words in ("### The interview: a user with no CV file", "7 fixed questions, and 2 for each job",
                      "Never save an example", "Do not ask a second time", "### A short CV is normal",
                      "The page count is a limit, not a target", "Never add content to a short CV",
                      "The summary uses given facts only", "training comes first",
                      "setup_interview.py job placement", "A placement is no job in this count"):
            self.assertIn(words, text)
        for command in re.findall(r"python3 scripts/setup_interview\.py (\w+)", text):
            self.assertIn(f"setup_interview.py {command}", setup_interview.__doc__)


if __name__ == "__main__":
    unittest.main()
