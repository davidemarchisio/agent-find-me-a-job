#!/usr/bin/env python3
"""The emails to recruiters and the contact log.

    outreach.py check KIND FILE    count the words of one email and compare them with the limit of the pack
    outreach.py log --date DATE --firm FIRM --person PERSON --kind KIND [--role ROLE] [--channel CHANNEL]
                    [--state STATE] [--note NOTE]
                                   add one row to the contact log
    outreach.py list               print the contact log
    outreach.py wait               the days between the first email and a second email after no answer: the value
                                   second_email_days of the rule outreach_emails of the pack

KIND is first (the first email to a person), introduction (an email after an introduction by a
common contact) or no_answer (a second email after no answer). The limits are the values of the
rule outreach_emails of the first region pack of the profile, never of this file: an email has
fewer words than its limit.

An email is a text file in the outreach folder of the personal folder. Its first line starts
with "Subject:". Each word below that line counts: the greeting, the text, the closing, the name.
`check` also finds each phrase of the list avoid_phrases of the pack, in the subject and in the text.

The contact log is one file of the personal folder. It starts empty: the first row brings the
line of the column names. DATE is year-month-day. A row is added only after the user sent the email.

Exit 0: good. Exit 1: the email is not ready. Exit 2: the call is wrong.
The script sends nothing, and `check` prints no text of an email but a phrase that it found.
"""
import argparse
import csv
import datetime
import os
import re
import sys

sys.dont_write_bytecode = True
import settings  # noqa: E402

KINDS = {"first": "first_words", "introduction": "introduction_words", "no_answer": "no_answer_words"}
WAIT = "second_email_days"  # a value of the rule outreach_emails: the wait before a second email after no answer
COLUMNS = ("date", "firm", "person", "role", "channel", "kind", "state", "note")
SUBJECT = "Subject:"


class Problem(Exception):
    """The call is wrong, or a file is not as it must be."""


def words(text):
    return re.findall(r"[^\W_][\w'’.,-]*", text)  # a number is a word too


def pack_value(field):
    """A field of the region file of the first pack of the profile."""
    pack = settings.get("profile.regions")[0]
    return settings.get(".".join(("region", pack, field)))


def limit(kind):
    """The word limit of an email of this kind."""
    try:
        return int(pack_value("rules")["outreach_emails"]["values"][KINDS[kind]])
    except (KeyError, TypeError, ValueError):
        raise Problem(f"the region pack gives no word limit for an email of the kind {kind}") from None


def wait():
    """The days between the first email and a second email after no answer: the value of the pack. A pack of an
    older version has no such value: then the days of the rule follow_up hold."""
    rules = pack_value("rules")
    try:
        return int(rules["outreach_emails"]["values"][WAIT])
    except (KeyError, TypeError, ValueError):
        pass
    try:
        return int(rules["follow_up"]["values"]["days"])
    except (KeyError, TypeError, ValueError):
        raise Problem("the region pack gives no wait before a second email") from None


def check(kind, path):
    """The problems of one email, and the count of its words."""
    folder = os.path.realpath(settings.path("outreach"))
    if os.path.commonpath([folder, os.path.realpath(path)]) != folder or not os.path.isfile(path):
        raise Problem("the email is not a file in the outreach folder of the personal folder")
    with open(path, encoding="utf-8") as f:
        subject, _, body = f.read().partition("\n")
    if not subject.startswith(SUBJECT) or not words(subject[len(SUBJECT):]):
        raise Problem(f"the first line of the email is not '{SUBJECT}' and the subject")
    count, most = len(words(body)), limit(kind)
    problems = []
    if not count:
        problems.append("the email has no text below the subject line")
    if count >= most:
        problems.append(f"the email has {count} words, the region gives fewer than {most}: cut text")
    try:
        phrases = pack_value("avoid_phrases")
    except settings.SettingsError:
        phrases = []
    text = " ".join((subject[len(SUBJECT):] + " " + body).casefold().split())
    problems += [f"the email holds a phrase to avoid: {phrase}" for phrase in phrases
                 if re.search(rf"(?<!\w){re.escape(' '.join(phrase.casefold().split()))}(?!\w)", text)]
    return problems, count, most


def log(row):
    """Add one row to the contact log. An empty log gets the line of the column names first."""
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["date"]):
            raise ValueError
        datetime.date.fromisoformat(row["date"])
    except ValueError:
        raise Problem("the date is not year-month-day") from None
    if row["kind"] not in KINDS:
        raise Problem(f"the kind is not one of: {', '.join(KINDS)}")
    if not row["firm"].strip() or not row["person"].strip():
        raise Problem("the firm and the person need a value")
    path = settings.path("contacts")
    new = not os.path.exists(path) or not os.path.getsize(path)
    with open(path, "a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(COLUMNS)
        writer.writerow([" ".join(row[column].split()) for column in COLUMNS])


def rows():
    """The rows of the contact log, each as a dict. An empty log has no rows."""
    path = settings.path("contacts")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main(args):
    parser = argparse.ArgumentParser(prog="outreach.py", description="The emails to recruiters and the contact log.")
    commands = parser.add_subparsers(dest="command", required=True)
    checker = commands.add_parser("check")
    checker.add_argument("kind", choices=list(KINDS))
    checker.add_argument("file")
    logger = commands.add_parser("log")
    for column in COLUMNS:
        logger.add_argument(f"--{column}", required=column in ("date", "firm", "person", "kind"), default="")
    commands.add_parser("list")
    commands.add_parser("wait")
    try:
        given = parser.parse_args(args)
    except SystemExit as stop:
        return 2 if stop.code else 0
    try:
        if given.command == "check":
            problems, count, most = check(given.kind, settings.given(given.file))
            for problem in problems:
                print(f"FAILED: {problem}")
            if not problems:
                print(f"passed: {count} words, the region gives fewer than {most}")
            return 1 if problems else 0
        if given.command == "log":
            log({column: getattr(given, column) for column in COLUMNS})
            print("added: one row of the contact log")
            return 0
        if given.command == "wait":
            print(f"a second email after no answer: {wait()} days or more after the first email")
            return 0
        found = rows()
        for row in found:
            print(" | ".join(row.get(column) or "" for column in COLUMNS))
        print(f"{len(found)} rows")
        return 0
    except (Problem, settings.SettingsError, OSError) as problem:
        print(f"outreach: {problem}", file=sys.stderr)
        return 2
    except (ValueError, IndexError):  # a file that is not text, a path that cannot be compared, a profile with no pack
        print("outreach: a file cannot be read as text, or the profile names no region pack", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
