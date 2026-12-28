#!/usr/bin/env python3
"""The answers of a form of an application, the answer file of "forms by hand", and the local test form.

  python3 scripts/apply_form.py answer KEY...        print the answers of these fields as JSON. Exit 3: the
                                                     profile holds no answer for one field or more. The
                                                     answers that it holds are printed, and each other field
                                                     is named: the application command says what follows.
  python3 scripts/apply_form.py remember KEY VALUE   save an answer that the user gave for each later form.
  python3 scripts/apply_form.py by-hand FOLDER [KEY...]   forms by hand: write the answers and the files of the
                                                     application my/applications/FOLDER to its file
                                                     ANSWER_FILE. The user fills the form with it.
  python3 scripts/apply_form.py page                 show the local test form at a free port of this computer.
                                                     The first line is its address. Stop it with a signal: the
                                                     last line is the count of submissions, and exit 1 says
                                                     that a form was submitted.

A KEY is the name of one answer, in small letters with "_" between words. A key of PERSON is a
contact value of the profile. Each other key is an entry of the block form_answers of the profile.
Setup asks one time for the answers that many forms want (the forms step). A key of SENSITIVE is
never asked in setup and never guessed: the user gives it one time, when a form requires it.
No command sends a thing: the test form is a page of this computer, and it keeps nothing.
Test: python3 scripts/test_apply_form.py
"""
import http.server
import json
import os
import re
import signal
import sys

sys.dont_write_bytecode = True
import settings  # noqa: E402

PERSON = ("name", "email", "phone", "street", "postcode", "city", "country")
SENSITIVE = ("health", "birth_date", "nationality", "marital_status", "religion", "criminal_record",
             "current_pay", "past_pay")
KEY = re.compile(r"[a-z][a-z0-9_]*")
SECRET = re.compile(r"pass(word|code|phrase)?|pin|token|secret|login_code|(api_|access_)?key|otp|tan")  # never an answer of a form
ANSWER_FILE = "form-answers.md"
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test-form.html")
STOP = 3  # the exit code of an unknown answer


def answer(key):
    """The answer of the user for one field. None when the profile holds none."""
    field = f"profile.person.{key}" if key in PERSON else f"profile.form_answers.{key}"
    try:
        return settings.get(field)
    except settings.SettingsError as error:
        if str(error).startswith("missing"):
            return None
        raise


def answers(keys):
    """(the answers that the profile holds, the keys with no answer), both in the order of the keys."""
    found = {key: answer(key) for key in keys}
    return {k: v for k, v in found.items() if v is not None}, [k for k, v in found.items() if v is None]


def saved():
    """Each answer that the profile holds: the contact values, then the block of the form answers."""
    try:
        block = settings.get("profile.form_answers")
    except settings.SettingsError as error:
        if not str(error).startswith("missing"):
            raise
        block = {}
    return answers(PERSON)[0], {key: value for key, value in block.items() if value not in (None, "")}


def by_hand(folder, keys=()):
    """Write the answer file of one application. Its path."""
    place = os.path.join(settings.path("applications"), folder)
    if os.path.basename(folder) != folder or folder.startswith(".") or not os.path.isdir(place):
        raise ValueError("no folder of an application has this name")
    person, block = saved()
    files = sorted(name for name in os.listdir(place) if name.lower().endswith(".pdf"))
    unknown = [key for key in keys if key not in person and key not in block]
    lines = [f"# Form answers: {folder}", "", "Fill the form yourself with these answers. Nothing was sent.", "",
             "## Contact", *(f"- {key}: {value}" for key, value in person.items()), "",
             "## Saved answers", *(f"- {key}: {value}" for key, value in block.items())]
    if unknown:
        lines += ["", "## No answer is saved", "Give these answers yourself at their fields.",
                  *(f"- {key}" + (" (sensitive)" if key in SENSITIVE else "") for key in unknown)]
    lines += ["", "## Files to upload", *(f"- {name}" for name in files)]
    if not files:
        lines.append("No PDF is in the folder: compile the documents first.")
    lines += ["", "The files are in the folder of this application. A certificate that the form asks for "
              "is in the folder documents of the personal folder."]
    target = os.path.join(place, ANSWER_FILE)
    with open(target, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return target


class Form(http.server.BaseHTTPRequestHandler):
    """The test form. It counts each submission and keeps nothing of it."""

    def reply(self, body, kind="text/html; charset=utf-8"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 - the name is the interface
        if self.path == "/state":
            return self.reply(json.dumps({"submissions": self.server.submissions}).encode(), "application/json")
        with open(PAGE, "rb") as f:
            self.reply(f.read())

    def do_POST(self):  # noqa: N802
        left = int(self.headers.get("Content-Length") or 0)
        while left > 0:  # read the body and keep nothing of it
            part = self.rfile.read(min(left, 65536))
            if not part:
                break
            left -= len(part)
        self.server.submissions += 1
        self.reply(b"<p>The test form was submitted. Nothing left this computer, and nothing was kept.</p>")

    def log_message(self, *args):  # no line for each request
        pass


def server():
    """The test form at a free port of this computer, not started yet."""
    made = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Form)
    made.submissions = 0
    return made


def page():
    made = server()

    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    try:
        print(f"http://127.0.0.1:{made.server_address[1]}/", flush=True)
        made.serve_forever()
    except KeyboardInterrupt:
        pass
    made.server_close()
    print(f"submissions: {made.submissions}", flush=True)
    return 1 if made.submissions else 0


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    keys = rest[1:] if command == "by-hand" else rest[:1] if command == "remember" else rest
    usable = {"answer": len(rest) >= 1, "remember": len(rest) == 2, "by-hand": len(rest) >= 1, "page": not rest}
    if not usable.get(command) or not all(KEY.fullmatch(key) for key in keys):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        if command == "page":
            return page()
        if command == "remember":
            if any(SECRET.fullmatch(word) for word in (rest[0], *rest[0].split("_"))):
                print("apply_form: a password, a code or a key is never saved", file=sys.stderr)
                return 2
            if rest[0] in PERSON:
                print(f"apply_form: {rest[0]} is a contact value of the profile, not a form answer", file=sys.stderr)
                return 2
            settings.set(f"profile.form_answers.{rest[0]}", rest[1])
            print(f"saved: profile.form_answers.{rest[0]}")
        elif command == "by-hand":
            print(by_hand(rest[0], keys))
        else:
            found, unknown = answers(keys)
            print(json.dumps(found, ensure_ascii=False, indent=2))
            if unknown:
                for key in unknown:
                    kind = "a sensitive answer: only the user gives it" if key in SENSITIVE \
                        else "the profile holds no answer"
                    print(f"unknown answer: {key} ({kind})", file=sys.stderr)
                print("Guess no answer. Take one only from a file of the user that shows it. A field that the form "
                      "requires and that no file answers: the user gives it.", file=sys.stderr)
                return STOP
    except settings.SettingsError as error:
        print(f"apply_form: {error}", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"apply_form: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
