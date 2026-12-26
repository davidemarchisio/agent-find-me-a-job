#!/usr/bin/env python3
"""Tests of the interview guide: the skill text and the render of a guide.

- The guide of the example person compiles, on the paper of its region pack.
- The font of the guide is used only when it is installed.
- A LaTeX command in the text of a guide is printed and not run.
- The skill holds no fixed path, and each settings key that it names is a field.
- The skill holds no instruction to open the page of a person on a network.

Run: python3 scripts/test_interview_guide.py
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import interview_guide  # noqa: E402
import settings  # noqa: E402
import test_fixed_values  # noqa: E402

SKILL = ".claude/skills/interview-simulator/SKILL.md"
PERSON = os.path.join(ROOT, "examples", "person-de")
GUIDE = ("applications", "beispiel-logistik-lagerleiter", "interview-guide-2026-03-16.md")
SIZES = {"a4": (595, 842), "letter": (612, 792)}  # in points
TOOLS = all(shutil.which(tool) for tool in ("pandoc", "lualatex", "pdftotext", "pdfinfo"))
# A name of a network of people, a call of a browser tool, or a part of the address of a page of a person.
PROFILE_PAGE = re.compile("(?i)" + "|".join(("linked" + "in", r"\bxi" + r"ng\b", "tabs_" + "context", "/in/", "/details/",
                                             "logged[ -]in", "authwall")))
OPEN = re.compile(r"(?i)\b(open|read|visit|load|fetch|search|look up|go to|navigate)\b")
PAGE = re.compile(r"(?i)\bprofile page|\bpage of (a|the|each) (person|interviewer)")
NO = re.compile(r"(?i)\b(never|not|no)\b")


def skill():
    with open(os.path.join(ROOT, SKILL), encoding="utf-8") as f:
        return f.read()


def profile_page_lines(text):
    """Each line that tells an agent to open the page of a person, as its number."""
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        asks = OPEN.search(line) and PAGE.search(line) and not NO.search(line)
        if PROFILE_PAGE.search(line) or asks:
            hits.append(number)
    return hits


class SkillTest(unittest.TestCase):
    def test_the_skill_holds_no_fixed_path(self):
        self.assertEqual(test_fixed_values.found([(SKILL, skill())], test_fixed_values.allowed()), [])

    def test_each_settings_key_of_the_skill_is_a_field(self):
        keys = re.findall(r"settings\.py get ([\w.<>-]+)", skill())
        self.assertIn("profile.interview.stories", keys)
        self.assertIn("computer.folders.transcripts", keys)
        for key in keys:
            settings._split(key.replace("<pack>", "de"))  # raises on an unknown field

    def test_the_skill_has_no_instruction_to_open_a_profile_page(self):
        text = skill()
        self.assertEqual(profile_page_lines(text), [])
        self.assertIn("paste", text)
        # The search finds what it must find.
        for line in ("Read the profile page of each interviewer.", "Open the page of the person in the browser.",
                     "Their page on Linked" + "In shows the real title.", "Then open /" + "details/experience/."):
            self.assertEqual(profile_page_lines(line), [1], line)
        self.assertEqual(profile_page_lines("Never open the profile page of a person."), [])

    def test_the_stories_are_a_list_of_the_profile(self):
        with open(os.path.join(PERSON, "profile.json"), encoding="utf-8") as f:
            stories = json.load(f)["interview"]["stories"]
        self.assertTrue(stories)
        self.assertEqual(settings._checked("list", stories), stories)


class FontTest(unittest.TestCase):
    def test_the_font_is_used_only_when_it_is_installed(self):
        font = interview_guide.FONT
        self.assertEqual(interview_guide.font_arguments({"dejavu sans"}), [])
        self.assertEqual(interview_guide.font_arguments(set()), [])
        self.assertEqual(interview_guide.font_arguments({font.lower()}),
                         ["-V", "mainfont=" + font, "-V", "sansfont=" + font])


class PageTest(unittest.TestCase):
    def test_a_refusal_of_the_page_reader_is_exit_1(self):
        class Check:
            def read(self, url):
                if "refused" in url:
                    raise PermissionError("the host is on the list of hosts that are not read")
                return "the text of " + url

        self.assertEqual(interview_guide.page("https://employer.example/", Check()), "the text of https://employer.example/")
        real, interview_guide.page = interview_guide.page, lambda url: real(url, Check())
        self.addCleanup(setattr, interview_guide, "page", real)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(interview_guide.main(["page", "https://refused.example/"]), 1)
        self.assertIn("not read", err.getvalue())


@unittest.skipUnless(TOOLS, "pandoc, lualatex, pdftotext or pdfinfo is not installed")
class RenderTest(unittest.TestCase):
    def setUp(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        self.my = os.path.join(home, "my")
        shutil.copytree(PERSON, self.my)
        self.guide = os.path.join(self.my, *GUIDE)

    def render(self, path):
        return subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "interview_guide.py"), "render", path],
                              env={**os.environ, settings.VARIABLE: self.my}, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)

    def size(self, pdf):
        shown = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True, check=True).stdout
        width, height = re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", shown).groups()
        return round(float(width)), round(float(height))

    def test_the_guide_of_the_example_person_compiles_on_the_paper_of_the_pack(self):
        done = self.render(self.guide)
        self.assertEqual(done.returncode, 0, done.stderr)
        pdf = self.guide[:-3] + ".pdf"
        self.assertIn("made: " + os.path.realpath(pdf), done.stdout)
        self.assertEqual(self.size(pdf), SIZES["a4"])
        shown = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True, check=True).stdout
        self.assertIn("BeispielLogistikAG", "".join(shown.split()))  # some fonts give a space after each letter

    def test_another_paper_of_the_pack_and_a_latex_command_in_the_text(self):
        region = os.path.join(self.my, "region", "de", "region.json")
        with open(region, encoding="utf-8") as f:
            data = json.load(f)
        data["paper"] = "letter"
        with open(region, "w", encoding="utf-8") as f:
            json.dump(data, f)
        planted = os.path.join(self.my, "planted.txt")
        with open(planted, "w", encoding="utf-8") as f:
            f.write("PLANTEDFILETEXT")
        with open(self.guide, "w", encoding="utf-8") as f:
            f.write("---\ntitle: SETTINGSBLOCK\nheader-includes: \\input{" + planted + "}\n---\n\n"
                    "# Guide\n\nThree words here. \\input{" + planted + "} \\directlua{os.exit(1)}\n\n"
                    "Math one \\(\\input{" + planted + "}\\) and two \\\\(\\directlua{os.exit(1)}\\\\) and"
                    " three $\\input{" + planted + "}$ and four\n\n\\[\\input{" + planted + "}\\]\n")
        done = self.render(self.guide)
        self.assertEqual(done.returncode, 0, done.stderr)
        pdf = self.guide[:-3] + ".pdf"
        self.assertEqual(self.size(pdf), SIZES["letter"])
        shown = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True, check=True).stdout
        self.assertNotIn("PLANTEDFILETEXT", shown)
        self.assertIn("\\input", "".join(shown.split()))

    def test_a_file_outside_the_personal_folder_and_a_failed_render_leave_no_pdf(self):
        outside = os.path.join(os.path.dirname(self.my), "guide.md")
        shutil.copy(self.guide, outside)
        done = self.render(outside)
        self.assertEqual(done.returncode, 1)
        self.assertIn("not made", done.stderr)
        self.assertFalse(os.path.exists(outside[:-3] + ".pdf"))
        with open(os.path.join(self.my, "computer.json"), encoding="utf-8") as f:
            computer = json.load(f)
        computer["tools"]["pandoc"] = "no-such-program-of-the-test"
        with open(os.path.join(self.my, "computer.json"), "w", encoding="utf-8") as f:
            json.dump(computer, f)
        done = self.render(self.guide)
        self.assertEqual(done.returncode, 1)
        self.assertFalse(os.path.exists(self.guide[:-3] + ".pdf"))


if __name__ == "__main__":
    unittest.main()
