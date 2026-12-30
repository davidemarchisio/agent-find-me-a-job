#!/usr/bin/env python3
"""The tests of the system module, with a simulated WSL, Linux and macOS, and the self-test of the browser script.

No test reads the real computer: the name of the system, the files that exist and the
commands that are installed are given to the module. Each place of a browser is
taken from the table of the module, so this file names no browser and no path.
Run: python3 scripts/test_system.py
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import system  # noqa: E402

DRIVE = os.sep + "drive"
APPS = os.sep + "apps"
WINDOWS_PROFILES = os.path.join(DRIVE, "data", "profiles")


def windows_places():
    return [os.path.join(DRIVE, folder, place) for place in system.WINDOWS for folder in system.WINDOWS_FOLDERS]


def finder(kind, files=(), commands=()):
    """The search of the module on a simulated computer."""
    return system.browser(kind, drive=DRIVE, apps=APPS, exists=lambda place: place in files,
                          which=lambda name: os.path.join(os.sep + "bin", name) if name in commands else None)


class SystemTest(unittest.TestCase):
    def test_the_three_systems_are_found(self):
        self.assertEqual(system.system("Linux", "6.6.87-microsoft-" + "standard-WSL2", {}), "wsl")
        self.assertEqual(system.system("Linux", "4.4.0-19041-Microsoft", {}), "wsl")
        self.assertEqual(system.system("Linux", "6.8.0-generic", {"WSL_DISTRO_NAME": "any"}), "wsl")
        self.assertEqual(system.system("Linux", "6.8.0-generic", {}), "linux")
        self.assertEqual(system.system("Darwin", "24.1.0", {}), "macos")

    def test_windows_with_no_wsl_and_an_unknown_system_are_refused(self):
        for name in ("Windows", "FreeBSD", ""):
            with self.assertRaisesRegex(system.NotSupported, "not supported"):
                system.system(name, "10", {})

    def test_the_language_of_this_computer_is_the_one_of_windows_or_of_the_locale(self):
        for windows, environ, kind, tag in (("it-IT", {"LANG": "C.UTF-8"}, "wsl", "it-IT"), (None, {"LANG": "de_DE.UTF-8"}, "wsl", "de-DE"),
                                            ("it-IT", {"LANG": "fr_FR.UTF-8"}, "linux", "fr-FR"),
                                            (None, {"LC_ALL": "pt_BR", "LANG": "en_US.UTF-8"}, "macos", "pt-BR"),
                                            (None, {"LANG": "C.UTF-8"}, "linux", None), (None, {"LANG": "POSIX"}, "linux", None),
                                            (None, {}, "linux", None)):
            with mock.patch.object(system, "_line", lambda command: windows):
                self.assertEqual(system.language(kind, environ), tag, (windows, environ, kind))

    def test_each_browser_of_the_table_is_found_on_its_system(self):
        for place in windows_places():
            self.assertEqual(finder("wsl", files=[place]), place)
        for command in system.COMMANDS:
            self.assertEqual(finder("linux", commands=[command]), os.path.join(os.sep + "bin", command))
            self.assertEqual(finder("wsl", commands=[command]), os.path.join(os.sep + "bin", command))
        for name in system.APPS:
            place = os.path.join(APPS, name + ".app", "Contents", "MacOS", name)
            self.assertEqual(finder("macos", files=[place]), place)
        self.assertEqual(len(system.WINDOWS), 3)  # no installer puts the fourth browser at one place on Windows
        self.assertEqual(len(system.APPS), 4)
        self.assertGreaterEqual(len(system.COMMANDS), 4)

    def test_the_first_browser_of_the_table_wins_and_no_browser_gives_none(self):
        places = windows_places()
        self.assertEqual(finder("wsl", files=places, commands=system.COMMANDS), places[0])
        self.assertEqual(finder("linux", commands=system.COMMANDS), os.path.join(os.sep + "bin", system.COMMANDS[0]))
        for kind in ("wsl", "linux", "macos"):
            self.assertIsNone(finder(kind))

    def test_each_installed_browser_is_listed_in_the_order_of_the_tables(self):
        places, commands = windows_places()[:2], system.COMMANDS[:2]
        found = list(system.browsers("wsl", drive=DRIVE, apps=APPS, exists=lambda place: place in places,
                                     which=lambda name: os.path.join(os.sep + "bin", name) if name in commands else None))
        self.assertEqual(found, [*places, *(os.path.join(os.sep + "bin", name) for name in commands)])
        self.assertEqual(list(system.browsers("macos", apps=APPS, exists=lambda place: False)), [])

    def test_two_names_of_one_program_are_one_browser(self):
        one = os.path.join(os.sep + "bin", system.COMMANDS[0])
        found = list(system.browsers("linux", which=lambda name: one if name in system.COMMANDS[:2] else None))
        self.assertEqual(found, [one])

    def test_no_windows_place_is_searched_outside_wsl(self):
        asked = []
        system.browser("linux", drive=DRIVE, apps=APPS, exists=lambda place: asked.append(place), which=lambda name: None)
        system.browser("macos", drive=DRIVE, apps=APPS, exists=lambda place: asked.append(place), which=lambda name: None)
        self.assertFalse([place for place in asked if place.startswith(DRIVE) or place.endswith(".exe")])

    def test_a_windows_browser_gets_its_profiles_on_a_windows_drive(self):
        place = windows_places()[0]
        self.assertTrue(system.is_windows(place))
        self.assertEqual(system.profiles(place, windows_data=lambda: WINDOWS_PROFILES),
                         os.path.join(WINDOWS_PROFILES, system.FOLDER, "browser-profiles"))
        native = os.path.join(os.sep + "bin", system.COMMANDS[0])
        self.assertFalse(system.is_windows(native))
        self.assertEqual(system.profiles(native, windows_data=None), settings.path("browser-profiles"))

    def test_a_free_block_of_ports_is_inside_the_range_of_ports(self):
        native = os.path.join(os.sep + "bin", system.COMMANDS[0])
        first = system.free_port(native, windows_port=None)
        self.assertTrue(1024 <= first and first + system.BLOCK - 1 <= 65535)

    def test_a_windows_browser_gets_a_port_that_windows_names(self):
        place = windows_places()[0]
        self.assertEqual(system.free_port(place, windows_port=lambda: 50123), 50123)
        self.assertEqual(system.free_port(place, windows_port=lambda: 65535), 65536 - system.BLOCK)
        self.assertIsNone(system.free_port(place, windows_port=lambda: None))


class SaveTest(unittest.TestCase):
    def setUp(self):
        self.my = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.my)
        self.old = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if self.old is None
                        else os.environ.__setitem__(settings.VARIABLE, self.old))
        self.found = {"system": "linux", "program": os.path.join(os.sep + "bin", system.COMMANDS[0]),
                      "profiles": os.path.join(self.my, "browser-profiles"), "first": 20000}
        self.found.update(form_program=self.found["program"], form_port=20100,
                          form_profile=os.path.join(self.found["profiles"], system.FORM_PROFILE))

    def saved(self):
        with open(os.path.join(self.my, "computer.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_the_port_of_the_form_browser_is_outside_the_block_of_the_search_agents(self):
        self.assertEqual(system.form_port("program", 20000, free_port=lambda program: 20100), 20100)
        self.assertEqual(system.form_port("program", 20000, free_port=lambda program: 19999), 19999)
        self.assertEqual(system.form_port("program", None, free_port=lambda program: 20000), 20000)
        self.assertIsNone(system.form_port("program", 20000, free_port=lambda program: None))
        for inside in (20000, 20050, 20099):  # a port of the block: the port after the block
            self.assertEqual(system.form_port("program", 20000, free_port=lambda program: inside), 20100)
        last = 65536 - system.BLOCK
        self.assertEqual(system.form_port("program", last, free_port=lambda program: last), last - 1)

    def test_save_writes_the_values_of_the_form_browser_too(self):
        system.save(self.found)
        computer = self.saved()
        self.assertEqual(computer["browsers"]["form_browser"], self.found["program"])
        self.assertEqual(computer["ports"]["form_browser"], 20100)
        self.assertEqual(computer["profiles"]["form_browser"], self.found["form_profile"])

    def test_save_writes_the_four_values_to_the_computer_file(self):
        self.assertEqual(system.save(self.found), list(system.KEYS.values()))
        computer = self.saved()
        self.assertEqual(computer["system"], "linux")
        self.assertEqual(computer["browsers"]["search_agents"], self.found["program"])
        self.assertEqual(computer["profiles"]["search_agents"], self.found["profiles"])
        self.assertEqual(computer["ports"]["search_agents"], 20000)

    def test_save_keeps_a_value_that_the_user_set_and_always_writes_the_system(self):
        settings.set("computer.system", "macos")
        settings.set(system.KEYS["program"], "my-own-program")
        settings.set(system.KEYS["first"], "30000")
        self.assertEqual(system.save(self.found), [system.KEYS[name] for name in (
            "system", "profiles", "form_program", "form_profile", "form_port")])
        computer = self.saved()
        self.assertEqual((computer["system"], computer["browsers"]["search_agents"], computer["ports"]["search_agents"]),
                         ("linux", "my-own-program", 30000))

    def test_with_no_browser_nothing_is_saved_and_the_message_holds_no_path(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = system.main(["save"], find=lambda: {**self.found, "program": None})
        self.assertEqual(code, 1)
        self.assertIn("no browser", err.getvalue())
        self.assertNotIn(os.sep, err.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.my, "computer.json")))

    def test_a_system_that_is_not_supported_stops_the_command(self):
        def refuse():
            raise system.NotSupported("this system is not supported")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(system.main(["detect"], find=refuse), 1)
        self.assertIn("not supported", err.getvalue())


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "the browser script needs bash and jq")
class BrowserScriptTest(unittest.TestCase):
    SCRIPT = os.path.join(ROOT, "scripts", "browser.sh")

    def run_script(self, *args, my=None):
        env = {**os.environ, settings.VARIABLE: my or tempfile.gettempdir()}
        return subprocess.run([self.SCRIPT, *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)

    def test_the_self_test_passes_with_the_block_of_local_files(self):
        done = self.run_script("self-test")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "self-test passed"), done.stderr)

    def test_with_no_values_in_the_computer_file_a_start_names_the_command_that_writes_them(self):
        with tempfile.TemporaryDirectory() as my:
            done = self.run_script("start", "20000", my=my)
        self.assertEqual(done.returncode, 1)
        self.assertIn("scripts/system.py save", done.stderr)

    def test_a_port_outside_the_block_and_an_unknown_command_are_refused(self):
        with tempfile.TemporaryDirectory() as my:
            env = {**os.environ, settings.VARIABLE: my}
            for key, value in (("program", "no-such-program"), ("first", "20000"), ("profiles", my)):
                subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "settings.py"), "set",
                                system.KEYS[key], value], env=env, check=True, capture_output=True)
            for args in (("start", "19999"), ("stop", str(20000 + system.BLOCK)), ("start", "20000;ls"), ("restart", "20000")):
                done = self.run_script(*args, my=my)
                self.assertEqual(done.returncode, 1, args)
            self.assertEqual(os.listdir(my), ["computer.json"])  # a refused call makes no profile


if __name__ == "__main__":
    unittest.main()
