#!/usr/bin/env python3
"""The email of an application: the text and the list of attachments, and the gate before a send.

Built, not tested: no run of this file had a real mail account. The tests use an invented person.

Commands (the command /apply-email runs them, see .claude/commands/apply-email.md):
  apply_email.py prepare FOLDER --to ADDRESS --subject "..." --language CODE --company "..." --role "..."
                                [--attach FILE ...]
                                the text of the email comes on standard input, with no sign-off. It writes
                                email.txt (for the user) and email.json (the record) into the folder of the
                                application, and the row of the tracker with the stage "prepared, not sent".
  apply_email.py show FOLDER    print email.txt: this is what the user reads before the yes
  apply_email.py yes FOLDER     the yes of the user to "Send this email?", for this email as it is now
  apply_email.py send FOLDER    print the approved email as one JSON line for the mail connection of the agent
  apply_email.py sent FOLDER    the email went out: the row of the tracker gets the date of today
Python:   send(folder, call)    call gets the approved email. No yes: no call.

FOLDER is the name of a folder below settings.path("applications"). Exit 3: the tool refuses, and its
line says why.

The rules:
- The default: an email is prepared and not sent. The user sends it, and then says that it went out.
  Only the field profile.email.send with the value "on" permits a send, and only the user sets it.
- Nothing is sent without a yes. The yes is for one email: for its address, its subject, its text and
  the content of its attachments. A change of one of them removes the yes. One yes permits one send.
- An application is never sent twice: after `sent`, each command but show refuses this folder, and
  `prepare` refuses a role that has a row of a sent application in the tracker.
- An attachment is a file of the folder of the application, and no other file: no path, and no link
  to a file of another folder.
- The record email.json is checked again before each yes and each send. The yes in it is no secret:
  it is as safe as the agent that runs `yes`, and that agent runs it only after the answer of the user.
- This tool sends nothing itself and makes no request. `send` gives the email to the mail connection
  of the agent program. The script login of the alert reader is read-only: it cannot send.
- The sign-off and the signature are values of the profile:
    profile.email.sign_off.<language>   the sign-off of an email in that language. With no value, `prepare`
                                        stops with exit 3 and names the field: the user gives it.
    profile.email.mailbox_signature     "on": the mailbox of the user adds a signature to each email, so
                                        the text ends with the sign-off. In each other case the name of
                                        the user stands below the sign-off.

Test: python3 scripts/test_apply_email.py
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402
import tracker  # noqa: E402
from job_applied import NOT_SENT  # noqa: E402

RECORD, TEXT = "email.json", "email.txt"
PREPARED, SENT = "prepared", "sent"
ADDRESS = re.compile(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s.<>,;]+")
NAME = re.compile(r"[\w.-]+")  # a folder or a file: one name, no path
REFUSED = 3


class Refused(Exception):
    """The tool does not do the act. The text says why, and holds no value of the user."""


def _folder(name):
    folder = os.path.join(settings.path("applications"), name)
    if not NAME.fullmatch(name) or name.startswith(".") or not os.path.isdir(folder):
        raise Refused("no folder of an application has this name")
    return folder


def _load(folder):
    try:
        with open(os.path.join(folder, RECORD), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        raise Refused("this folder holds no prepared email: run prepare first") from None


def _save(folder, record):
    for name, text in ((RECORD, json.dumps(record, ensure_ascii=False, indent=1) + "\n"), (TEXT, as_text(record))):
        with open(os.path.join(folder, name + ".tmp"), "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(os.path.join(folder, name + ".tmp"), os.path.join(folder, name))


def as_text(record):
    """The email as the user reads it and sends it."""
    files = "".join(f"- {name}\n" for name in record["attachments"]) or "- none\n"
    return (f"To: {record['to']}\nSubject: {record['subject']}\n"
            f"Attachments (files of this folder):\n{files}\n{record['body']}\n")


def digest(folder, record):
    """One value for the email as it is now: the address, the subject, the text and each attached file."""
    mark = hashlib.sha256(json.dumps([record["to"], record["subject"], record["body"]]).encode())
    for name in record["attachments"]:
        try:
            with open(os.path.join(folder, name), "rb") as f:
                mark.update(name.encode() + b"\0" + hashlib.sha256(f.read()).digest())
        except OSError:
            raise Refused("an attachment is not in the folder now: run prepare again") from None
    return mark.hexdigest()


def _setting(key):
    try:
        return settings.get(key)
    except settings.SettingsError:
        return None


def _fold(company, role):
    """Company and role as the tracker compares them: the company name ends at the first comma or bracket."""
    return tuple(" ".join(text.split()).lower() for text in (re.split(r"[,(]", company)[0], role))


def _check(folder, record):
    """Refuse an email that is not one address, a subject, a text and files of the folder, or whose role has a
    row of a sent application in the tracker. The record can be changed by hand, so each command checks it."""
    texts = [record.get(name) for name in ("to", "subject", "body", "company", "role")]
    files = record.get("attachments")
    if not all(isinstance(text, str) and text.strip() for text in texts) or not isinstance(files, list):
        raise Refused("the address, the subject, the text, the company or the role is empty")
    if not ADDRESS.fullmatch(record["to"]) or "\n" in record["subject"]:
        raise Refused("the address is not one email address, or the subject has more than one line")
    for file in files:
        path = os.path.join(folder, file) if isinstance(file, str) and NAME.fullmatch(file) else ""
        if not path or file.startswith(".") or not os.path.isfile(path) \
                or os.path.realpath(path) != os.path.join(os.path.realpath(folder), file):
            raise Refused("an attachment is not a file of the folder of the application")
    if any(_fold(row["company"], row["role"]) == _fold(record["company"], record["role"]) and row["stage"] != NOT_SENT
           for row in tracker.rows()):
        raise Refused("the tracker holds a row of a sent application for this company and this role: "
                      "an application is never sent twice")


def _tracker(*args):
    """One command of the tracker. Its output is not shown: it holds the row."""
    done = subprocess.run([sys.executable, "-B", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.py"),
                           *args], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode:
        raise Refused("the tracker did not take the row: run `python3 scripts/tracker.py list` and read its message")


def prepare(name, to, subject, language, company, role, attachments, text):
    folder = _folder(name)
    if os.path.exists(os.path.join(folder, RECORD)) and _load(folder).get("state") == SENT:
        raise Refused("the email of this application went out: an application is never sent twice")
    record = {"to": to, "subject": " ".join(subject.split()), "body": text.strip(), "attachments": list(attachments),
              "company": company.strip(), "role": role.strip(), "state": PREPARED, "yes": None}
    _check(folder, record)
    if not re.fullmatch(r"[a-z]{2,3}", language):
        raise Refused("the language is not a code of two or three small letters")
    sign_off = _setting(f"profile.email.sign_off.{language}")
    if not sign_off:
        raise Refused(f"the profile holds no sign-off for this language. Ask the user for it and save it: "
                      f"python3 scripts/settings.py set profile.email.sign_off.{language} '<the sign-off>'")
    ending = sign_off if _setting("profile.email.mailbox_signature") == "on" \
        else f"{sign_off}\n{settings.get('profile.person.name')}"
    record["body"] += f"\n\n{ending}"
    _save(folder, record)
    _tracker("add", "--company", record["company"], "--role", record["role"], "--method", "Email", "--stage", NOT_SENT)
    return folder


def _open(name):
    """The folder and the record of an email that did not go out yet."""
    folder = _folder(name)
    record = _load(folder)
    if record.get("state") == SENT:
        raise Refused("the email of this application went out: an application is never sent twice")
    _check(folder, record)
    return folder, record


def _send_is_on():
    if _setting("profile.email.send") != "on":
        raise Refused("emails are prepared and not sent (the field profile.email.send is not on): "
                      "the user sends this email, and then says that it went out")


def yes(name):
    """Record the yes of the user for the email as it is now."""
    folder, record = _open(name)
    _send_is_on()
    record["yes"] = digest(folder, record)
    _save(folder, record)


def send(name, call):
    """Give the approved email to call, one time. With no yes for the email as it is now, call is not run."""
    folder, record = _open(name)
    _send_is_on()
    if not record.get("yes") or record["yes"] != digest(folder, record):
        record["yes"] = None
        _save(folder, record)
        raise Refused("no yes of the user for this email as it is now. Show the email, ask \"Send this email?\", "
                      "and run yes only after that answer")
    record["yes"] = None  # one yes, one send: a second send needs a new yes
    _save(folder, record)
    call({"to": record["to"], "subject": record["subject"], "body": record["body"],
          "attachments": [os.path.join(folder, file) for file in record["attachments"]],
          "mailbox_signature": _setting("profile.email.mailbox_signature") == "on"})


def sent(name):
    """The email went out: the record says so, and the row of the tracker gets the date of today."""
    folder, record = _open(name)
    _tracker("add", "--company", record["company"], "--role", record["role"], "--method", "Email")
    record.update(state=SENT, yes=None, sent_on=datetime.date.today().isoformat())
    _save(folder, record)


def main(argv=None):
    parser = argparse.ArgumentParser(description="The email of an application: prepare it, and send it only after a yes.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "show", "yes", "send", "sent"):
        sub.add_parser(name).add_argument("folder")
    new = sub.choices["prepare"]
    for flag in ("--to", "--subject", "--language", "--company", "--role"):
        new.add_argument(flag, required=True)
    new.add_argument("--attach", nargs="*", default=[], metavar="FILE")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "prepare":
            prepare(args.folder, args.to.strip(), args.subject, args.language, args.company, args.role,
                    args.attach, sys.stdin.read())
            print(f"Prepared, not sent: {TEXT} and {RECORD} are in the folder of the application.")
        elif args.cmd == "show":
            print(as_text(_load(_folder(args.folder))), end="")
        elif args.cmd == "yes":
            yes(args.folder)
            print("The yes is recorded for this email as it is now. It permits one send.")
        elif args.cmd == "send":
            send(args.folder, lambda email: print(json.dumps(email, ensure_ascii=False)))
        elif args.cmd == "sent":
            sent(args.folder)
            print("Recorded: the email went out. The row of the tracker has the date of today.")
    except Refused as stop:
        print(f"apply_email: {stop}", file=sys.stderr)
        return REFUSED
    except (settings.SettingsError, tracker.TrackerError) as error:
        print(f"apply_email: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
