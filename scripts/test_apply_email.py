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
import re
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
NAMED = ("CV_Max_Mustermann_Beispiel_Logistik_AG_Lagerleiter.pdf", "Cover_Letter_Max_Mustermann_Beispiel_Logistik_AG_Lagerleiter.pdf")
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
        self.assertIn("- %s\n- %s\n" % NAMED, text)  # the copies with the person, the employer and the role
        self.assertTrue(text.endswith(f"{BODY}\n\n{SIGN_OFF}\nMax Mustermann\n"))
        self.assertEqual(json.loads((self.folder / "email.json").read_text(encoding="utf-8"))["attachments"], list(NAMED))
        for plain, copy in zip(("cv.pdf", "cover-letter.pdf"), NAMED):  # the plain files stay
            self.assertEqual((self.folder / plain).read_bytes(), (self.folder / copy).read_bytes())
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
    def test_the_default_sends_with_no_question_for_each_email(self):
        self.prepare()  # the profile has no field email.send
        self.assertTrue(self.send())
        self.assertEqual(self.calls, [{"to": TO, "subject": "Bewerbung als Lagerleiter",
                                       "body": f"{BODY}\n\n{SIGN_OFF}\nMax Mustermann",
                                       "attachments": [str(self.folder / name) for name in NAMED],
                                       "mailbox_signature": False}])
        self.assertEqual(self.stage(), [apply_email.NOT_SENT])  # until `sent` says that it went out
        self.start(**{"email.send": "on"})
        self.prepare()
        out, _ = self.run_tool("send", FOLDER)  # the command gives the email as one JSON line
        self.assertEqual(self.code, 0)
        self.assertEqual(json.loads(out)["to"], TO)
        with self.assertRaises(SystemExit):  # the tool has no command that records a yes
            self.run_tool("yes", FOLDER)

    def test_with_the_switch_off_an_email_is_prepared_and_not_sent(self):
        self.start(**{"email.send": "off"})
        self.prepare()
        self.assertEqual(self.code, 0)
        self.assertFalse(self.send())
        out, err = self.run_tool("send", FOLDER)
        self.assertEqual((self.code, out), (3, ""))
        self.assertIn("profile.email.send is off", err)
        self.assertEqual(self.calls, [])

    def test_one_email_is_given_to_the_mail_connection_one_time(self):
        self.prepare()
        self.assertTrue(self.send())
        self.assertFalse(self.send())  # the same email: no second send call
        self.run_tool("send", FOLDER)
        self.assertEqual(self.code, 3)
        self.prepare()  # after a send call that failed: prepare again, then one more send
        self.assertTrue(self.send())
        self.assertFalse(self.send())
        self.assertEqual(len(self.calls), 2)

    def test_a_send_gives_the_email_as_it_is_now(self):
        self.prepare()
        self.record(subject="Bewerbung")
        (self.folder / "cv.pdf").write_bytes(b"%PDF another file")
        self.assertTrue(self.send())
        self.assertEqual(self.calls[0]["subject"], "Bewerbung")
        self.assertEqual((self.folder / NAMED[0]).read_bytes(), b"%PDF another file")  # the copy follows its plain file
        (self.folder / "cover-letter.pdf").unlink()  # an attachment that is gone: no send call
        self.assertFalse(self.send())
        self.assertEqual(len(self.calls), 1)

    def test_a_record_changed_by_hand_cannot_attach_a_file_of_another_folder(self):
        (self.my / "facts.md").write_text("x")
        os.symlink(self.my / "facts.md", self.folder / "link.pdf")
        for files in (["../../facts.md"], ["link.pdf"]):
            self.prepare()
            self.record(attachments=files)
            self.run_tool("send", FOLDER)
            self.assertEqual(self.code, 3, files)
            self.assertFalse(self.send())
        self.prepare("link.pdf")
        self.assertEqual(self.code, 3)
        self.assertEqual(self.calls, [])

    def test_a_record_changed_by_hand_cannot_send_to_a_second_address(self):
        self.prepare()
        self.record(to=TO + "," + TO)
        self.assertFalse(self.send())
        self.assertEqual(self.calls, [])

    def test_a_second_folder_of_a_role_whose_email_went_out_sends_nothing(self):
        self.prepare()
        other = self.folder.with_name("second")
        other.mkdir()
        (other / "email.json").write_bytes((self.folder / "email.json").read_bytes())
        self.run_tool("sent", FOLDER)
        for command in ("send", "sent"):
            self.run_tool(command, "second")
            self.assertEqual(self.code, 3, command)

    def test_an_email_that_went_out_is_never_sent_or_prepared_again(self):
        self.prepare()
        self.assertTrue(self.send())
        self.run_tool("sent", FOLDER)
        self.assertEqual(self.stage(), [""])
        for command in ("send", "sent"):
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
    def test_the_command_file_sends_by_default_and_names_the_switch_that_stops_it(self):
        with open(os.path.join(ROOT, ".claude", "commands", "apply-email.md"), encoding="utf-8") as f:
            text = f.read()
        for words in ("**The default: the email is sent.**", "with no question for each email", "profile.email.send",
                      "prepared and not sent", "scripts/apply_email.py", "Never send the application as a reply"):
            self.assertIn(words, text)
        self.assertNotIn("Send this email?", text)  # no yes for each email
        used = set(re.findall(r"scripts/apply_email\.py ([\w-]+)", text))
        self.assertEqual(used, {"prepare", "send", "sent"})  # only commands of the tool that exist


if __name__ == "__main__":
    unittest.main()
