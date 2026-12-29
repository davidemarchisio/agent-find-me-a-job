#!/usr/bin/env python3
"""The answers of a form of an application, the answer file of "forms by hand", and the local test form.

  python3 scripts/apply_form.py answer               the list: each saved answer with its question, as JSON.
                                                     An answer with no question has the state "confirm".
  python3 scripts/apply_form.py answer KEY...        print the answers of these fields as JSON. Exit 3: the
                                                     profile holds no answer for one field or more, or an
                                                     answer has no question. The answers that it holds are
                                                     printed, and each other field is named: the application
                                                     command says what follows.
  python3 scripts/apply_form.py remember KEY VALUE QUESTION   save an answer that the user gave for each later
                                                     form, with its question in plain words. A yes or a no
                                                     alone is refused: the answer is a sentence that holds
                                                     the subject.
  python3 scripts/apply_form.py by-hand FOLDER [KEY...]   forms by hand: write the contact values, the answers of the
                                                     named fields and the files of the application
                                                     my/applications/FOLDER to its file ANSWER_FILE. The user
                                                     fills the form with it. A saved answer that no KEY names
                                                     is not in the file: one line names it, with no
                                                     answer. The file is in English. The agent writes it in the
                                                     language of the ad after this command, and changes no fact.
  python3 scripts/apply_form.py page                 show the local test form at a free port of this computer.
                                                     The first line is its address. Stop it with a signal: the
                                                     last line is the count of submissions, and exit 1 says
                                                     that a form was submitted.
  python3 scripts/apply_form.py fields               the fields of the local test form: the names for `answer`,
                                                     the fields for a file, and the boxes.

A KEY is the name of one answer, in small letters with "_" between words. A key of PERSON is a
contact value of the profile. Each other key is an entry of the block form_answers of the profile.
Setup asks one time for the answers that many forms want (the forms step). A key of SENSITIVE is
never asked in setup and never guessed: the user gives it one time, when a form requires it.
Each answer keeps its question (the block form_questions of the profile): a field of a form is matched
by the question, not only by the key. An answer with no question was saved before the questions were
kept. What it means is not sure, so no form uses it: the user says one time what it means, and `remember` saves
it again with its question.
The right to work has one name: PERMIT. A KEY with the name OLD_PERMIT means it too, and an answer that an older
version saved under that name counts until `remember` replaces it.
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
import latex_build  # noqa: E402
import settings  # noqa: E402
import setup_cv  # noqa: E402

PERSON = ("name", "email", "phone", "street", "postcode", "city", "country",
          "linkedin", "github", "website")  # the three web addresses are optional: a user can have none
SENSITIVE = ("health", "birth_date", "nationality", "marital_status", "religion", "criminal_record",
             "current_pay", "past_pay")
PERMIT, OLD_PERMIT = "work_permit", "right_to_work"
KEY = re.compile(r"[a-z][a-z0-9_]*")
SECRET = re.compile(r"pass(word|code|phrase)?|pin|token|secret|login_code|(api_|access_)?key|otp|tan")  # never an answer of a form
ANSWER_FILE = "form-answers.md"
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test-form.html")
STOP = 3  # the exit code of an unknown answer
CONFIRM = "confirm"  # the state of an answer that was saved with no question
# A yes or a no alone can be read in two ways: "no" to "do you need a permit?" is "yes" to "may you work here?".
BARE = ("yes", "no", "y", "n", "true", "false", "ja", "nein", "sim", "não", "nao", "si", "sì", "oui", "non")


def _value(field):
    try:
        return settings.get(field)
    except settings.SettingsError as error:
        if str(error).startswith("missing"):
            return None
        raise


def _place(key):
    """The name under which the profile holds this answer."""
    return OLD_PERMIT if key == PERMIT and _value(f"profile.form_answers.{OLD_PERMIT}") else key


def question(key):
    """The question of one form answer, or None when none is saved."""
    return _value(f"profile.form_questions.{_place(key)}")


def usable(key):
    """True for a contact value and for a form answer that has its question."""
    return key in PERSON or bool(question(key))


def answer(key):
    """The answer of the user for one field. None when the profile holds none."""
    if key == "country":  # the country of the address, as the header prints it. The profile field `country` is the one of the search
        return setup_cv.country_name()
    return _value(f"profile.person.{key}" if key in PERSON else f"profile.form_answers.{_place(key)}")


def answers(keys):
    """(the answers that the profile holds, the keys with no answer), both in the order of the keys.
    An answer with no question is no answer here: the user says first what it means."""
    found = {key: answer(key) if usable(key) else None for key in keys}
    return {k: v for k, v in found.items() if v is not None}, [k for k, v in found.items() if v is None]


def listed():
    """Each saved form answer with its question. An answer with no question has the state "confirm"."""
    return [{"key": key, "question": question(key), "answer": value} if question(key) else
            {"key": key, "answer": value, "state": CONFIRM} for key, value in saved()[1].items()]


def saved():
    """Each answer that the profile holds: the contact values, then the block of the form answers."""
    block = _value("profile.form_answers") or {}
    if block.get(OLD_PERMIT):
        block[PERMIT] = block.pop(OLD_PERMIT)
    return answers(PERSON)[0], {key: value for key, value in block.items() if value not in (None, "")}


def by_hand(folder, keys=()):
    """Write the answer file of one application. Its path."""
    place = os.path.join(settings.path("applications"), folder)
    if os.path.basename(folder) != folder or folder.startswith(".") or not os.path.isdir(place):
        raise ValueError("no folder of an application has this name")
    person, block = saved()
    files = sorted(name for name in os.listdir(place) if name.lower().endswith(".pdf"))
    # A plain file is left out only when its copy with the name for an employer is in the folder.
    files = [name for name in files if not any(latex_build.sent(other, name) for other in files)]
    person.setdefault("country", "not known: ask the user")  # a form asks for it, and the country of the search is no answer
    unknown = [key for key in keys if key not in person and key not in block]
    left = [key.replace("_", " ") for key in block if key not in keys]
    block = {key: value for key, value in block.items() if key in keys}
    unsure = [key for key in block if not question(key)]
    lines = [f"# Form answers: {folder}", "", "Fill the form yourself with these answers. Nothing was sent.", "",
             "## Contact", *(f"- {key}: {value}" for key, value in person.items()), "",
             "## Saved answers", *(f"- {key} ({question(key)}): {value}" for key, value in block.items() if key not in unsure)]
    if left:
        lines += ["", f"You saved these answers too. The form does not ask for them, so they are not here: {', '.join(left)}."]
    if unsure:
        lines +=["", "## Confirm first", "These answers were saved with no question. Check what each one means "
                  "before you use it.", *(f"- {key}: {block[key]}" for key in unsure)]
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
    fits = {"answer": True, "remember": len(rest) == 3, "by-hand": len(rest) >= 1, "page": not rest, "fields": not rest}
    if not fits.get(command) or not all(KEY.fullmatch(key) for key in keys):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        if command == "page":
            return page()
        if command == "fields":
            with open(PAGE, encoding="utf-8") as f:
                found = re.findall(r'<input type="(\w+)" name="(\w+)"', f.read())
            for label, kinds in (("answers", None), ("files", "file"), ("boxes, never ticked in a test", "checkbox")):
                print(f"{label}: " + " ".join(name for kind, name in found if (kind == kinds if kinds else kind not in ("file", "checkbox"))))
            return 0
        keys = [PERMIT if key == OLD_PERMIT else key for key in keys]
        if command == "remember":
            if any(SECRET.fullmatch(word) for word in (rest[0], *rest[0].split("_"))):
                print("apply_form: a password, a code or a key is never saved", file=sys.stderr)
                return 2
            if rest[0] in PERSON:
                field = setup_cv.LAND if rest[0] == "country" else rest[0]
                print(f"apply_form: {rest[0]} is a contact value of the profile, not a form answer. Save the answer of the user "
                      f"with `python3 scripts/setup_cv.py line {field} '<value>'`", file=sys.stderr)
                return 2
            if not rest[1].strip() or not rest[2].strip():
                print("apply_form: an answer needs its question in plain words: remember KEY VALUE QUESTION", file=sys.stderr)
                return 2
            if rest[1].strip().strip(".!").lower() in BARE:
                print("apply_form: a yes or a no alone can be read in two ways. Save the answer as a full sentence that "
                      "holds the subject, for example \"I need no work permit for <country>\"", file=sys.stderr)
                return 2
            settings.set(f"profile.form_answers.{keys[0]}", rest[1])
            settings.set(f"profile.form_questions.{keys[0]}", rest[2])
            if keys[0] == PERMIT:
                settings.clear(f"profile.form_answers.{OLD_PERMIT}")
                settings.clear(f"profile.form_questions.{OLD_PERMIT}")
            print(f"saved: profile.form_answers.{keys[0]}, with its question")
        elif command == "by-hand":
            print(by_hand(rest[0], keys))
            print("Now write this file in the language of the ad: each heading, sentence, label and answer. Change no fact, "
                  "no number, no name and no file name (step 7B of the application command).", file=sys.stderr)
        elif not keys:
            print(json.dumps(listed(), ensure_ascii=False, indent=2))
        else:
            found, unknown = answers(keys)
            print(json.dumps(found, ensure_ascii=False, indent=2))
            if unknown:
                for key in unknown:
                    kind = "a sensitive answer: only the user gives it" if key in SENSITIVE \
                        else "saved with no question: the user says first what it means, then `remember` saves " \
                             "it with its question" if answer(key) is not None \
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
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
