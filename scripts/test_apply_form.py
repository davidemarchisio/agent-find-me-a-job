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
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import apply_form  # noqa: E402
import settings  # noqa: E402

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
        self.assertEqual(json.loads(out), {name: {**profile["form_answers"], **profile["person"]}[name]
                                           for name in text_fields()})

    def test_an_unknown_answer_stops_the_form_and_prints_no_answer(self):
        code, out, err = self.run_main("answer", "name", "shift_work", "email")
        self.assertEqual((code, out), (apply_form.STOP, ""))
        self.assertIn("unknown answer: shift_work", err)
        self.assertIn("Stop the form", err)
        self.assertNotIn(self.profile()["person"]["email"], err)

    def test_a_removed_answer_of_the_test_form_stops_the_form(self):
        profile = self.profile()
        del profile["form_answers"]["notice_period"]
        with open(os.path.join(self.my, "profile.json"), "w", encoding="utf-8") as f:
            json.dump(profile, f)
        code, out, err = self.run_main("answer", *text_fields())
        self.assertEqual((code, out), (apply_form.STOP, ""))
        self.assertIn("unknown answer: notice_period", err)

    def test_a_sensitive_answer_is_never_known_before_the_user_gave_it(self):
        for key in apply_form.SENSITIVE:
            with self.subTest(key=key):
                code, out, err = self.run_main("answer", key)
                self.assertEqual((code, out), (apply_form.STOP, ""))
                self.assertIn("remember this", err)

    def test_remember_saves_an_answer_and_then_the_form_goes_on(self):
        self.assertEqual(self.run_main("remember", "shift_work", "ja")[0], 0)
        self.assertEqual(self.profile()["form_answers"]["shift_work"], "ja")
        code, out, _ = self.run_main("answer", "shift_work")
        self.assertEqual((code, json.loads(out)), (0, {"shift_work": "ja"}))

    def test_remember_does_not_change_a_contact_value(self):
        self.assertEqual(self.run_main("remember", "email", "other@other.example")[0], 2)
        with open(os.path.join(PERSON, "profile.json"), encoding="utf-8") as f:
            self.assertEqual(self.profile(), json.load(f))

    def test_remember_saves_no_password_no_code_and_no_key(self):
        before = self.profile()
        for key in ("password", "portal_password", "token", "api_key", "login_code", "pin", "key"):
            with self.subTest(key=key):
                code, _, err = self.run_main("remember", key, "x")
                self.assertEqual(code, 2)
                self.assertIn("never saved", err)
        self.assertEqual(self.profile(), before)
        self.assertEqual(self.run_main("remember", "shipping_experience", "ja")[0], 0)

    def test_a_name_that_is_no_key_and_a_wrong_command_are_refused(self):
        for args in (["answer"], ["answer", "Name"], ["answer", "a.b"], ["answer", "../x"], ["remember", "a"],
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
        code, out, _ = self.run_main("by-hand", FOLDER, *text_fields())
        target = os.path.join(self.my, "applications", FOLDER, apply_form.ANSWER_FILE)
        self.assertEqual((code, out.strip()), (0, target))
        with open(target, encoding="utf-8") as f:
            text = f.read()
        profile = self.profile()
        for value in (*profile["person"].values(), *profile["form_answers"].values(), "cv.pdf", "cover-letter.pdf"):
            self.assertIn(value, text)
        self.assertNotIn("No answer is saved", text)
        with open(os.path.join(PERSON, "applications", FOLDER, apply_form.ANSWER_FILE), encoding="utf-8") as f:
            self.assertEqual(text, f.read())

    def test_the_answer_file_names_each_field_with_no_saved_answer(self):
        _, out, _ = self.run_main("by-hand", FOLDER, "name", "shift_work", "gender")
        with open(out.strip(), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("- shift_work\n", text)
        self.assertIn("- gender (sensitive)\n", text)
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

    def run_script(self):
        return subprocess.run([self.SCRIPT], env={**os.environ, settings.VARIABLE: self.my},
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

    def test_with_no_values_in_the_computer_file_the_script_names_the_command_that_writes_them(self):
        os.remove(os.path.join(self.my, "computer.json"))
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn("python3 scripts/system.py save", done.stderr)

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
        self.assertEqual(used, {"answer", "remember", "by-hand", "page"})

    def test_the_command_names_no_tool_that_submits_and_no_fixed_answer(self):
        text = self.read()
        with open(os.path.join(PERSON, "profile.json"), encoding="utf-8") as f:
            profile = json.load(f)
        for value in (*profile["person"].values(), *profile["form_answers"].values()):
            if len(value) > 4:
                self.assertNotIn(value, text)
        self.assertIn("Never press a button that submits", text)
        self.assertIn("Never tick a box of a declaration", text)


if __name__ == "__main__":
    unittest.main()
