#!/usr/bin/env python3
"""Tests of the README and of docs/details.md: the table of states, the sentences that the details must hold,
the one section that the scan excuses, the short sentences of the README and its translations.

A row of the table of states has four cells: the part, the system, the state, the proof. The state is
one of STATES. A row with the state "tested" names a test file that exists. Each file that a row
names exists. A row with another state needs no test: its state says that no test proves it.

Run: python3 scripts/test_readme.py
"""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATES = ("tested", "built, not tested", "built, not tested live", "not in this version")
DETAILS = "docs/details.md"  # the full text behind the short README
TABLE = "## What works in this version"
SOURCES = "The five sources whose terms forbid automated reading"
MUST = (
    "The scripts need one agent program for their model calls",
    "The default is Claude Code",
    "Another program: built, not tested",
    "goes to the model provider",
    "The session logs of Claude Code hold the text of your CV",
    "Share the link, never the folder.",
    "Never send the folder or a run log.",
    "No region of this version is called \"ready\"",
    "Latin letters only",
    "macOS",
    "Windows with no WSL",
    "project is not connected with these sites",
    "Indeed's own connector",
    "https://www.arbeitnow.com/",
    "Remotive",
    "Himalayas",
    "Adzuna",
    "freehire.me is for your own search only",
    "EURES / ELA",
    "not legal advice",
)


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def section(text, heading):
    """The lines below a heading, up to the next heading of the same level or a higher one."""
    level, kept = heading.count("#"), None
    for line in text.splitlines():
        marks = re.match(r"(#+)\s", line)
        if kept is not None and marks and len(marks.group(1)) <= level:
            break
        if kept is not None:
            kept.append(line)
        if line.strip() == heading:
            kept = []
    return kept or []


def rows(text):
    """The rows of the table of states, with no head row."""
    lines = [line for line in section(text, TABLE) if line.startswith("|")]
    cells = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
    return [row for row in cells[2:]]


class Readme(unittest.TestCase):
    def setUp(self):
        self.text = read(DETAILS)

    def test_each_row_has_one_of_the_four_states(self):
        table = rows(self.text)
        self.assertGreater(len(table), 20)
        for row in table:
            self.assertEqual(len(row), 4, row)
            self.assertIn(row[2], STATES, row)
        for state in STATES:
            self.assertIn(state, [row[2] for row in table])

    def test_each_tested_row_names_a_test_that_exists(self):
        for row in rows(self.text):
            files = re.findall(r"`([^`]+)`", row[3])
            for path in files:
                if not path.startswith("optional/"):  # the base install passes with that folder deleted
                    self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)
            tests = [path for path in files if os.path.basename(path).startswith("test_") or path.startswith("optional/")]  # the folder holds its tests
            if row[2] == "tested":
                self.assertTrue(tests, row)

    def test_the_readers_of_the_five_sources_name_the_day_of_their_live_test(self):
        part = [row for row in rows(self.text) if "optional" in row[0].lower()]
        self.assertTrue(part)
        for row in part:
            self.assertEqual(row[2], "tested")
            self.assertRegex(row[3], r"One live search for each reader on \d{4}-\d\d-\d\d")
        body = "\n".join(section(self.text, f"## {SOURCES}"))
        self.assertIn("on by default", body)
        self.assertIn("You can switch each reader off", body)
        for name in ("LinkedIn", "Indeed", "Glassdoor", "XING", "Bundesagentur für Arbeit"):
            part = "\n".join(section(body, f"### {name}"))
            self.assertRegex(part, r"Reader: .*on by default", name)
            self.assertRegex(part, r"Tested live on \d{4}-\d\d-\d\d: \d+ (?:ads|leads)", name)  # or "Blocked on" with the day

    def test_the_install_prompt_names_the_repo_and_the_install_file_and_fits_on_a_phone(self):
        repo = re.search(r"\(https://github\.com/(\S+)\)", read("LICENSE").splitlines()[0]).group(1)
        prompts = re.findall(r"^```\n(.+?)\n```$", "\n".join(section(read("README.md"), "## Install")), re.M | re.S)
        self.assertEqual(len(prompts), 1)
        self.assertIn(repo, prompts[0].splitlines())
        self.assertIn("INSTALL-FOR-AGENTS.md", prompts[0])
        self.assertIn("into my home folder", prompts[0])  # the agent can be open in another project
        for line in prompts[0].splitlines():
            self.assertLessEqual(len(line), 40, line)  # GitHub does not wrap a code block

    def test_the_details_hold_each_sentence_that_it_must(self):
        for words in MUST:
            self.assertIn(words, self.text)

    def test_what_is_sent_with_no_question_is_said_with_the_four_values_that_switch_it_off(self):
        line = next(line for line in self.text.splitlines() if line.startswith("- **The application command sends an application"))
        for value in ("profile.apply.submit", "profile.apply.consent", "profile.apply.accounts", "profile.email.send"):
            self.assertIn(f"`{value}`", line)
        self.assertIn("on by default", line)
        for path in ("README.md", DETAILS, "docs/limits-cost-privacy.md"):  # no text promises a question that the command does not ask
            for words in ("your yes for that one submission", "your yes to that one email",
                          "Nothing else leaves your computer without your yes"):
                self.assertNotIn(words, read(path), path)

    def test_the_duty_line_of_himalayas_names_each_pack_that_holds_it(self):
        line = next(line for line in self.text.splitlines() if line.startswith("- **Himalayas:**"))
        folder = os.path.join(ROOT, "regions")
        for pack in sorted(os.listdir(folder)):
            path = f"regions/{pack}/sources.json"
            if os.path.isfile(os.path.join(ROOT, path)):
                holds = "Himalayas" in [item["name"] for item in json.loads(read(path))["sources"]]
                self.assertEqual(f"`{path}`" in line, holds, path)

    def test_no_region_is_called_ready(self):
        for line in self.text.splitlines():
            if re.search(r"\b(?:is|are) ready\b", line) or '"ready"' in line:
                self.assertRegex(line, r"\b[Nn]o\b|\bnot\b|\bnever\b", line)

    def test_cost_section_holds_no_figure_before_the_three_runs(self):
        cost = "\n".join(section(self.text, "## What it costs"))
        self.assertIn("three runs", cost)
        # A token figure is a number before M, K or "tokens". This version has none: no run was made.
        self.assertIsNone(re.search(r"\d[\d.,]*\s?(?:[MK]\b|tokens|USD|EUR)", cost), cost)

    def test_the_scan_excuses_the_one_section_on_the_five_sources(self):
        rules = json.loads(read("scripts/scan-exceptions.json"))
        entries = [entry for entry in rules["exceptions"] if entry["path"] == DETAILS]
        self.assertEqual([entry["section"] for entry in entries], [SOURCES])
        self.assertEqual(len(re.findall(rf"^#+ {re.escape(SOURCES)}$", self.text, re.M)), 1)
        body = "\n".join(section(self.text, f"## {SOURCES}"))
        for name in ("LinkedIn", "Indeed", "Glassdoor", "XING", "Bundesagentur für Arbeit"):
            self.assertIn(f"### {name}", body)
            part = "\n".join(section(body, f"### {name}"))
            for words in ("Status:", "By hand:"):
                self.assertIn(words, part, name)


def shape(text):
    """What a translation keeps, for each part below a heading: the level of the heading, the code, the links, the numbers
    and the count of the rows, the points and the paragraphs. The words of the text and of the install prompt are free."""
    parts = []
    for part in re.split(r"^(?=#+ )", text, flags=re.M)[1:]:  # the line with the links to the languages is before the first
        blocks = [block for block in re.findall(r"^```\n(.+?)\n```$", part, re.M | re.S) if "INSTALL-FOR-AGENTS.md" not in block]
        prose = re.sub(r"^```\n.+?\n```$", "", part, flags=re.M | re.S)
        parts.append((len(part) - len(part.lstrip("#")), blocks, sorted(re.findall(r"`([^`]+)`", prose)),
                      re.findall(r"\]\(([^)]+)\)", prose), sorted(re.findall(r"https://[^\s,]+", prose)),
                      sorted(re.findall(r"\d+", prose)), len(re.findall(r"^\|", prose, re.M)),
                      len(re.findall(r"^(?:- |\d\. )", prose, re.M)), len(re.findall(r"\n\n", prose))))
    return parts


class Languages(unittest.TestCase):
    def test_each_translation_has_the_parts_the_commands_the_links_and_the_numbers_of_the_readme(self):
        wanted = shape(read("README.md"))
        for path in ("README-de.md", "README-it.md"):
            found = shape(read(path))
            self.assertEqual(len(found), len(wanted), path)
            for number, (one, other) in enumerate(zip(found, wanted)):
                self.assertEqual(one, other, f"{path}, part {number}")

    def test_the_readme_is_short_and_so_is_each_sentence(self):
        for path in ("README.md", "README-de.md", "README-it.md"):
            text = re.sub(r"^```\n.+?\n```$", "", read(path), flags=re.M | re.S)
            self.assertLess(len(text.split()), 1300, path)
            for line in text.splitlines()[1:]:
                line = re.sub(r"`[^`]+`", "CODE", re.sub(r"\]\([^)]+\)", "]", line)).replace("**", "")
                for sentence in re.split(r"(?<=[.!?:])\s+", line):
                    self.assertLessEqual(len(sentence.split()), 25, f"{path}: {sentence}")  # the limit of ASD-STE100

    def test_the_english_readme_keeps_the_rules_of_ste_that_a_program_can_measure(self):
        """ASD-STE100: no passive, no perfect tense, no contraction, no -ing verb, only approved helper verbs,
        and 6 sentences in a paragraph. The approved words of its dictionary are not checked here."""
        text = re.sub(r"^```\n.+?\n```$", "", read("README.md"), flags=re.M | re.S)
        text = re.sub(r"`[^`]+`", "CODE", re.sub(r"\]\([^)]+\)", "]", text))
        done = r"(?:\w+ed|been|gone|made|found|kept|sent|shown|built|given|left|held|written|done|read)"
        for name, rule in (("passive", rf"\b(?:is|are|was|were|be|been)\s+(?:not\s+|also\s+)?{done}\b"),
                           ("perfect", rf"\b(?:has|have|had)\s+(?:not\s+)?{done}\b"),
                           ("contraction", r"\b\w+(?:n't|'re|'ll|'ve)\b"), ("helper verb", r"\b(?:should|may|might|could|would|shall)\b"),
                           ("-ing", r"\b(?!during\b|reading\b|nothing\b)[a-z]+ing\b")):
            self.assertEqual(re.findall(rf"[^.\n]*{rule}[^.\n]*", text), [], name)
        for line in text.splitlines():
            self.assertLessEqual(len(re.findall(r"[.!?](?:\s|\*|$)", line)), 6, line)

    def test_the_readme_says_what_the_user_must_know_before_the_first_step(self):
        text = read("README.md")
        for words in ("The system sends applications automatically", "profile.apply.submit off", "company that operates the AI model", "do not let programs read their pages",
                      "We did not send an application to a real employer", "Do not send the folder", "not legal advice"):
            self.assertIn(words, text)

    def test_each_readme_starts_with_the_links_to_the_other_two(self):
        names = {"README.md": "English", "README-de.md": "Deutsch", "README-it.md": "Italiano"}
        for path in names:
            line = " | ".join(f"**{name}**" if other == path else f"[{name}]({other})" for other, name in names.items())
            self.assertEqual(read(path).splitlines()[0], line, path)

    def test_the_install_prompt_of_each_translation_names_the_repo_and_fits_on_a_phone(self):
        repo = re.search(r"\(https://github\.com/(\S+)\)", read("LICENSE").splitlines()[0]).group(1)
        for path in ("README-de.md", "README-it.md"):
            prompt = re.search(r"^```\n(.+?)\n```$", read(path), re.M | re.S).group(1)
            self.assertIn(repo, prompt.splitlines(), path)
            self.assertIn("INSTALL-FOR-AGENTS.md", prompt, path)
            for line in prompt.splitlines():
                self.assertLessEqual(len(line), 40, line)


if __name__ == "__main__":
    unittest.main()
