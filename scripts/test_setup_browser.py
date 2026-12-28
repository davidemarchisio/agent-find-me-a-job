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
import sys
import tempfile
import threading
import unittest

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
        for word in ("CSV", "you sign in yourself", "sent with your mail connection", "this step offers the scheduled tracker update"):
            self.assertIn(word, self.out)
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
        self.assertIn("extension", lines[-1])

    def test_the_same_browser_changes_nothing(self):
        setup_browser.use(1, NATIVE, **self.parts)
        self.assertEqual(self.saved(setup_browser.DEVICE), DEVICE)
        self.assertEqual(self.saved(setup_browser.PORT), FORM)

    def test_a_number_outside_the_list_is_refused(self):
        for number in (0, 3):
            with self.assertRaises(setup_browser.BrowserError):
                setup_browser.use(number, NATIVE, **self.parts)
        self.assertEqual(self.command("use", "first"), 2)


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


class CommandFileTest(unittest.TestCase):
    def test_the_accounts_step_names_each_command_of_the_tool(self):
        with open(os.path.join(ROOT, ".claude", "commands", "setup.md"), encoding="utf-8") as f:
            text = f.read()
        step = text.split("## /setup accounts")[1].split("\n## /setup forms")[0]
        for command in ("defaults", "look", "list", "use", "marker", "device", "by-hand"):
            self.assertIn(f"python3 scripts/setup_browser.py {command}", step)
        self.assertIn("scripts/form_browser.sh", step)
        self.assertIn("/setup browser", step)


if __name__ == "__main__":
    unittest.main()
