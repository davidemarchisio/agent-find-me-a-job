#!/usr/bin/env python3
"""Tests of the email of an application (scripts/apply_email.py).

The person, the employer and the address are invented. The send call is a list that takes each
email: no test has a mail connection, and no test opens an address.

Run: python3 scripts/test_apply_email.py
"""
import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import apply_email  # noqa: E402
import settings  # noqa: E402
import tracker  # noqa: E402
from test_job_alerts import Case  # noqa: E402

FOLDER = "beispiel-logistik-lagerleiter"
COMPANY, ROLE = "Beispiel Logistik AG", "Lagerleiter"
TO = "bewerbung@beispiel-logistik.example"
BODY = "Guten Tag,\n\nanbei sende ich Ihnen meine Bewerbung als Lagerleiter."
SIGN_OFF = "Mit freundlichen Grüßen"


class Email(Case):
    """An application folder with two documents, and a profile with a sign-off."""

    def setUp(self):
        self.start()

    def start(self, **profile):
        self.person(profile={"email.sign_off": {"de": SIGN_OFF}, **profile}, login=False)
        self.folder = self.my / "applications" / FOLDER
        self.folder.mkdir(parents=True)
        for name in ("cv.pdf", "cover-letter.pdf"):
            (self.folder / name).write_bytes(b"%PDF " + name.encode())
        self.calls = []

    def run_tool(self, *argv, stdin="", main=apply_email.main):
        """Run one command. self.code is its exit code; the result is its two outputs."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch("sys.stdin", io.StringIO(stdin)):
            self.code = main(list(argv))
        return out.getvalue(), err.getvalue()

    def prepare(self, *more, body=BODY):
        return self.run_tool("prepare", FOLDER, "--to", TO, "--subject", "Bewerbung als Lagerleiter", "--language", "de",
                             "--company", COMPANY, "--role", ROLE, "--attach", "cv.pdf", "cover-letter.pdf", *more,
                             stdin=body)

    def send(self):
        """True when the send call was made."""
        before = len(self.calls)
        try:
            apply_email.send(FOLDER, self.calls.append)
        except apply_email.Refused:
            pass
        return len(self.calls) > before

    def record(self, **change):
        """Change the record by hand, as no command of the tool does."""
        path = self.folder / "email.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **change}), encoding="utf-8")

    def stage(self):
        return [row["stage"] for row in tracker.rows() if row["company"] == COMPANY]


class Prepared(Email):
    def test_without_a_mail_connection_the_text_and_the_attachments_are_in_the_folder(self):
        self.prepare()
        self.assertEqual(self.code, 0)
        text = (self.folder / "email.txt").read_text(encoding="utf-8")
        self.assertIn(f"To: {TO}\nSubject: Bewerbung als Lagerleiter\n", text)
        self.assertIn("- cv.pdf\n- cover-letter.pdf\n", text)
        self.assertTrue(text.endswith(f"{BODY}\n\n{SIGN_OFF}\nMax Mustermann\n"))
        self.assertEqual(json.loads((self.folder / "email.json").read_text(encoding="utf-8"))["attachments"],
                         ["cv.pdf", "cover-letter.pdf"])
        self.assertEqual(self.run_tool("show", FOLDER)[0], text)

    def test_the_row_of_the_tracker_is_prepared_not_sent_until_the_email_went_out(self):
        self.prepare()
        self.assertEqual(self.stage(), [apply_email.NOT_SENT])
        self.prepare()  # a second prepare makes no second row
        self.assertEqual(self.stage(), [apply_email.NOT_SENT])
        self.run_tool("sent", FOLDER)  # the user sent the email by hand and says so
        self.assertEqual(self.code, 0)
        self.assertEqual(self.stage(), [""])
        self.assertEqual([row["method"] for row in tracker.rows()], ["Email"])

    def test_the_mailbox_signature_ends_the_text_with_the_sign_off(self):
        self.start(**{"email.mailbox_signature": "on"})
        self.prepare()
        self.assertTrue((self.folder / "email.txt").read_text(encoding="utf-8").endswith(f"{SIGN_OFF}\n"))

    def test_a_language_with_no_sign_off_stops_and_names_the_field(self):
        out, err = self.run_tool("prepare", FOLDER, "--to", TO, "--subject", "Application", "--language", "en",
                                 "--company", COMPANY, "--role", ROLE, stdin="Dear team,")
        self.assertEqual(self.code, 3)
        self.assertIn("profile.email.sign_off.en", err)
        self.assertFalse((self.folder / "email.txt").exists())
        self.assertEqual(self.stage(), [])

    def test_an_attachment_is_a_file_of_the_folder_only(self):
        (self.my / "facts.md").write_text("x")
        for file in ("../../facts.md", "missing.pdf", ".hidden"):
            self.prepare(file)
            self.assertEqual(self.code, 3, file)
        self.assertFalse((self.folder / "email.json").exists())

    def test_an_address_with_a_second_address_or_a_line_break_is_refused(self):
        for to in (TO + "," + TO, TO + "\nBcc: x@y.example", "no address"):
            self.run_tool("prepare", FOLDER, "--to", to, "--subject", "s", "--language", "de", "--company", COMPANY,
                          "--role", ROLE, stdin=BODY)
            self.assertEqual(self.code, 3, to)

    def test_a_line_break_in_the_subject_is_removed(self):
        self.run_tool("prepare", FOLDER, "--to", TO, "--subject", "Bewerbung\nBcc: x@y.example", "--language", "de",
                      "--company", COMPANY, "--role", ROLE, stdin=BODY)
        self.assertIn("Subject: Bewerbung Bcc: x@y.example\n", (self.folder / "email.txt").read_text(encoding="utf-8"))


class Gate(Email):
    def test_no_send_call_is_made_without_a_yes(self):
        self.start(**{"email.send": "on"})
        self.prepare()
        self.assertFalse(self.send())
        out, err = self.run_tool("send", FOLDER)
        self.assertEqual((self.code, out), (3, ""))
        self.assertEqual(self.calls, [])

    def test_the_default_is_prepared_and_not_sent_and_a_yes_cannot_change_it(self):
        self.prepare()  # the profile has no field email.send
        self.run_tool("yes", FOLDER)
        self.assertEqual(self.code, 3)
        self.assertFalse(self.send())
        settings.set("profile.email.send", "off")
        self.run_tool("yes", FOLDER)
        self.assertFalse(self.send())
        self.assertEqual(self.calls, [])

    def test_a_yes_permits_one_send_of_the_email_as_it_is(self):
        self.start(**{"email.send": "on"})
        self.prepare()
        self.run_tool("yes", FOLDER)
        self.assertEqual(self.code, 0)
        self.assertTrue(self.send())
        self.assertEqual(self.calls, [{"to": TO, "subject": "Bewerbung als Lagerleiter",
                                       "body": f"{BODY}\n\n{SIGN_OFF}\nMax Mustermann",
                                       "attachments": [str(self.folder / "cv.pdf"), str(self.folder / "cover-letter.pdf")],
                                       "mailbox_signature": False}])
        self.assertFalse(self.send())  # the yes is used
        self.run_tool("yes", FOLDER)
        out, _ = self.run_tool("send", FOLDER)  # the command gives the same email as one JSON line
        self.assertEqual((self.code, json.loads(out)), (0, self.calls[0]))
        self.run_tool("send", FOLDER)
        self.assertEqual(self.code, 3)
        self.assertEqual(self.stage(), [apply_email.NOT_SENT])  # until `sent` says that it went out

    def test_a_change_after_the_yes_removes_the_yes(self):
        self.start(**{"email.send": "on"})
        for change in (lambda: self.prepare(body=BODY + " Ich freue mich auf Ihre Antwort."),
                       lambda: self.record(body=BODY), lambda: self.record(to="x@y.example"),
                       lambda: self.record(subject="s"),
                       lambda: (self.folder / "cv.pdf").write_bytes(b"%PDF another file"),
                       lambda: (self.folder / "cover-letter.pdf").unlink()):
            self.prepare()
            self.run_tool("yes", FOLDER)
            change()
            self.assertFalse(self.send())
            (self.folder / "cover-letter.pdf").write_bytes(b"%PDF cover-letter.pdf")
        self.assertEqual(self.calls, [])

    def test_a_word_in_the_record_in_place_of_the_yes_permits_nothing(self):
        self.start(**{"email.send": "on"})
        self.prepare()
        self.record(yes="yes")
        self.assertFalse(self.send())

    def test_a_record_changed_by_hand_cannot_attach_a_file_of_another_folder(self):
        self.start(**{"email.send": "on"})
        (self.my / "facts.md").write_text("x")
        os.symlink(self.my / "facts.md", self.folder / "link.pdf")
        for files in (["../../facts.md"], ["link.pdf"]):
            self.prepare()
            self.record(attachments=files)
            self.run_tool("yes", FOLDER)
            self.assertEqual(self.code, 3, files)
            self.assertFalse(self.send())
        self.prepare("link.pdf")
        self.assertEqual(self.code, 3)

    def test_a_second_folder_of_a_role_whose_email_went_out_sends_nothing(self):
        self.start(**{"email.send": "on"})
        self.prepare()
        other = self.folder.with_name("second")
        other.mkdir()
        (other / "email.json").write_bytes((self.folder / "email.json").read_bytes())
        self.run_tool("sent", FOLDER)
        for command in ("yes", "send", "sent"):
            self.run_tool(command, "second")
            self.assertEqual(self.code, 3, command)

    def test_an_email_that_went_out_is_never_sent_or_prepared_again(self):
        self.start(**{"email.send": "on"})
        self.prepare()
        self.run_tool("yes", FOLDER)
        self.assertTrue(self.send())
        self.run_tool("sent", FOLDER)
        self.assertEqual(self.stage(), [""])
        for command in ("yes", "send", "sent"):
            self.run_tool(command, FOLDER)
            self.assertEqual(self.code, 3, command)
        self.prepare()
        self.assertEqual(self.code, 3)
        self.assertEqual(len(self.calls), 1)

    def test_a_role_with_a_sent_row_in_the_tracker_gets_no_email(self):
        self.run_tool("add", "--company", COMPANY + ", Musterstadt", "--role", ROLE.lower(), "--method", "Online",
                      main=tracker.main)
        self.prepare()
        self.assertEqual(self.code, 3)
        self.assertFalse((self.folder / "email.json").exists())

    def test_a_folder_that_is_no_application_is_refused(self):
        for name in ("..", "missing", "a/b", ""):
            self.run_tool("show", name)
            self.assertEqual(self.code, 3, name)


class CommandFile(unittest.TestCase):
    def test_the_command_file_names_the_question_and_the_default(self):
        with open(os.path.join(ROOT, ".claude", "commands", "apply-email.md"), encoding="utf-8") as f:
            text = f.read()
        for words in ('"Send this email?"', "prepared and not sent", "scripts/apply_email.py"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
