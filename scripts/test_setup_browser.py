#!/usr/bin/env python3
"""Tests of the job browser part of the accounts step (scripts/setup_browser.py).

No test starts a browser and no test reads the real computer. A small server of this computer
answers as the port of a form browser does: its version, the list of its tabs, the close of a tab.
Each test works in an empty personal folder. The places of the browsers come from the tables of
the system module, so this file names no browser and no path.
Run: python3 scripts/test_setup_browser.py
"""
import contextlib
import http.server
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_browser  # noqa: E402
import setup_state  # noqa: E402
import system  # noqa: E402

NATIVE = [os.path.join(os.sep + "bin", name) for name in system.COMMANDS[:2]]
WINDOWS = os.path.join(os.sep + "drive", system.WINDOWS_FOLDERS[0], *system.WINDOWS[0].split("/"))
DEVICE = "test-device"  # a value that this test plants
FIRST, FORM, SECOND, THIRD, FOURTH = 20000, 20100, 20200, 20300, 20500  # numbers that this test plants


class Tabs(http.server.BaseHTTPRequestHandler):
    """The port of a form browser: its three pages version, list and close."""

    def do_GET(self):  # noqa: N802 - the name is the interface
        tabs, page = self.server.tabs, self.path.split("/")[2:]  # the path: json, the page, and the ID of a tab
        if page[0] == "close":
            tabs[:] = [tab for tab in tabs if tab["id"] != page[1]]
            body = b"Target is closing"
        else:
            body = json.dumps(tabs if page[0] == "list" else {"Browser": "test"}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self):  # noqa: N802 - a new tab: the address comes after the question mark
        self.server.opened = getattr(self.server, "opened", 0) + 1
        self.server.tabs.append({"id": f"new{self.server.opened}", "url": self.path.split("?", 1)[1]})
        body = json.dumps(self.server.tabs[-1]).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Case(unittest.TestCase):
    def setUp(self):
        self.my = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.my)
        old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if old is None
                        else os.environ.__setitem__(settings.VARIABLE, old))

    def found(self, program=NATIVE[0], port=FORM):
        folder = os.path.join(self.my, "browser-profiles")
        return {"system": "linux", "program": program, "profiles": folder, "first": FIRST, "form_program": program,
                "form_profile": os.path.join(folder, system.FORM_PROFILE), "form_port": port}

    def browser(self, tabs=()):
        """A started server that answers as a form browser. Its port is saved as the port of the form browser."""
        server = http.server.ThreadingHTTPServer((setup_browser.HOST, 0), Tabs)
        server.tabs = list(tabs)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join()))
        settings.set(setup_browser.PORT, str(server.server_address[1]))
        return server

    def command(self, *args):
        """The exit code of one command. Its printed text is in self.out."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = setup_browser.main(list(args))
        self.out = out.getvalue()
        return code

    def saved(self, key):
        return setup_browser.value(key)


class DefaultsTest(Case):
    def test_the_four_defaults_need_no_answer_and_no_file(self):
        self.assertEqual(self.command("defaults"), 0)
        lines = self.out.splitlines()
        self.assertEqual(len(lines), 4)
        for word in ("CSV", "you sign in yourself", "sent with your mail connection. With no mail connection I prepare each email",
                     "the scheduled tracker update is not a part of setup yet. /setup timer turns it on"):
            self.assertIn(word, self.out)
        with unittest.mock.patch.object(setup_state, "tested", lambda part: "2030-01-01"):  # after its one run on a real mailbox
            self.assertIn("this step offers the scheduled tracker update", setup_browser.defaults()[3])
        self.assertEqual(os.listdir(self.my), [])  # a default is not written

    def test_a_changed_value_is_shown_as_it_is(self):
        settings.set("profile.email.send", "off")
        self.assertIn("the emails: prepared and not sent", "\n".join(setup_browser.defaults()))
        settings.set("profile.email.send", "on")
        self.assertIn("sent with your mail connection", "\n".join(setup_browser.defaults()))

    def test_the_login_helper_is_named_only_when_the_manager_and_the_vault_are_saved(self):
        keys = ("computer.tools.password_manager", "computer.tools.password_vault")
        for first, other in (keys, keys[::-1]):
            with self.subTest(first=first):
                settings.set(first, "a-value")
                settings.clear(other)
                line = setup_browser.defaults()[1]
                self.assertIn("you sign in yourself", line)
                self.assertIn(f"the login helper is off: {other} is not set", line)
                self.assertNotIn("types the login", line)
        settings.set(keys[0], "a-value")
        self.assertEqual(setup_browser.defaults()[1], "the portals: the login helper types the login")


class LookTest(Case):
    def look(self, found, **parts):
        return setup_browser.look(find=lambda: found, **parts)

    def test_the_first_browser_its_profile_and_a_port_are_saved_and_shown(self):
        lines = self.look(self.found(), ask=lambda port, page: None, port_is_free=lambda port: True)
        self.assertEqual(self.saved(setup_browser.PROGRAM), NATIVE[0])
        self.assertEqual(self.saved(setup_browser.PORT), FORM)
        self.assertTrue(self.saved(setup_browser.PROFILE).endswith(system.FORM_PROFILE))
        self.assertIn(NATIVE[0], lines[0])
        self.assertIn(str(FORM), lines[1])
        self.assertIn("not started", lines[-1])

    def test_a_saved_value_stays(self):
        self.look(self.found(), ask=lambda port, page: None, port_is_free=lambda port: True)
        self.look(self.found(program=NATIVE[1], port=SECOND), ask=lambda port, page: None, port_is_free=lambda port: True)
        self.assertEqual(self.saved(setup_browser.PROGRAM), NATIVE[0])
        self.assertEqual(self.saved(setup_browser.PORT), FORM)

    def test_a_saved_port_that_another_program_uses_is_replaced(self):
        with socket.socket() as other:  # a program that is not a browser listens on the saved port
            other.bind((setup_browser.HOST, 0))
            other.listen()
            taken = other.getsockname()[1]
            self.look(self.found(port=taken), ask=lambda port, page: None, port_is_free=lambda port: True)
            asked = []
            lines = self.look(self.found(program=WINDOWS, port=SECOND), ask=lambda port, page: None,
                              form_port=lambda program, first: asked.append((program, first)) or THIRD)
        self.assertEqual(self.saved(setup_browser.PORT), THIRD)
        self.assertEqual(asked, [(NATIVE[0], FIRST)])  # the new port is one for the saved browser
        self.assertIn("a new one is saved", lines[-1])

    def test_another_program_that_answers_on_the_port_is_not_a_browser(self):
        for answer in ("<html>a page</html>", ["a list"], None):
            self.assertFalse(setup_browser.answers(FORM, ask=lambda port, page: answer))
        self.assertTrue(setup_browser.answers(FORM, ask=lambda port, page: {"Browser": "test"}))

    def test_firefox_answers_with_its_own_words_and_each_other_program_on_the_port_is_not_firefox(self):
        firefox = os.path.join(os.sep + "bin", system.FIREFOX_COMMANDS[0])
        settings.set(setup_browser.PROGRAM, firefox)
        asked = []

        class Port(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 - the name is the interface
                asked.append((self.path, self.headers.get("Upgrade")))
                self.send_response(self.server.code)
                self.end_headers()
                self.wfile.write(self.server.body)

            def log_message(self, *args):
                pass
        server = http.server.ThreadingHTTPServer((setup_browser.HOST, 0), Port)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join()))
        for code, body, good in ((400, system.FIREFOX_SIGN.encode() + b": undefined", True), (404, b"not found", False),
                                 (200, b'{"Browser": "another one"}', False), (200, b"", False)):
            server.code, server.body = code, body
            self.assertEqual(setup_browser.answers(server.server_address[1]), good, body)
        self.assertEqual(set(asked), {("/" + system.FIREFOX_PAGE, None)})  # no upgrade: the one control session stays free
        settings.set(setup_browser.PROGRAM, NATIVE[0])
        server.code, server.body = 400, system.FIREFOX_SIGN.encode()
        self.assertFalse(setup_browser.answers(server.server_address[1]))  # and it is not the answer of another browser

    def test_a_firefox_of_windows_that_only_windows_reaches_is_found(self):
        settings.set(setup_browser.PROGRAM, os.path.join(os.sep, "place", system.FIREFOX_WINDOWS))
        asked = []

        def windows(address):
            asked.append(address)
            return system.FIREFOX_SIGN + ": undefined"
        self.assertTrue(setup_browser.answers(1, lambda port, page: setup_browser.ask(port, page, windows)))
        self.assertEqual(asked, [f"http://{setup_browser.HOST}:1/{system.FIREFOX_PAGE}"])

    def test_a_page_of_this_computer_is_asked_through_no_proxy(self):
        server = self.browser()
        for name in ("http_proxy", "HTTP_PROXY"):
            old = os.environ.get(name)
            os.environ[name] = f"http://{setup_browser.HOST}:9"  # a proxy that does not answer
            self.addCleanup(lambda name=name, old=old: os.environ.pop(name) if old is None
                            else os.environ.__setitem__(name, old))
        self.assertTrue(setup_browser.answers(server.server_address[1]))

    def test_a_browser_of_windows_is_asked_on_windows_when_this_system_gets_no_answer(self):
        with socket.socket() as probe:
            probe.bind((setup_browser.HOST, 0))
            closed = probe.getsockname()[1]
        asked = []

        def windows_ask(address):
            asked.append(address)
            return json.dumps({"Browser": "test"})
        settings.set(setup_browser.PROGRAM, NATIVE[0])
        self.assertIsNone(setup_browser.ask(closed, "version", windows_ask=windows_ask))
        self.assertEqual(asked, [])  # a browser of this system is not asked on Windows
        settings.set(setup_browser.PROGRAM, WINDOWS)
        self.assertEqual(setup_browser.ask(closed, "version", windows_ask=windows_ask), {"Browser": "test"})
        self.assertEqual(len(asked), 1)
        self.assertIsNone(setup_browser.ask(closed, "version", windows_ask=lambda address: None))

    def test_a_form_browser_that_answers_keeps_its_port(self):
        server = self.browser()
        lines = self.look(self.found(port=THIRD))
        self.assertEqual(self.saved(setup_browser.PORT), server.server_address[1])
        self.assertIn("answers", lines[-1])

    def test_a_port_of_windows_is_not_tested_from_here(self):
        lines = self.look(self.found(program=WINDOWS), ask=lambda port, page: None, port_is_free=lambda port: False)
        self.assertEqual(self.saved(setup_browser.PORT), FORM)
        self.assertNotIn("new one", lines[-1])

    def test_no_browser_gives_exit_1_and_names_the_supported_ones(self):
        nothing = dict.fromkeys(self.found(), None) | {"system": "linux"}
        with self.assertRaisesRegex(setup_browser.BrowserError, system.APPS[0]):
            self.look(nothing)


    def test_the_list_with_no_browser_gives_exit_1_and_the_same_message_with_the_command_that_goes_on(self):
        with unittest.mock.patch.object(setup_browser, "installed", lambda: []):
            self.assertEqual(self.command("list"), 1)
        for words in ("no supported browser is found. Install one of: " + ", ".join(system.APPS), "then type /setup browser"):
            self.assertIn(words, self.out)
        self.assertEqual(os.listdir(self.my), [])  # nothing is saved, so the step stays open
        nothing = dict.fromkeys(self.found(), None) | {"system": "linux"}
        with self.assertRaises(setup_browser.BrowserError) as error:
            self.look(nothing)
        self.assertIn(str(error.exception), self.out)
        with unittest.mock.patch.object(setup_browser, "installed", lambda: NATIVE):
            self.assertEqual(self.command("list"), 0)
        self.assertIn(f"1. {NATIVE[0]}", self.out)

    def test_an_installed_browser_that_cannot_do_the_work_is_one_clear_line(self):
        with unittest.mock.patch.object(setup_browser, "refused", lambda: ["X has version 140"]):
            for programs, code, words in ((NATIVE, 0, f"2. {NATIVE[1]}\nnot in the list: X has version 140\n"),
                                          ([], 1, "Install one of")):
                with unittest.mock.patch.object(setup_browser, "installed", lambda: programs):
                    self.assertEqual(self.command("list"), code)
                self.assertIn(words, self.out)
                self.assertIn("X has version 140", self.out)
            nothing = dict.fromkeys(self.found(), None) | {"system": "linux"}
            with self.assertRaisesRegex(setup_browser.BrowserError, "X has version 140"):
                self.look(nothing)


class UseTest(Case):
    def setUp(self):
        super().setUp()
        setup_browser.look(find=self.found, ask=lambda port, page: None, port_is_free=lambda port: True)
        settings.set(setup_browser.DEVICE, DEVICE)
        settings.set(setup_browser.FORMS, setup_browser.BROWSER)
        self.parts = {"profiles": lambda program: os.path.join(self.my, "browser-profiles"),
                      "form_port": lambda program, first: FOURTH}

    def test_another_browser_gets_its_own_profile_and_port_and_the_device_id_goes(self):
        before = self.saved(setup_browser.PROFILE)
        lines = setup_browser.use(2, NATIVE, **self.parts)
        self.assertEqual(self.saved(setup_browser.PROGRAM), NATIVE[1])
        self.assertEqual(self.saved(setup_browser.PORT), FOURTH)
        self.assertNotEqual(self.saved(setup_browser.PROFILE), before)
        self.assertIsNone(self.saved(setup_browser.DEVICE))
        self.assertIsNone(self.saved(setup_browser.FORMS))
        self.assertIn("sign in there again", lines[-1])

    def test_the_same_browser_changes_nothing(self):
        setup_browser.use(1, NATIVE, **self.parts)
        self.assertEqual(self.saved(setup_browser.DEVICE), DEVICE)
        self.assertEqual(self.saved(setup_browser.PORT), FORM)

    def test_a_number_outside_the_list_is_refused(self):
        for number in (0, 3):
            with self.assertRaises(setup_browser.BrowserError):
                setup_browser.use(number, NATIVE, **self.parts)
        self.assertEqual(self.command("use", "first"), 2)


class NoExtensionTest(Case):
    """An agent program with no browser extension: no line of the screen names one."""

    def test_the_lines_of_look_use_and_by_hand_name_no_extension(self):
        parts = {"ask": lambda port, page: None, "port_is_free": lambda port: True}
        lines = setup_browser.look(find=self.found, **parts)
        lines += setup_browser.use(2, NATIVE, profiles=lambda program: self.my, form_port=lambda program, first: FOURTH)
        self.assertEqual(self.command("by-hand"), 0)
        self.assertIn("/setup browser tries again", self.out)
        self.assertNotIn("extension", "\n".join([*lines, self.out]).lower())

    def test_a_new_job_browser_takes_the_place_of_the_own_browser_of_the_user(self):
        # The user had an agent program with an extension before: with "own browser" the start script starts nothing.
        settings.set(setup_browser.FORMS, setup_browser.OWN)
        settings.set(setup_browser.DEVICE, DEVICE)
        nothing = dict.fromkeys(self.found(), None) | {"system": "linux"}
        with self.assertRaises(setup_browser.BrowserError):
            setup_browser.look(find=lambda: nothing)
        self.assertEqual(self.saved(setup_browser.FORMS), setup_browser.OWN)  # with no new browser, the old way stays
        setup_browser.look(find=self.found, ask=lambda port, page: None, port_is_free=lambda port: True)
        self.assertIsNone(self.saved(setup_browser.FORMS))
        self.assertIsNone(self.saved(setup_browser.DEVICE))


class DeviceTest(Case):
    def test_with_the_extension_the_device_id_and_the_port_are_in_the_computer_file(self):
        server = self.browser([{"id": "A", "url": "https://employer.example/form"}])
        self.assertEqual(self.command("marker"), 0)
        address = self.out.strip()
        self.assertTrue(address.startswith(f"http://{setup_browser.HOST}:{server.server_address[1]}/"))
        server.tabs.append({"id": "B", "url": address})  # the extension opened the marker tab in this browser
        self.assertEqual(self.command("device", DEVICE, address), 0)
        with open(os.path.join(self.my, "computer.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["device_id"], DEVICE)
        self.assertEqual(data["ports"]["form_browser"], server.server_address[1])
        self.assertEqual(data["forms"], setup_browser.BROWSER)
        self.assertEqual([tab["id"] for tab in server.tabs], ["A"])  # the marker tab is closed, the other stays

    def test_two_marker_addresses_are_not_the_same(self):
        self.browser()
        self.assertNotEqual(setup_browser.marker(), setup_browser.marker())

    def test_a_marker_tab_in_another_browser_saves_nothing(self):
        self.browser([{"id": "A", "url": "https://employer.example/form"}])
        address = setup_browser.marker()
        self.assertEqual(self.command("device", DEVICE, address), 1)
        self.assertIn("another browser", self.out)
        self.assertIsNone(self.saved(setup_browser.DEVICE))
        self.assertIsNone(self.saved(setup_browser.FORMS))

    def test_an_old_marker_tab_is_not_the_new_one(self):
        server = self.browser()
        server.tabs.append({"id": "B", "url": setup_browser.marker()})
        self.assertEqual(self.command("device", DEVICE, setup_browser.marker()), 1)

    def test_a_browser_that_does_not_answer_gives_exit_1(self):
        with socket.socket() as probe:
            probe.bind((setup_browser.HOST, 0))
            closed = probe.getsockname()[1]
        settings.set(setup_browser.PORT, str(closed))
        self.assertEqual(self.command("marker"), 1)
        self.assertIn("form_browser.sh", self.out)
        self.assertEqual(self.command("device", DEVICE, f"x?{setup_browser.MARKER}abc"), 1)

    def test_a_device_id_with_a_space_and_an_address_with_no_marker_are_refused(self):
        self.browser()
        self.assertEqual(self.command("device", "two words", setup_browser.marker()), 1)
        self.assertEqual(self.command("device", DEVICE, "http://page.example/"), 1)
        self.assertIsNone(self.saved(setup_browser.DEVICE))


class ByHandTest(Case):
    def test_with_no_answer_forms_by_hand_is_recorded_and_the_next_step_starts(self):
        settings.set("profile.alerts.reader", "off")  # part 2 of the step: the answer to the question for the job mail
        steps = dict((step, state) for step, state, _, _ in setup_state.steps())
        self.assertNotEqual(steps["accounts"], "done")
        self.assertEqual(self.command("by-hand"), 0)
        self.assertIn("forms by hand", self.out)
        self.assertEqual(settings.get(setup_browser.FORMS), setup_browser.BY_HAND)
        steps = dict((step, state) for step, state, _, _ in setup_state.steps())
        self.assertEqual(steps["accounts"], "done")

    def test_a_found_device_id_ends_the_step_too(self):
        server = self.browser()
        address = setup_browser.marker()
        server.tabs.append({"id": "B", "url": address})
        self.assertEqual(self.command("device", DEVICE, address), 0)
        self.assertEqual(dict((step, state) for step, state, _, _ in setup_state.steps())["accounts"], "started")  # no mail answer yet
        settings.set("profile.alerts.reader", "on")
        self.assertEqual(dict((step, state) for step, state, _, _ in setup_state.steps())["accounts"], "done")

    def test_a_wrong_command_prints_the_usage(self):
        for args in ([], ["look", "more"], ["device", DEVICE], ["by-hand", "now"]):
            self.assertEqual(self.command(*args), 2)


class OwnTest(Case):
    """The browser that the user already uses, with the extension: no new profile and no install."""

    def own(self, device=DEVICE, visit=True, wait=5):
        """Run the command as a session does: it prints the address, and the extension opens it in the browser."""
        said = []

        def say(address):
            said.append(address)
            if visit:
                threading.Thread(target=lambda: setup_browser.LOCAL.open(
                    address.replace("localhost", setup_browser.HOST), timeout=5).read(), daemon=True).start()
        return setup_browser.own(device, wait=wait, say=say), said

    def test_the_browser_that_asks_for_the_page_of_this_computer_is_saved_as_the_form_browser(self):
        lines, said = self.own()
        self.assertRegex(said[0], r"^http://localhost:\d+/\?marker=\w+$")
        self.assertEqual(lines[1], "The extension answers in your own browser: the agent fills the forms there. Nothing was installed.")
        self.assertEqual((self.saved(setup_browser.DEVICE), self.saved(setup_browser.FORMS)), (DEVICE, setup_browser.OWN))
        # No profile is made and none is saved: the profile stays the profile of the user, and no script reads it.
        self.assertIsNone(self.saved(setup_browser.PROFILE))
        self.assertEqual(os.listdir(self.my), ["computer.json"])
        self.assertIn("No script reads a cookie or a password", "\n".join(lines))

    def test_the_accounts_step_is_done_with_the_own_browser(self):
        settings.set("profile.alerts.reader", "off")
        self.own()
        self.assertEqual(dict((step, state) for step, state, _, _ in setup_state.steps())["accounts"], "done")

    def test_a_page_that_no_browser_asks_for_saves_nothing(self):
        with self.assertRaises(setup_browser.BrowserError) as error:
            self.own(visit=False, wait=1)
        self.assertIn("Nothing is saved", str(error.exception))
        self.assertIsNone(self.saved(setup_browser.DEVICE))
        self.assertEqual(self.command("own", "an id", "5"), 1)  # a device ID holds no space
        self.assertEqual(self.command("own"), 2)

    def test_the_start_script_of_the_form_browser_starts_nothing_for_the_own_browser(self):
        settings.set(setup_browser.FORMS, setup_browser.OWN)  # no program, no port and no profile are saved
        done = subprocess.run([os.path.join(ROOT, "scripts", "form_browser.sh")], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, env={**os.environ, settings.VARIABLE: self.my})
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_no_reader_of_a_job_source_knows_the_form_browser_or_its_profile(self):
        # The profile of the user is for the forms only: a reader uses no login and no cookie.
        folder = os.path.join(ROOT, "optional", "restricted-sources")
        readers = [os.path.join(ROOT, "scripts", name) for name in os.listdir(os.path.join(ROOT, "scripts"))
                   if name.startswith(("job_", "fetch_", "robots", "sources", "source_works", "browser.sh", "page_decode"))
                   and not name.startswith("test_")]
        readers += [os.path.join(folder, name) for name in (os.listdir(folder) if os.path.isdir(folder) else ())
                    if name.endswith(".py") and not name.startswith("test_")]
        self.assertGreater(len(readers), 20)
        for place in readers:
            with open(place, encoding="utf-8") as f:
                text = f.read()
            for word in ("form_browser", "device_id", "computer.forms"):
                self.assertNotIn(word, text, os.path.basename(place))


class HelperTest(Case):
    """The question for the password manager: the two values, "none", and one test on a page of this computer."""

    def program(self):
        place = os.path.join(self.my, "manager")
        with open(place, "w", encoding="utf-8") as f:
            f.write("")
        return place

    def test_with_no_answer_the_helper_is_not_asked_and_none_turns_it_off(self):
        self.assertEqual(self.command("helper"), 0)
        self.assertEqual(self.out, "the login helper: not asked\n")
        self.assertEqual(self.command("helper", "none"), 0)
        # The plain words of what follows: the user signs in, and a new account is a step of the user.
        for words in ("the login helper: off", "You sign in to each portal yourself", "a new account on a portal is a step of yours",
                      "type /setup helper"):
            self.assertIn(words, self.out)
        self.assertEqual(self.command("helper"), 0)
        self.assertEqual(self.out, "the login helper: off\n")
        self.assertIn("you sign in yourself", setup_browser.defaults()[1])
        self.assertNotIn("is not set", setup_browser.defaults()[1])

    def test_an_answer_saves_both_values_and_the_state_shows_the_helper_as_on(self):
        self.assertEqual(self.command("helper", self.program(), "Portals"), 0)
        self.assertEqual((self.saved(setup_browser.MANAGER), self.saved(setup_browser.VAULT)), (self.program(), "Portals"))
        # The token is a file of the user: the output names its place, and no command takes a token or a password.
        for words in ("the login helper: on", "pass-token", "never into the chat", "helper-test"):
            self.assertIn(words, self.out)
        self.assertEqual(self.command("helper"), 0)
        self.assertEqual(self.out, "the login helper: on\n")
        self.assertEqual(setup_browser.defaults()[1], "the portals: the login helper types the login")
        self.assertEqual(self.command("helper", "none"), 0)  # the same command turns it off after setup
        self.assertIsNone(self.saved(setup_browser.VAULT))

    def test_a_program_that_is_not_on_this_computer_saves_nothing(self):
        self.assertEqual(self.command("helper", "no-such-program-of-the-test", "Portals"), 1)
        self.assertIn("is not found on this computer", self.out)
        self.assertIsNone(self.saved(setup_browser.MANAGER))

    def typed(self, answer):
        """A stand-in for the helper: it sends the form of the test page as a browser does, then prints the answer."""
        def run(command, **more):
            self.calls.append(command)
            address = command[command.index("--url") + 1]
            if answer == "ok":
                with setup_browser.LOCAL.open(address.replace("localhost", setup_browser.HOST),
                                              data=b"email=a&p1=typed&p2=typed", timeout=5):
                    pass
            return unittest.mock.Mock(stdout="ok\n" if answer == "ok" else f"failed: {answer}\n")
        self.calls = []
        return run

    def test_the_test_types_a_login_into_a_page_of_this_computer_and_says_one_line(self):
        server = self.browser()
        self.command("helper", self.program(), "Portals")
        lines = setup_browser.helper_test(run=self.typed("ok"), which=lambda name: name)
        self.assertEqual(lines, ["the login helper: tested. It typed a login of the password manager into a page of this computer."])
        command = self.calls[0]
        self.assertEqual(command[2:4], ["--create", setup_browser.TEST_ITEM])
        self.assertRegex(command[command.index("--url") + 1], r"^http://localhost:\d+/$")
        self.assertNotIn("--yes", command)
        self.assertEqual(server.tabs, [])  # the tab of the test page was opened and is closed again
        self.assertEqual(server.opened, 1)
        settings.set("profile.apply.accounts", "off")  # the test page is a page of this computer: the answer is the yes
        setup_browser.helper_test(run=self.typed("ok"), which=lambda name: name)
        self.assertEqual(self.calls[0][-2:], ["--yes", "localhost"])

    def test_the_test_of_the_helper_in_firefox_opens_and_closes_its_own_tab_through_the_form_tool(self):
        import form_port
        self.command("helper", self.program(), "Portals")
        settings.set(setup_browser.PROGRAM, os.path.join(os.sep + "bin", system.FIREFOX_COMMANDS[0]))
        settings.set(setup_browser.PORT, "9333")
        for same in (True, False):  # another page in front is a page of the user: it stays open
            words = []

            def command(name, args, words=words, same=same):
                words.append([*name, *args])
                page = next(call[1] for call in words if call[0] == "open") if name == ("get", "url") else ""
                return page if same else "https://portal.example/"
            with unittest.mock.patch.object(form_port, "command", command), \
                 unittest.mock.patch.object(setup_browser, "answers", lambda port: True), \
                 unittest.mock.patch.object(setup_browser, "ask", side_effect=AssertionError("no list of tabs")):
                self.assertIn("tested", setup_browser.helper_test(run=self.typed("ok"), which=lambda name: name)[0])
            self.assertEqual([call[:2] if call[0] != "open" else call[:1] for call in words],
                             [["tab", "new"], ["open"], ["get", "url"], *([["tab", "close"]] if same else [])])

    def test_a_failed_test_names_the_one_step_that_repairs_it(self):
        self.browser()
        self.command("helper", self.program(), "Portals")
        for code, step in (("pass-login", "pass-token"), ("no-playwright", "npm install --no-save playwright"),
                           ("pass-create (item created)", "the name of the vault"), ("captcha", "The head of scripts/fill_login.js")):
            with self.assertRaises(setup_browser.BrowserError) as error:
                setup_browser.helper_test(run=self.typed(code), which=lambda name: name)
            self.assertIn(step, str(error.exception))
            self.assertEqual(str(error.exception).count("\n"), 0)
        with self.assertRaises(setup_browser.BrowserError) as error:
            setup_browser.helper_test(run=self.typed("ok"), which=lambda name: None)
        self.assertIn("Node.js", str(error.exception))

    def test_the_test_needs_the_answer_and_the_job_browser(self):
        self.assertEqual(self.command("helper-test"), 1)
        self.assertIn("the login helper is not on", self.out)
        self.command("helper", self.program(), "Portals")
        settings.set(setup_browser.PORT, str(FOURTH))
        self.assertEqual(self.command("helper-test"), 1)
        self.assertIn("scripts/form_browser.sh", self.out)


class SwitchesTest(Case):
    def shown(self, *args):
        """The switches of the screen, by their first word."""
        self.assertEqual(self.command("switches", *args), 0, self.out)
        return [line.split(". ", 1)[1].split(":")[0] for line in self.out.splitlines() if line[:1].isdigit()]

    def test_the_screen_shows_only_the_switches_that_do_something_now(self):
        self.assertEqual(self.shown(), [])  # no form browser yet
        self.assertIn("no switch does something now", self.out)
        settings.set(setup_browser.FORMS, setup_browser.BY_HAND)
        self.assertEqual(self.shown(), [])
        self.assertEqual(self.shown("mail"), ["Email"])
        self.assertIn("Keep this on? (ok / change / later)", self.out)
        self.assertNotIn("the form of the employer", self.out)
        for way in (setup_browser.BROWSER, setup_browser.OWN, setup_browser.PORT_WAY):
            settings.set(setup_browser.FORMS, way)
            self.assertEqual(self.shown(), ["Submit", "Consent"])
        settings.set(setup_browser.MANAGER, "pass-cli")
        settings.set(setup_browser.VAULT, "a vault")
        self.assertEqual(self.shown("mail"), ["Submit", "Consent", "New accounts", "Email"])
        for words in ("I solve no captcha", "Keep all of them on? (ok / change / later)", "1 = profile.apply.submit, 2 = profile.apply.consent, "
                      "3 = profile.apply.accounts, 4 = profile.email.send"):
            self.assertIn(words, self.out)

    def test_a_switch_that_the_user_answered_is_not_asked_again(self):
        settings.set(setup_browser.FORMS, setup_browser.BROWSER)
        settings.set("profile.apply.submit", "off")
        self.assertEqual(self.shown("mail"), ["Consent", "Email"])
        settings.set("profile.apply.consent", "on")
        self.assertEqual(self.shown(), [])
        self.assertEqual(self.command("switches", "other"), 2)


class FirefoxWayTest(Case):
    """With Firefox there is no question about an extension: the port way at once."""

    def test_the_list_and_the_choice_tell_the_agent_to_go_the_port_way(self):
        firefox, other = os.path.join(os.sep + "bin", system.FIREFOX_COMMANDS[0]), os.path.join(os.sep + "bin", "other")
        for programs, saved, said in (([firefox], None, True), ([other, firefox], None, False), ([other, firefox], firefox, True), ([other], firefox, False)):
            settings.clear(setup_browser.PROGRAM)
            if saved:
                settings.set(setup_browser.PROGRAM, saved)
            with unittest.mock.patch.object(setup_browser, "installed", lambda: programs), \
                 unittest.mock.patch.object(setup_browser, "refused", lambda: []):
                self.assertEqual(self.command("list"), 0)
            self.assertEqual(setup_browser.NO_EXTENSION in self.out, said, (programs, saved))
        settings.clear(setup_browser.PROGRAM)
        ways = {"profiles": lambda program: self.my, "form_port": lambda program, first: 9400}
        self.assertIn(setup_browser.NO_EXTENSION, setup_browser.use(2, [other, firefox], **ways))
        self.assertNotIn(setup_browser.NO_EXTENSION, setup_browser.use(1, [other, firefox], **ways))

    def test_the_marker_and_the_device_id_are_not_for_firefox(self):
        settings.set(setup_browser.PROGRAM, os.path.join(os.sep + "bin", system.FIREFOX_COMMANDS[0]))
        for call in (("marker",), ("device", "id-1", "http://127.0.0.1:1/?marker=ab")):
            self.assertEqual(self.command(*call), 1)
            self.assertIn("python3 scripts/form_port.py test", self.out)

    def test_the_accounts_step_follows_that_line_before_it_asks_for_an_extension(self):
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            step = f.read().split("## /setup accounts")[1].split("\n## /setup forms")[0]
        self.assertLess(step.index("this browser works through its port only"), step.index("Yes, or you are Claude Code"))


class CommandFileTest(unittest.TestCase):
    def test_the_accounts_step_offers_the_browser_of_the_user_first_and_that_way_needs_no_install(self):
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            step = f.read().split("## /setup accounts")[1].split("\n## /setup forms")[0]
        part = step.split("3. **The job browser: one question.**")[1].split("\n4. **")[0]
        self.assertEqual(part.count("?"), 1)
        for words in ("(your browser:", "there is nothing to install / new:", "offer it first",
                      "python3 scripts/setup_browser.py own ID", "no script reads a cookie",
                      "python3 scripts/setup_browser.py look"):
            self.assertIn(words, part)
        self.assertLess(part.index("your browser"), part.index("setup_browser.py look"))

    def test_the_install_text_names_the_browser_of_the_forms_and_the_way_to_change_it(self):
        with open(os.path.join(ROOT, "docs/install.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("python3 scripts/settings.py get computer.forms", text)
        self.assertIn("computer.profiles.form_browser", text)
        self.assertIn("type `/setup browser`: it asks the question again", text)

    def test_the_accounts_step_asks_yes_or_no_for_the_login_helper_before_the_vault_and_takes_no_secret(self):
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            step = f.read().split("## /setup accounts")[1].split("\n## /setup forms")[0]
        part = step.split("**The login helper.**")[1].split("\nThe step is done")[0]
        self.assertEqual(part.count("?"), 2)  # yes or no first, and the name of the vault only after a yes
        for words in ("(yes / no: I sign in myself)", "python3 scripts/setup_browser.py helper none", "python3 scripts/setup_browser.py helper pass-cli VAULT",
                      "python3 scripts/setup_browser.py helper-test", "never ask for a password, a key or a token in the chat"):
            self.assertIn(words, part)
        # The docs name the one command that turns the helper on or off after setup.
        with open(os.path.join(ROOT, "docs", "when-a-step-fails.md"), encoding="utf-8") as f:
            self.assertIn("python3 scripts/setup_browser.py helper", f.read())

    def test_the_accounts_step_names_each_command_of_the_tool(self):
        with open(os.path.join(ROOT, ".claude", "setup-text.md"), encoding="utf-8") as f:
            text = f.read()
        step = text.split("## /setup accounts")[1].split("\n## /setup forms")[0]
        for command in ("defaults", "look", "list", "use", "marker", "device", "by-hand", "helper", "switches"):
            self.assertIn(f"python3 scripts/setup_browser.py {command}", step)
        self.assertIn("scripts/form_browser.sh", step)
        self.assertIn("/setup browser", step)


if __name__ == "__main__":
    unittest.main()
