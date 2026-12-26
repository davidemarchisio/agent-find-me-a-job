#!/usr/bin/env python3
"""Tests of the mail labels: the fields of the profile, the Spam list (scripts/list_spam.py) and the
rule that no shared file holds a fixed label ID.

Each mail, sender and subject is invented. The mail API is a table of invented answers: no test
opens an address. A label ID that a test needs is joined from parts at run time.

Run: python3 scripts/test_mail_labels.py
"""
import contextlib
import io
import json
import os
import re
import sys
import unittest
import urllib.error
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import job_alerts  # noqa: E402
import list_spam  # noqa: E402
import settings  # noqa: E402
from test_fixed_values import shared_files  # noqa: E402
from test_job_alerts import Case  # noqa: E402

LABEL_ID = re.compile(r"\bLabel_\d+")  # the form of the ID that the mail service gives to a label of the user
SKILLS = (".claude/skills/label-job-emails/SKILL.md", ".claude/skills/tracker-update/SKILL.md")


class Spam:
    """The mail API as a table: the threads of the Spam folder, each (sender, subject, snippet)."""

    def __init__(self, threads):
        self.threads, self.asked = threads, []

    def __call__(self, url, body=None, headers=None):
        self.asked.append(url)
        if url == job_alerts.EXCHANGE:
            return json.dumps({"access_token": "a"})
        if "/threads?" in url:  # two threads on each page
            start = int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("pageToken", ["0"])[0])
            ids = list(self.threads)
            more = {"nextPageToken": str(start + 2)} if start + 2 < len(ids) else {}
            return json.dumps({"threads": [{"id": i} for i in ids[start:start + 2]], **more})
        sender, subject, snippet = self.threads[url.split("/threads/")[1].split("?")[0]]
        head = [{"name": "From", "value": sender}, {"name": "Subject", "value": subject}, {"name": "Date", "value": "d"}]
        return json.dumps({"messages": [{"payload": {"headers": []}, "snippet": "first"},
                                        {"payload": {"headers": head}, "snippet": snippet}]})


class SpamList(Case):
    def run_list(self, *argv, http=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = list_spam.main(list(argv), http)
        return code, out.getvalue()

    def test_with_the_script_login_each_thread_of_the_spam_folder_is_one_line(self):
        self.person(profile={"alerts.reader": "on"})
        mail = Spam({"t1": ("personal@musterlager.example", "Ihre Bewerbung", "x" * 500), "t2": ("a@b.example", "s", "")})
        code, out = self.run_list("5", http=mail)
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(lines[0].split(" | ")[:4], ["t1", "d", "personal@musterlager.example", "Ihre Bewerbung"])
        self.assertLess(len(lines[0]), 300)  # the last mail of the thread, and its snippet is cut
        self.assertEqual(lines[-1], "count 2")
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(mail.asked[1]).query)
        self.assertEqual((query["labelIds"], query["includeSpamTrash"], query["q"]), (["SPAM"], ["true"], ["newer_than:5d"]))

    def test_each_page_of_the_list_is_read_and_a_control_sign_of_a_mail_is_not_printed(self):
        self.person(profile={"alerts.reader": "on"})
        mail = Spam({f"t{n}": ("a@b.example", "s\x1b[2J\n" + "y" * 500, "") for n in range(5)})
        code, out = self.run_list(http=mail)
        self.assertEqual((code, out.splitlines()[-1]), (0, "count 5"))
        self.assertNotIn("\x1b", out)
        self.assertLess(len(out.splitlines()[0]), 300)

    def test_an_answer_of_the_mail_service_that_is_an_error_says_that_the_spam_folder_was_not_read(self):
        self.person(profile={"alerts.reader": "on"})

        def down(url, body=None, headers=None):
            raise urllib.error.HTTPError(url, 500, "boom", {}, None)
        code, out = self.run_list(http=down)
        self.assertEqual(code, 1)
        self.assertIn("The Spam folder was not read", out)

    def test_without_the_script_login_it_says_that_the_spam_folder_was_not_read(self):
        self.person(profile={"alerts.reader": "on"}, login=False)
        code, out = self.run_list(http=Spam({}))
        self.assertEqual(code, list_spam.NOT_READ)
        self.assertIn("The Spam folder was not read", out)

    def test_without_the_yes_of_the_user_no_mail_is_asked_for(self):
        self.person()
        mail = Spam({"t1": ("a@b.example", "s", "")})
        code, out = self.run_list(http=mail)
        self.assertEqual(code, list_spam.NOT_READ)
        self.assertIn("The Spam folder was not read", out)
        self.assertEqual(mail.asked, [])

    def test_a_number_of_days_that_is_no_number_is_refused(self):
        self.person(profile={"alerts.reader": "on"})
        self.assertEqual(self.run_list("many", http=Spam({}))[0], 2)


class Profile(Case):
    def test_the_names_and_the_ids_of_the_labels_are_fields_of_the_profile(self):
        self.person()
        made = "Label" + "_" + "4711"  # an invented ID
        settings.set("profile.labels.job", "Job applications")
        settings.set("profile.labels.rejection", "Job applications/rejection")
        settings.set("profile.label_ids.job", made)
        self.assertEqual(settings.get("profile.labels"), {"job": "Job applications", "rejection": "Job applications/rejection"})
        self.assertEqual(settings.get("profile.label_ids.job"), made)
        self.assertEqual(settings.check(), [])


class SharedFiles(unittest.TestCase):
    def test_a_text_search_finds_no_fixed_label_id_in_the_shared_files(self):
        self.assertTrue(LABEL_ID.search("Label" + "_" + "12345"))
        self.assertEqual([path for path, text in shared_files() if LABEL_ID.search(text)], [])

    def test_the_two_skills_read_the_labels_from_the_profile(self):
        for path in SKILLS:
            with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                self.assertIn("profile.label", f.read(), path)


if __name__ == "__main__":
    unittest.main()
