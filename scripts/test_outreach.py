#!/usr/bin/env python3
"""Tests of the outreach to recruiters: the skill text, the word limit of an email and the contact log.

- The email of the example person is inside the word limit of its region pack.
- The limit comes from the pack: another value in the pack gives another result.
- The contact log starts empty, and the first row brings the line of the column names.
- The skill and its patterns hold no word limit, no fixed path and no instruction to open the page of a person.

Run: python3 scripts/test_outreach.py
"""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import outreach  # noqa: E402
import settings  # noqa: E402
import test_fixed_values  # noqa: E402
import test_interview_guide  # noqa: E402

TEXTS = (".claude/skills/positioning/SKILL.md", ".claude/skills/positioning/email-patterns.md")
PERSON = os.path.join(ROOT, "examples", "person-de")
EMAIL = ("outreach", "2026-03-02-beispiel-logistik-first.md")
ROW = {"date": "2026-03-02", "firm": "Beispiel Logistik AG", "person": "Erika Musterfrau", "role": "", "channel": "email",
       "kind": "first", "note": "", "state": "sent"}


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def call(*args):
    """Run the command. Returns (exit code, output, error output)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = outreach.main(list(args))
    return code, out.getvalue(), err.getvalue()


class SkillTest(unittest.TestCase):
    def test_the_texts_hold_no_word_limit_of_the_pack(self):
        values = json.loads(read("regions/de/region.json"))["rules"]["outreach_emails"]["values"]
        self.assertEqual(sorted(values), sorted([*outreach.KINDS.values(), outreach.WAIT]))
        for name in TEXTS:
            with self.subTest(file=name):
                self.assertEqual([n for n in values.values() if re.search(rf"\b{n}\b", read(name))], [])

    def test_the_skill_has_the_signal_list_and_the_lengths_and_the_wait_is_a_value_of_the_pack(self):
        skill = read(TEXTS[0])
        for words in ("Signals of readiness", "- Responsibility for a result in money:", "- The size of the team:",
                      "- The scope of the decisions:", "- Work with the top level:", "- Knowledge of the industry:",
                      "- Knowledge of the market of the region:", "[3 to 5 sentences.", "**A summary for an application or a proposal**",
                      "3 to 5 sentences at most", "python3 scripts/outreach.py wait"):
            self.assertIn(words, skill, words)
        self.assertNotIn("days of the rule `follow_up`", skill)
        days = {pack: json.loads(read(f"regions/{pack}/region.json"))["rules"]["outreach_emails"]["values"][outreach.WAIT]
                for pack in ("de", "us", "uk", "nordics", "global-remote", "it")}
        self.assertEqual(days, {"de": "10", "us": "5", "uk": "7", "nordics": "7", "global-remote": "7", "it": "7"})
        for number in set(days.values()):  # the skill holds no wait of a pack
            self.assertNotRegex(skill, rf"\b{number} days")

    def test_the_texts_hold_no_fixed_path(self):
        self.assertEqual(test_fixed_values.found([(name, read(name)) for name in TEXTS], test_fixed_values.allowed()), [])

    def test_the_texts_have_no_instruction_to_open_a_profile_page(self):
        for name in TEXTS:
            with self.subTest(file=name):
                self.assertEqual(test_interview_guide.profile_page_lines(read(name)), [])

    def test_each_settings_key_of_the_skill_is_a_field(self):
        keys = re.findall(r"settings\.py get ([\w.]+)", read(TEXTS[0]))
        self.assertTrue(keys)
        for key in keys:
            with self.subTest(key=key):
                self.assertIn(key, settings.FIELDS)

    def test_each_kind_of_the_patterns_is_a_kind_of_the_command(self):
        self.assertEqual(re.findall(r"(?m)^## (\w+):", read(TEXTS[1])), list(outreach.KINDS))


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.my = os.path.join(self.folder, "my")
        shutil.copytree(PERSON, self.my)
        self.old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.email = os.path.join(self.my, *EMAIL)

    def tearDown(self):
        if self.old is None:
            del os.environ[settings.VARIABLE]
        else:
            os.environ[settings.VARIABLE] = self.old
        shutil.rmtree(self.folder)

    def write(self, text, name="draft.md"):
        path = os.path.join(self.my, "outreach", name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_the_email_of_the_example_person_is_inside_the_limit_of_the_pack(self):
        code, out, _ = call("check", "first", self.email)
        self.assertEqual(code, 0, out)
        count = int(re.search(r"passed: (\d+) words", out).group(1))
        self.assertGreater(count, 40)
        self.assertLess(count, outreach.limit("first"))

    def test_the_limit_comes_from_the_pack(self):
        path = settings.path("region", "de")
        with open(path, encoding="utf-8") as f:
            pack = json.load(f)
        pack["rules"]["outreach_emails"]["values"]["first_words"] = "30"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(pack, f)
        code, out, _ = call("check", "first", self.email)
        self.assertEqual(code, 1)
        self.assertIn("fewer than 30", out)
        del pack["rules"]["outreach_emails"]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(pack, f)
        code, _, err = call("check", "first", self.email)
        self.assertEqual(code, 2)
        self.assertIn("no word limit", err)

    def test_an_email_with_as_many_words_as_the_limit_fails(self):
        most = outreach.limit("no_answer")
        self.assertEqual(call("check", "no_answer", self.write("Subject: Lager\n\n" + "Wort " * (most - 1)))[0], 0)
        code, out, _ = call("check", "no_answer", self.write("Subject: Lager\n\n" + "Wort " * most))
        self.assertEqual(code, 1)
        self.assertIn(f"{most} words", out)

    def test_a_phrase_to_avoid_fails_and_the_text_is_not_printed(self):
        for text in ("Subject: Lager\n\nGeheimwort. Hiermit bewerbe  ich mich bei Ihnen.",
                     "Subject: Hiermit bewerbe ich mich\n\nGeheimwort."):
            with self.subTest(text=text):
                code, out, _ = call("check", "first", self.write(text))
                self.assertEqual(code, 1)
                self.assertIn("hiermit bewerbe ich mich", out)
                self.assertNotIn("Geheimwort", out)

    def test_a_wrong_file_is_exit_2(self):
        outside = os.path.join(self.folder, "outside.md")
        shutil.copy(self.email, outside)
        with open(os.path.join(self.my, "outreach", "bytes.md"), "wb") as f:
            f.write(b"Subject: Lager\n\n\xff\xfe")
        for path in (outside, os.path.join(self.my, "outreach", "none.md"), self.write("Lager\n\nText", "no-subject.md"),
                     self.write("Subject:\n\nText", "empty-subject.md"), os.path.join(self.my, "outreach", "bytes.md")):
            with self.subTest(path=os.path.basename(path)):
                self.assertEqual(call("check", "first", path)[0], 2)
        self.assertEqual(call("check", "first", self.write("Subject: Lager\n"))[0], 1)
        self.assertEqual(call("check", "third", self.email)[0], 2)

    def test_the_contact_log_starts_empty_and_gets_its_column_names_one_time(self):
        self.assertEqual(os.path.getsize(os.path.join(PERSON, "contact-log.csv")), 0)
        self.assertEqual(call("list")[1], "0 rows\n")
        arguments = [part for column, value in ROW.items() if value for part in (f"--{column}", value)]
        self.assertEqual(call("log", *arguments)[0], 0)
        self.assertEqual(call("log", *arguments[:-1], "sent,  \"twice\"\nnew line")[0], 0)
        with open(settings.path("contacts"), encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertEqual(lines[0], ",".join(outreach.COLUMNS))
        self.assertEqual(len(lines), 3)
        found = outreach.rows()
        self.assertEqual(found[0], ROW)
        self.assertEqual(found[1]["state"], 'sent, "twice" new line')
        self.assertTrue(call("list")[1].endswith("2 rows\n"))
        self.assertEqual(os.path.getsize(os.path.join(PERSON, "contact-log.csv")), 0)

    def test_the_wait_before_the_second_email_comes_from_the_pack_and_an_older_pack_gives_the_follow_up_days(self):
        self.assertEqual(call("wait")[:2], (0, "a second email after no answer: 10 days or more after the first email\n"))
        path = os.path.join(settings.path("regions"), "de", "region.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["rules"]["outreach_emails"]["values"][outreach.WAIT] = "12"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertIn("12 days or more", call("wait")[1])
        del data["rules"]["outreach_emails"]["values"][outreach.WAIT]  # a pack of an older version
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertIn(data["rules"]["follow_up"]["values"]["days"] + " days or more", call("wait")[1])

    def test_a_wrong_row_is_refused_and_writes_nothing(self):
        for change in ({"date": "02.03.2026"}, {"date": "20260302"}, {"kind": "third"}, {"firm": " "}, {"person": ""}):
            row = {**ROW, **change}
            with self.subTest(change=change):
                with self.assertRaises(outreach.Problem):
                    outreach.log(row)
        self.assertEqual(call("log", "--date", "2026-03-02", "--firm", "Beispiel Logistik AG")[0], 2)
        self.assertEqual(os.path.getsize(settings.path("contacts")), 0)


if __name__ == "__main__":
    unittest.main()
