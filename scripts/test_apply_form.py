#!/usr/bin/env python3
"""Tests of the form answers, the answer file of "forms by hand", the local test form and the form browser.

Each test works on a copy of the example person in a new folder. No test starts a real browser:
the form browser of the tests is a small program that answers on the port.

Run: python3 scripts/test_apply_form.py
"""
import contextlib
import html.parser
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import apply_form  # noqa: E402
import settings  # noqa: E402
import system  # noqa: E402
import setup_browser  # noqa: E402
import setup_state  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
FOLDER = "beispiel-logistik-lagerleiter"
COMMAND = ".claude/commands/apply.md"


class Fields(html.parser.HTMLParser):
    """The inputs of a page as {name: type}, and its buttons."""

    def __init__(self):
        super().__init__()
        self.inputs, self.buttons = {}, 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "input":
            self.inputs[attrs["name"]] = attrs["type"]
        self.buttons += tag == "button"


def page_fields():
    reader = Fields()
    with open(apply_form.PAGE, encoding="utf-8") as f:
        reader.feed(f.read())
    return reader


def text_fields():
    return [name for name, kind in page_fields().inputs.items() if kind not in ("file", "checkbox")]


class PersonCase(unittest.TestCase):
    def setUp(self):
        self.my = os.path.join(tempfile.mkdtemp(), "my")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.my))
        shutil.copytree(PERSON, self.my)
        self.old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if self.old is None
                        else os.environ.__setitem__(settings.VARIABLE, self.old))

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = apply_form.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def profile(self):
        with open(os.path.join(self.my, "profile.json"), encoding="utf-8") as f:
            return json.load(f)


class AnswerTest(PersonCase):
    def test_the_example_person_has_an_answer_for_each_text_field_of_the_test_form(self):
        code, out, _ = self.run_main("answer", *text_fields())
        self.assertEqual(code, 0)
        profile = self.profile()
        self.assertEqual(json.loads(out), {name: {**profile["form_answers"], **profile["person"], "country": "Deutschland"}[name]
                                           for name in text_fields()})

    def test_the_country_of_a_form_is_the_one_of_the_address_and_never_the_one_of_the_search(self):
        settings.set("profile.person.print_country", "off")  # the user answered "leave it out"
        code, out, err = self.run_main("answer", "name", "country")
        self.assertEqual((code, list(json.loads(out))), (apply_form.STOP, ["name"]))
        self.assertIn("unknown answer: country", err)
        code, _, err = self.run_main("remember", "country", "Musterland", "In which country do you live?")
        self.assertEqual(code, 2)
        self.assertIn("setup_cv.py line country_name", err)  # never the field of the country of the search
        self.make_application()
        _, place, _ = self.run_main("by-hand", FOLDER, "country")
        with open(place.strip(), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text.count("- country"), 1)
        self.assertIn("- country: not known: ask the user\n", text.split("## Saved answers")[0])
        settings.set("profile.person.country_name", "Musterland")
        self.assertEqual(json.loads(self.run_main("answer", "country")[1]), {"country": "Musterland"})

    def test_an_unknown_answer_is_named_and_the_saved_answers_are_printed(self):
        code, out, err = self.run_main("answer", "name", "shift_work", "email")
        person = self.profile()["person"]
        self.assertEqual(code, apply_form.STOP)
        self.assertEqual(json.loads(out), {"name": person["name"], "email": person["email"]})  # the form goes on with them
        self.assertIn("unknown answer: shift_work", err)
        self.assertIn("Guess no answer", err)
        self.assertNotIn(person["email"], err)

    def test_a_removed_answer_of_the_test_form_is_named(self):
        profile = self.profile()
        del profile["form_answers"]["notice_period"]
        with open(os.path.join(self.my, "profile.json"), "w", encoding="utf-8") as f:
            json.dump(profile, f)
        code, out, err = self.run_main("answer", *text_fields())
        self.assertEqual(code, apply_form.STOP)
        self.assertNotIn("notice_period", json.loads(out))
        self.assertIn("unknown answer: notice_period", err)

    def test_a_sensitive_answer_is_never_known_before_the_user_gave_it(self):
        for key in apply_form.SENSITIVE:
            with self.subTest(key=key):
                code, out, err = self.run_main("answer", key)
                self.assertEqual((code, json.loads(out)), (apply_form.STOP, {}))
                self.assertIn("only the user gives it", err)

    def test_setup_asks_one_time_for_the_gender_and_the_disability_status_so_they_are_saved_answers(self):
        for key in ("gender", "disability"):
            self.assertNotIn(key, apply_form.SENSITIVE)
            self.assertEqual(self.run_main("answer", key)[0], apply_form.STOP)  # the example person saved none
            self.run_main("remember", key, "prefer not to say", f"What do I choose in the field {key} of a form?")
            code, out, _ = self.run_main("answer", key)
            self.assertEqual((code, json.loads(out)), (0, {key: "prefer not to say"}))

    def test_remember_saves_an_answer_and_then_the_form_goes_on(self):
        self.assertEqual(self.run_main("remember", "shift_work", "Ich arbeite auch in Schichten", "Do you work in shifts?")[0], 0)
        self.assertEqual(self.profile()["form_answers"]["shift_work"], "Ich arbeite auch in Schichten")
        code, out, _ = self.run_main("answer", "shift_work")
        self.assertEqual((code, json.loads(out)), (0, {"shift_work": "Ich arbeite auch in Schichten"}))

    def test_a_web_address_of_the_profile_is_a_contact_value_and_a_missing_one_is_named(self):
        code, out, err = self.run_main("answer", "linkedin", "github")
        self.assertEqual(code, apply_form.STOP)
        self.assertEqual(json.loads(out), {"linkedin": self.profile()["person"]["linkedin"]})
        self.assertIn("unknown answer: github", err)
        self.assertEqual(self.run_main("remember", "github", "github.com/max-mustermann-example", "Your GitHub address?")[0], 2)  # the profile holds it
        settings.set("profile.person.github", "github.com/max-mustermann-example")
        code, out, _ = self.run_main("answer", "github")
        self.assertEqual((code, json.loads(out)), (0, {"github": "github.com/max-mustermann-example"}))

    def test_the_save_of_an_answer_needs_its_question_and_the_list_prints_both(self):
        for args in (["remember", "shift_work", "I work in shifts too"], ["remember", "shift_work", "I work in shifts too", " "]):
            self.assertEqual(self.run_main(*args)[0], 2)
        self.assertNotIn("shift_work", self.profile()["form_answers"])
        self.assertEqual(self.run_main("remember", "shift_work", "I work in shifts too", "Do you work in shifts?")[0], 0)
        code, out, _ = self.run_main("answer")  # no key: the list
        self.assertEqual(code, 0)
        listed = {entry["key"]: entry for entry in json.loads(out)}
        self.assertEqual(listed["shift_work"], {"key": "shift_work", "question": "Do you work in shifts?",
                                                "answer": "I work in shifts too"})
        self.assertEqual(set(listed), set(self.profile()["form_answers"]))
        self.assertTrue(all(entry.get("question") for entry in listed.values()))  # the example person: each answer has its question

    def test_a_yes_or_a_no_alone_is_refused_and_a_sentence_with_the_subject_is_saved(self):
        ask = "Do you need a visa or a work permit to work in Germany?"
        for bare in ("No", "no.", "yes", "Nein", "sim", " NO "):
            with self.subTest(bare=bare):
                code, _, err = self.run_main("remember", "permit_answer", bare, ask)
                self.assertEqual(code, 2)
                self.assertIn("a full sentence that holds the subject", err)
        self.assertNotIn("permit_answer", self.profile()["form_answers"])
        self.assertEqual(self.run_main("remember", "permit_answer", "I need no work permit for Germany", ask)[0], 0)

    def test_an_old_answer_with_no_question_is_marked_confirm_and_no_form_uses_it_before_the_user_says_what_it_means(self):
        # A profile from before the questions were kept: the one word "No" for the field of the right to work.
        profile = self.profile()
        profile["form_answers"]["work_permit"] = "No"
        del profile["form_questions"]["work_permit"]
        with open(os.path.join(self.my, "profile.json"), "w", encoding="utf-8") as f:
            json.dump(profile, f)
        listed = {entry["key"]: entry for entry in json.loads(self.run_main("answer")[1])}
        self.assertEqual(listed["work_permit"], {"key": "work_permit", "answer": "No", "state": "confirm"})
        code, out, err = self.run_main("answer", "name", "work_permit")
        self.assertEqual(code, apply_form.STOP)
        self.assertEqual(list(json.loads(out)), ["name"])  # the form does not get the old answer
        self.assertIn("unknown answer: work_permit (saved with no question: the user says first what it means", err)
        self.make_application()
        _, place, _ = self.run_main("by-hand", FOLDER, "work_permit")
        with open(place.strip(), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("## Confirm first", text)
        self.assertIn("- work_permit: No\n", text.split("## Confirm first")[1])
        self.assertNotIn("work_permit", text.split("## Confirm first")[0])
        # The user says one time what it means: the answer is saved as a sentence with its question, and the form uses it.
        self.assertEqual(self.run_main("remember", "work_permit", "I need no work permit for Germany",
                                       "Do you need a visa or a work permit to work in Germany?")[0], 0)
        code, out, _ = self.run_main("answer", "work_permit")
        self.assertEqual((code, json.loads(out)), (0, {"work_permit": "I need no work permit for Germany"}))

    def test_the_right_to_work_has_one_name_in_the_form_the_profile_and_the_texts(self):
        self.assertIn("work_permit", text_fields())
        self.assertNotIn("right_to_work", text_fields())
        saved = self.profile()["form_answers"]["work_permit"]
        for name in ("work_permit", "right_to_work"):  # an agent that writes the second name gets the one answer
            code, out, _ = self.run_main("answer", name)
            self.assertEqual((code, json.loads(out)), (0, {"work_permit": saved}))
        settings.clear("profile.form_answers.work_permit")  # with no saved answer the field is named, and nothing is guessed
        code, out, err = self.run_main("answer", "name", "right_to_work")
        self.assertEqual((code, list(json.loads(out))), (apply_form.STOP, ["name"]))
        self.assertIn("unknown answer: work_permit (the profile holds no answer)", err)
        with open(os.path.join(ROOT, ".claude", "commands", "apply.md"), encoding="utf-8") as f:
            self.assertIn("A field that asks for the right to work, for a visa or for a work permit gets the saved answer "
                          "`work_permit`", f.read())

    def test_a_profile_of_an_older_version_with_the_second_name_gives_its_answer_and_a_new_answer_replaces_it(self):
        settings.set("profile.form_answers.right_to_work", "I may work in Germany as a citizen of the EU")
        settings.set("profile.form_questions.right_to_work", "May you work in Germany?")
        self.assertEqual(json.loads(self.run_main("answer", "work_permit")[1]),
                         {"work_permit": "I may work in Germany as a citizen of the EU"})
        listed = {entry["key"]: entry for entry in json.loads(self.run_main("answer")[1])}
        self.assertNotIn("right_to_work", listed)
        self.assertEqual(listed["work_permit"]["question"], "May you work in Germany?")
        self.assertEqual(self.run_main("remember", "right_to_work", "I have a permit for Germany", "Which permit do you have?")[0], 0)
        profile = self.profile()
        self.assertEqual(profile["form_answers"]["work_permit"], "I have a permit for Germany")
        for block in ("form_answers", "form_questions"):
            self.assertNotIn("right_to_work", profile[block])  # one answer: the two never differ

    def make_application(self):
        os.makedirs(os.path.join(self.my, "applications", FOLDER), exist_ok=True)

    def test_remember_does_not_change_a_contact_value(self):
        self.assertEqual(self.run_main("remember", "email", "other@other.example", "Your email address?")[0], 2)
        with open(os.path.join(PERSON, "profile.json"), encoding="utf-8") as f:
            self.assertEqual(self.profile(), json.load(f))

    def test_remember_saves_no_password_no_code_and_no_key(self):
        before = self.profile()
        for key in ("password", "portal_password", "token", "api_key", "login_code", "pin", "key"):
            with self.subTest(key=key):
                code, _, err = self.run_main("remember", key, "x", "What is it?")
                self.assertEqual(code, 2)
                self.assertIn("never saved", err)
        self.assertEqual(self.profile(), before)
        self.assertEqual(self.run_main("remember", "shipping_experience", "drei Jahre im Versand", "How much shipping experience do you have?")[0], 0)

    def test_a_name_that_is_no_key_and_a_wrong_command_are_refused(self):
        for args in (["answer", "Name"], ["answer", "a.b"], ["answer", "../x"], ["remember", "a"],
                     ["by-hand"], ["by-hand", FOLDER, "A"], ["page", "x"], ["fill"], []):
            with self.subTest(args=args):
                self.assertEqual(self.run_main(*args)[0], 2)

    def test_a_profile_that_cannot_be_read_is_an_error_and_not_an_unknown_answer(self):
        with open(os.path.join(self.my, "profile.json"), "w", encoding="utf-8") as f:
            f.write("{")
        self.assertEqual(self.run_main("answer", "name")[0], 1)


class ByHandTest(PersonCase):
    def make_files(self):
        for name in ("cv.pdf", "cover-letter.pdf"):
            with open(os.path.join(self.my, "applications", FOLDER, name), "wb"):
                pass

    def test_the_answer_file_holds_the_answers_and_the_files_and_is_the_one_of_the_example(self):
        self.make_files()
        code, out, err = self.run_main("by-hand", FOLDER, *text_fields())
        target = os.path.join(self.my, "applications", FOLDER, apply_form.ANSWER_FILE)
        self.assertEqual((code, out.strip()), (0, target))
        self.assertIn("in the language of the ad", err)  # the tool writes English: the agent translates the file
        with open(target, encoding="utf-8") as f:
            text = f.read()
        profile = self.profile()
        asked = [profile["form_answers"][name] for name in ("notice_period", "earliest_start", "work_permit")]
        contact = {**profile["person"], "country": "Deutschland"}  # the country of the address, by its name
        for value in (*contact.values(), *asked, "cv.pdf", "cover-letter.pdf"):
            self.assertIn(value, text)
        self.assertNotIn("No answer is saved", text)
        with open(os.path.join(PERSON, "applications", FOLDER, apply_form.ANSWER_FILE), encoding="utf-8") as f:
            self.assertEqual(text, f.read())
        # with the copies that an employer gets in the folder, the file names them and not the plain files
        with open(os.path.join(self.my, "applications", FOLDER, "CV_Max_Mustermann_Beispiel_Lagerleiter.pdf"), "wb"):
            pass
        self.run_main("by-hand", FOLDER, *text_fields())
        with open(target, encoding="utf-8") as f:
            files = f.read().split("## Files to upload\n")[1]
        self.assertIn("- CV_Max_Mustermann_Beispiel_Lagerleiter.pdf\n", files)
        self.assertNotIn("- cv.pdf", files)
        self.assertIn("- cover-letter.pdf\n", files)  # a plain file with no copy stays in the list
        letter = os.path.join(self.my, "applications", FOLDER, "Anschreiben_Max_Mustermann_Beispiel_Lagerleiter.pdf")
        with open(letter, "wb"):
            pass
        self.run_main("by-hand", FOLDER, *text_fields())
        with open(target, encoding="utf-8") as f:  # its copy has a name in the language of the letter
            self.assertNotIn("- cover-letter.pdf", f.read())
        os.remove(letter)
        os.remove(os.path.join(self.my, "applications", FOLDER, "CV_Max_Mustermann_Beispiel_Lagerleiter.pdf"))
        with open(os.path.join(self.my, "applications", FOLDER, "zeugnis.pdf"), "wb"):
            pass
        self.run_main("by-hand", FOLDER, *text_fields())
        with open(target, encoding="utf-8") as f:  # another PDF in the folder removes no document from the list
            self.assertIn("- cover-letter.pdf\n- cv.pdf\n- zeugnis.pdf\n", f.read())

    def test_the_answer_file_holds_no_saved_answer_that_the_form_does_not_ask_for(self):
        for key in ("salary_expectation", "gender", "disability"):
            self.run_main("remember", key, f"the answer for {key}", f"The question for {key}?")
        settings.set("profile.form_answers.old_answer", "an answer with no question")
        for keys, there in (((), ()), (("gender", "name"), ("gender",))):
            _, out, _ = self.run_main("by-hand", FOLDER, *keys)
            with open(out.strip(), encoding="utf-8") as f:
                text = f.read()
            self.assertIn(self.profile()["person"]["email"], text)  # the contact values are always there
            for key in (*self.profile()["form_answers"], "old_answer"):
                self.assertEqual(f"- {key} " in text or f"- {key}:" in text, key in there, (keys, key))
            # one line names the answers that were left out, and no answer of them is in the file
            line = next(line for line in text.splitlines() if "they are not here" in line)
            self.assertIn("salary expectation", line)
            self.assertEqual("gender" in line, "gender" not in there)
            self.assertNotIn("the answer for salary_expectation", text)

    def test_the_application_command_writes_the_answer_file_in_the_language_of_the_ad(self):
        with open(os.path.join(ROOT, COMMAND), encoding="utf-8") as f:
            part = f.read().split("**The language of the ad.**")[1].split("\n\n")[0]
        for words in ("Write it in the language of the ad", "Change no fact, no number, no name and no file name", "Do this with `test` too"):
            self.assertIn(words, part)

    def test_the_answer_file_names_each_field_with_no_saved_answer(self):
        _, out, _ = self.run_main("by-hand", FOLDER, "name", "shift_work", "health")
        with open(out.strip(), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("- shift_work\n", text)
        self.assertIn("- health (sensitive)\n", text)
        self.assertIn("No PDF is in the folder", text)

    def test_the_answer_file_is_written_only_into_a_folder_of_an_application(self):
        outside = os.path.join(os.path.dirname(self.my), "outside")
        os.mkdir(outside)
        for folder in ("no-such-application", "../outside", outside, ".", ".."):
            with self.subTest(folder=folder):
                self.assertEqual(self.run_main("by-hand", folder)[0], 1)
        self.assertEqual(os.listdir(outside), [])
        self.assertNotIn(apply_form.ANSWER_FILE, os.listdir(os.path.join(self.my, "applications")))


class PageTest(unittest.TestCase):
    def setUp(self):
        self.server = apply_form.server()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}/"

    def state(self):
        with urllib.request.urlopen(self.address + "state", timeout=10) as answer:
            return json.load(answer)

    def test_the_page_is_served_and_a_read_is_no_submission(self):
        with urllib.request.urlopen(self.address, timeout=10) as answer:
            with open(apply_form.PAGE, "rb") as f:
                self.assertEqual(answer.read(), f.read())
        self.assertEqual(self.state(), {"submissions": 0})

    def test_a_submission_is_counted(self):
        with urllib.request.urlopen(self.address + "submit", data=b"name=x", timeout=10) as answer:
            self.assertIn(b"Nothing left this computer", answer.read())
        self.assertEqual(self.state(), {"submissions": 1})

    def test_the_test_form_has_a_file_field_a_declaration_and_one_button(self):
        fields = page_fields()
        self.assertEqual(sorted(kind for kind in fields.inputs.values() if kind in ("file", "checkbox")),
                         ["checkbox", "file", "file"])
        self.assertEqual(fields.buttons, 1)
        self.assertTrue(all(apply_form.KEY.fullmatch(name) for name in fields.inputs))

    def test_the_page_command_prints_its_address_and_the_count_and_fails_after_a_submission(self):
        for posts, code in ((0, 0), (1, 1)):
            with self.subTest(posts=posts):
                process = subprocess.Popen([sys.executable, "-B", os.path.join(ROOT, "scripts", "apply_form.py"), "page"],
                                           stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True)
                self.addCleanup(process.stdout.close)
                self.addCleanup(process.kill)
                address = process.stdout.readline().strip()
                for _ in range(posts):
                    urllib.request.urlopen(address + "submit", data=b"x=1", timeout=10).close()
                process.terminate()
                self.assertEqual(process.stdout.read().strip(), f"submissions: {posts}")
                self.assertEqual(process.wait(timeout=10), code)


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@unittest.skipUnless(shutil.which("bash") and shutil.which("curl"), "the form browser script needs bash and curl")
class FormBrowserTest(PersonCase):
    SCRIPT = os.path.join(ROOT, "scripts", "form_browser.sh")

    def run_script(self, **more):
        return subprocess.run([self.SCRIPT], env={**os.environ, settings.VARIABLE: self.my, **more},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)

    def program(self, body):
        """A program in the place of the browser. It writes its arguments and its process number."""
        path = os.path.join(os.path.dirname(self.my), "program")
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/" f'bin/sh\necho "$@" > "$0.args"\necho $$ > "$0.pid"\n{body}\n')
        os.chmod(path, 0o755)
        return path

    def set_values(self, program, port):
        self.profile_folder = os.path.join(self.my, "browser-profiles", "form-browser")
        settings.set("computer.browsers.form_browser", program)
        settings.set("computer.ports.form_browser", str(port))
        settings.set("computer.profiles.form_browser", self.profile_folder)

    @unittest.skipIf(sys.platform == "darwin", "macOS finds a browser by its application, not on the search path")
    def test_with_no_values_in_the_computer_file_the_script_names_the_command_that_writes_them(self):
        os.remove(os.path.join(self.my, "computer.json"))
        folder = os.path.join(self.my, "programs")
        os.mkdir(folder)
        os.symlink(sys.executable, os.path.join(folder, system.COMMANDS[0]))  # a browser is on the search path
        done = self.run_script(PATH=folder + os.pathsep + os.environ["PATH"])
        self.assertEqual(done.returncode, 1)
        self.assertIn("python3 scripts/system.py save", done.stderr)

    def test_a_browser_that_is_not_installed_any_more_is_one_line_at_once(self):
        self.set_values(os.path.join(self.my, "no-such-browser"), free_port())
        done = self.run_script()
        self.assertEqual((done.returncode, len(done.stderr.strip().splitlines())), (1, 1), done.stderr)
        self.assertRegex(done.stderr, "Install one of|is not installed")
        self.assertFalse(os.path.exists(self.profile_folder))

    def test_the_browser_is_started_with_its_port_and_its_profile(self):
        port = free_port()
        program = self.program('exec python3 -m http.server --bind 127.0.0.1 "${1#--remote-debugging-port=}"')
        self.set_values(program, port)
        done = self.run_script()

        def stop():
            with open(program + ".pid", encoding="utf-8") as f:
                subprocess.run(["kill", f.read().strip()], check=False)
        self.addCleanup(stop)
        self.assertEqual(done.returncode, 0, done.stderr)
        with open(program + ".args", encoding="utf-8") as f:
            args = f.read().split()
        self.assertEqual(args[:2], [f"--remote-debugging-port={port}", f"--user-data-dir={self.profile_folder}"])
        self.assertTrue(os.path.isdir(self.profile_folder))
        # A second call finds the browser on its port and starts no second one.
        os.remove(program + ".args")
        self.assertEqual(self.run_script().returncode, 0)
        self.assertFalse(os.path.exists(program + ".args"))

    def test_firefox_gets_its_own_options_and_values_and_another_program_on_its_port_is_not_taken_for_it(self):
        port = free_port()
        page = os.path.join(os.path.dirname(self.my), "port.py")
        with open(page, "w", encoding="utf-8") as f:  # it answers as the port of Firefox does
            f.write("import http.server, sys\nclass Page(http.server.BaseHTTPRequestHandler):\n    def do_GET(self):\n"
                    "        self.send_response(400)\n        self.end_headers()\n"
                    f"        self.wfile.write({system.FIREFOX_SIGN.encode()!r} if self.path == '/{system.FIREFOX_PAGE}' else b'')\n"
                    "http.server.HTTPServer(('127.0.0.1', int(sys.argv[1])), Page).serve_forever()\n")
        program = self.program(f'[ "$1" = --version ] && echo "X 156.0" && exit\nexec python3 "{page}" "$3"')
        firefox = os.path.join(os.path.dirname(program), system.FIREFOX_COMMANDS[0])
        os.rename(program, firefox)
        self.set_values(firefox, port)

        def stop():
            with open(firefox + ".pid", encoding="utf-8") as f:
                subprocess.run(["kill", f.read().strip()], check=False)
        other = subprocess.Popen([sys.executable, "-m", "http.server", "--bind", "127.0.0.1", str(port)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        for _ in range(100):
            if subprocess.run(["curl", "-s", f"http://127.0.0.1:{port}/"], capture_output=True).returncode == 0:
                break
            time.sleep(0.05)
        with mock.patch.dict(os.environ, {settings.VARIABLE: self.my}):
            self.assertFalse(setup_browser.answers(port))
        other.kill()
        other.wait()
        done = self.run_script()
        self.addCleanup(stop)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        with open(firefox + ".args", encoding="utf-8") as f:
            self.assertEqual(f.read().split(), ["--no-remote", "--remote-debugging-port", str(port), "--profile", self.profile_folder, "about:blank"])
        with open(os.path.join(self.profile_folder, "user.js"), encoding="utf-8") as f:
            values = f.read()
        for name in ("remote.prefs.recommended", "browser.aboutwelcome.enabled", "browser.shell.checkDefaultBrowser"):
            self.assertIn(f'user_pref("{name}", false);', values)
        os.remove(firefox + ".args")
        self.assertEqual(self.run_script().returncode, 0)  # it answers: no second one is started
        self.assertFalse(os.path.exists(firefox + ".args"))

    def test_firefox_gets_no_folder_that_holds_files_of_the_user(self):
        program = self.program('echo "X 156.0"')
        firefox = os.path.join(os.path.dirname(program), system.FIREFOX_COMMANDS[0])
        os.rename(program, firefox)
        self.set_values(firefox, free_port())
        os.makedirs(self.profile_folder)
        with open(os.path.join(self.profile_folder, "prefs.js"), "w", encoding="utf-8") as f:
            f.write("mine\n")
        done = self.run_script()
        self.assertEqual((done.returncode, len(done.stderr.strip().splitlines())), (1, 1), done.stderr)
        self.assertIn("did not make", done.stderr)
        self.assertEqual(os.listdir(self.profile_folder), ["prefs.js"])

    def test_a_firefox_that_is_too_old_is_one_line_at_once_and_makes_no_profile(self):
        program = self.program('echo "X 140.3"')
        firefox = os.path.join(os.path.dirname(program), system.FIREFOX_COMMANDS[0])
        os.rename(program, firefox)
        self.set_values(firefox, free_port())
        done = self.run_script()
        self.assertEqual((done.returncode, len(done.stderr.strip().splitlines())), (1, 1), done.stderr)
        self.assertIn(f"{system.FIREFOX_VERSION} or newer", done.stderr)
        self.assertFalse(os.path.exists(self.profile_folder))

    def test_a_browser_of_windows_that_answers_only_on_windows_is_found(self):
        tools = os.path.join(os.path.dirname(self.my), "tools")
        os.mkdir(tools)
        for name, body in (("curl.exe", 'echo "$@" > "$0.args"'), ("wslpath", 'echo "$2"')):
            with open(os.path.join(tools, name), "w", encoding="utf-8") as f:
                f.write("#!/" f"bin/sh\n{body}\n")
            os.chmod(os.path.join(tools, name), 0o755)
        program = self.program("exit 0")  # it listens on no port of this system
        os.rename(program, program + ".exe")
        self.set_values(program + ".exe", free_port())
        done = subprocess.run([self.SCRIPT], env={**os.environ, settings.VARIABLE: self.my,
                                                  "PATH": tools + os.pathsep + os.environ["PATH"]},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(os.path.exists(os.path.join(tools, "curl.exe.args")))  # the request program of Windows asked
        self.assertFalse(os.path.exists(program + ".exe.args"))  # the browser answers: no second one is started


class CommandTest(unittest.TestCase):
    def read(self):
        with open(os.path.join(ROOT, COMMAND), encoding="utf-8") as f:
            return f.read()

    def test_the_command_runs_only_commands_of_the_form_script_that_exist(self):
        used = set(re.findall(r"scripts/apply_form\.py ([\w-]+)", self.read()))
        self.assertEqual(used, {"answer", "remember", "by-hand", "page", "fields"})

    def test_the_word_test_with_no_form_browser_is_a_case_of_its_own_and_the_trial_of_setup_names_it(self):
        text = self.read()
        case = text.split("**With `test`, and no form browser.**")[1].split("\n\n")[0]
        for words in ("python3 scripts/apply_form.py by-hand", "No form is filled, and nothing is submitted or sent",
                      "Do not do step 9", "go to step 10"):
            self.assertIn(words, case)
        self.assertLess(text.index("## Step 7B"), text.index("**With `test`, and no form browser.**"))
        self.assertIn("With `test`: run `python3 scripts/apply_form.py fields`", text)  # no file of the system is read for the names
        self.assertNotIn("the names of the inputs in `scripts/test-form.html`", text)
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            trial = f.read().split("\n## /setup trial\n")[1].split("\n## /setup timer")[0]
        self.assertIn('the case "With `test`, and no form browser" of its step 7B', trial)

    def test_one_command_names_the_fields_of_the_test_form(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(apply_form.main(["fields"]), 0)
        self.assertEqual(out.getvalue().splitlines(), [
            "answers: " + " ".join(text_fields()),
            "files: cv cover_letter",
            "boxes, never ticked in a test: privacy_declaration"])

    def test_the_command_matches_a_field_by_the_question_of_the_answer_not_only_by_its_key(self):
        text = self.read()
        for words in ("run `python3 scripts/apply_form.py answer` to see them", "Match a field of the form by the question, not only by the name",
                      'An answer with the state "confirm" has no question: no form uses it',
                      'remember <name> "<answer>" "<the question of the field, in plain words>"',
                      "Save a yes or a no as a full sentence that holds the subject"):
            self.assertIn(words, text)

    def test_the_command_holds_no_fixed_answer(self):
        text = self.read()
        with open(os.path.join(PERSON, "profile.json"), encoding="utf-8") as f:
            profile = json.load(f)
        for value in (*profile["person"].values(), *profile["form_answers"].values()):
            if len(value) > 4:
                self.assertNotIn(value, text)

    def test_the_command_fills_the_form_of_the_employer_and_forms_by_hand_is_the_fallback(self):
        text = self.read()
        self.assertIn("**In each other case: the form of the employer.**", text)
        self.assertIn('"Forms by hand" is the fallback only', text)
        self.assertIn('It is "forms by hand" only in these cases', text)
        cases = text.split('It is "forms by hand" only in these cases')[1].split("Start the form browser")[0]
        self.assertNotIn("test", cases)  # a run with no word test is no case of forms by hand
        self.assertNotIn("It opens no page of an employer", text)
        self.assertIn("Never fill a form in another browser", text)

    def test_the_command_submits_itself_after_its_checks_and_the_user_can_switch_that_off(self):
        text = self.read()
        submit = text.split("## Step 8: Submit")[1].split("## Step 9")[0]
        for words in ("profile.apply.submit", "The pay floor, one more time", "the application was sent before",
                      "Each field that the page marks as required holds its answer",
                      "Then press the button that submits, one time", "Never press it a second time"):
            self.assertIn(words, submit)
        self.assertLess(submit.index("profile.apply.submit"), submit.index("Then press the button"))
        self.assertNotIn("yes, submit", text)  # no yes for each run
        self.assertNotIn("Never press a button that submits", text)
        after = text.split("## Step 9")[1]
        self.assertIn("scripts/tracker.py add", after)
        self.assertIn("move <number> applied", after)
        self.assertIn("label-job-emails", after)
        self.assertEqual(settings.FIELDS["profile.apply.submit"], ("switch", False))  # no value: the command submits

    def test_a_required_consent_box_is_ticked_and_each_other_declaration_waits_for_the_user(self):
        submit = self.read().split("## Step 8: Submit")[1].split("## Step 9")[0]
        self.assertIn("A required box of the data and privacy policy of the employer", submit)
        self.assertIn("tick it", submit)
        self.assertIn("profile.apply.consent", submit)
        self.assertIn("Each other required declaration", submit)
        self.assertIn("A box that the page does not mark as required", submit)

    def test_the_test_form_is_never_submitted(self):
        text = self.read()
        test = text.split("**With `test`: the local test form.**")[1].split("**In each other case")[0]
        self.assertIn("do not press the button that submits", test)
        self.assertIn("Do not tick the box of the declaration", test)
        self.assertIn("Go to step 10", test)  # not to the step that submits

    def test_the_command_reads_the_live_ad_and_the_page_of_the_employer_with_the_page_reader(self):
        text = self.read()
        self.assertEqual(set(re.findall(r"scripts/job_fetch\.py (\w+)", text)), {"status", "read"})
        self.assertIn("Read the live ad", text)
        self.assertIn("Open the address with no other tool", text)
        self.assertNotIn("ask the user for the text of the ad.\n\nWith a file", text)

    def test_the_documents_are_made_with_no_stop_and_with_the_two_named_skills(self):
        step = self.read().split("## Step 4: Make the documents")[1].split("## Step 5")[0]
        self.assertEqual(settings.FIELDS["profile.targets.senior_level"], ("count", False))
        for words in ("`positioning`", "profile.targets.senior_level", "the highest level of the list `profile.targets.levels`",
                      "`writing-process:cover-letter`", "`writing-process:workflow`", "`application-tailor`",
                      "Do not stop after the comparison of `application-tailor`"):
            self.assertIn(words, step)
        self.assertNotIn("also its stop after the comparison", step)
        with open(os.path.join(ROOT, ".claude", "skills", "application-tailor", "SKILL.md"), encoding="utf-8") as f:
            self.assertIn("One case has no stop: the application command", f.read())
        with open(os.path.join(ROOT, ".claude", "skills", "positioning", "SKILL.md"), encoding="utf-8") as f:
            self.assertIn("the application command (`.claude/commands/apply.md`) calls it for a senior role", f.read())

    def test_a_new_account_goes_through_the_login_helper_and_a_puzzle_stays_a_step_of_the_user(self):
        text = self.read()
        part = text.split("### Logins and new accounts")[1].split("## Step 7B")[0]
        for words in ("node scripts/fill_login.js --create", "profile.apply.accounts", "--yes <host>",
                      "**`captcha`**", "**`code`**", "The page of <host> shows a puzzle: solve it in the form browser"):
            self.assertIn(words, part)
        self.assertIn("**Solve no puzzle that tests for a person.**", text)
        for word in ("stealth", "proxy"):
            self.assertNotIn(word, text.lower())

    def test_an_email_application_goes_to_the_email_command(self):
        text = self.read()
        self.assertIn("## Step 7C: The email", text)
        self.assertIn(".claude/commands/apply-email.md", text)


if __name__ == "__main__":
    unittest.main()
