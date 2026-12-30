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

    def forms(self, kind, files=(), commands=(), **parts):
        """The browsers for the forms on a simulated computer."""
        return list(system.browsers(kind, drive=DRIVE, apps=APPS, exists=lambda place: place in files,
                                    which=lambda name: os.path.join(os.sep + "bin", name) if name in commands else None, **parts))

    def test_firefox_comes_last_for_the_forms_and_for_the_search_agents(self):
        app = os.path.join(APPS, system.FIREFOX_APP)
        windows = [os.path.join(DRIVE, folder, system.FIREFOX_WINDOWS) for folder in system.WINDOWS_FOLDERS]
        command = os.path.join(os.sep + "bin", system.FIREFOX_COMMANDS[0])
        first = os.path.join(os.sep + "bin", system.COMMANDS[-1])
        with mock.patch.object(system, "refusal", lambda program: None):
            self.assertEqual(self.forms("wsl", files=windows, commands=(system.FIREFOX_COMMANDS[0], system.COMMANDS[-1])),
                             [first, *windows, command])
            self.assertEqual(self.forms("linux", files=windows, commands=system.FIREFOX_COMMANDS[:1]), [command])
            self.assertEqual(self.forms("macos", files=[app]), [app])
        # A search agent never gets it: with only this browser, the search agents have none.
        for kind, files in (("wsl", windows), ("macos", [app]), ("linux", ())):
            self.assertIsNone(finder(kind, files=files, commands=system.FIREFOX_COMMANDS))

    def test_a_firefox_that_cannot_do_the_work_is_not_listed(self):
        with mock.patch.object(system, "refusal", lambda program: "a reason"):
            self.assertEqual(self.forms("linux", commands=system.FIREFOX_COMMANDS), [])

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


class RefusalTest(unittest.TestCase):
    """The version of an installed program, read with no window, and the packages that cannot do the work."""

    def setUp(self):
        self.folder = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)

    def program(self, name, text="exit 1", folder="program"):
        path = os.path.join(self.folder, folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/" f"bin/sh\n{text}\n")
        os.chmod(path, 0o755)
        return path

    def ini(self, version, folder="program"):
        os.makedirs(os.path.join(self.folder, folder), exist_ok=True)
        with open(os.path.join(self.folder, folder, "application.ini"), "w", encoding="utf-8") as f:
            f.write(f"[App]\nName=x\nVersion={version}\n")

    def test_the_version_comes_from_the_file_beside_the_program_and_the_program_is_not_started(self):
        name = os.path.basename(system.FIREFOX_WINDOWS)
        started = os.path.join(self.folder, "started")
        path = self.program(name, f"touch '{started}'; echo 'X 200.0'")
        for version, good in (("150.0", True), ("156.0.1", True), ("1000.0", True), ("149.9", False), ("140.3.0esr", False)):
            self.ini(version)
            said = system.refusal(path)
            self.assertEqual(said is None, good, (version, said))
            if not good:
                self.assertIn(version.removesuffix("esr"), said)
                self.assertIn(str(system.FIREFOX_VERSION), said)
        os.remove(os.path.join(self.folder, "program", "application.ini"))
        self.assertIn("cannot be read", system.refusal(path))  # a program of Windows is never started for its version
        self.assertFalse(os.path.exists(started))

    def test_the_file_beside_the_real_program_counts_also_for_an_application_of_macos(self):
        other = os.path.join(self.folder, system.FIREFOX_COMMANDS[0])
        os.symlink(self.program(system.FIREFOX_COMMANDS[0]), other)
        self.ini("156.0")
        self.assertIsNone(system.refusal(other))
        app = self.program(os.path.basename(system.FIREFOX_APP), folder="one/Contents/MacOS")
        self.ini("151.0", "one/Contents/Resources")
        self.assertIsNone(system.refusal(app))

    def test_a_script_with_no_file_beside_it_is_asked_for_its_version(self):
        self.assertIsNone(system.refusal(self.program(system.FIREFOX_COMMANDS[0], "echo 'X 156.0'")))
        self.assertIn("128.4", system.refusal(self.program(system.FIREFOX_COMMANDS[0], "echo 'X 128.4.0esr'")))

    def test_the_snap_package_is_refused_with_the_name_of_the_other_package(self):
        name = system.FIREFOX_COMMANDS[0]
        snap = os.path.join(self.folder, "snap", "bin")
        os.makedirs(snap)
        os.symlink(self.program("snap", "echo 'X 156.0'"), os.path.join(snap, name))
        script = self.program(name, f"exec {os.sep}snap/bin/{name} \"$@\"")  # the package of the system that only starts the Snap
        for path in (os.path.join(snap, name), script):
            said = system.refusal(path)
            self.assertIn("Snap", said)
            self.assertIn("https://www.", said)

    def test_each_other_browser_has_no_such_check(self):
        self.assertIsNone(system.refusal(os.path.join(os.sep + "bin", system.COMMANDS[0])))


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
            code = system.main(["save"], find=lambda: {**self.found, "program": None, "form_program": None})
        self.assertEqual(code, 1)
        self.assertIn(system.NO_BROWSER, err.getvalue())
        self.assertNotIn(os.sep, err.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.my, "computer.json")))

    def test_with_only_firefox_the_forms_and_the_search_agents_get_it(self):
        firefox = os.path.join(os.sep + "bin", system.FIREFOX_COMMANDS[0])

        with mock.patch.object(system, "browsers", lambda kind, **more: iter([firefox])), mock.patch.object(system, "system", lambda: "linux"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            found = system.find()
            self.assertEqual((found["program"], found["form_program"]), (firefox, firefox))
            self.assertEqual(found["form_profile"], os.path.join(settings.path("browser-profiles"), system.FORM_PROFILE))
            self.assertEqual(system.main(["save"]), 0)
            self.assertEqual(self.saved()["browsers"], {"search_agents": firefox, "form_browser": firefox})
            settings.set(system.KEYS["form_program"], os.path.join(os.sep + "bin", system.COMMANDS[0]))  # the two parts can have two browsers
            out.truncate(0)
            self.assertEqual((system.main(["sign", "form"]), system.main(["sign", "search"])), (0, 0))
        self.assertEqual(out.getvalue().strip("\0"), f"\n{system.FIREFOX_SIGN}\n")

    def test_a_first_port_that_comes_later_keeps_the_port_of_the_forms_outside_its_block(self):
        native = os.path.join(os.sep + "bin", system.COMMANDS[0])
        with mock.patch.object(system, "browsers", lambda kind, **more: iter([native])), \
                mock.patch.object(system, "free_port", lambda program: 20000):
            for form, first in ((20050, 20051), (20000, 20001), (19999, 20000), (20100, 20000), (65535, 20000)):
                settings.set(system.KEYS["form_port"], str(form))
                self.assertEqual(system.find()["first"], first)

    def test_a_system_that_is_not_supported_stops_the_command(self):
        def refuse():
            raise system.NotSupported("this system is not supported")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(system.main(["detect"], find=refuse), 1)
        self.assertIn("not supported", err.getvalue())


def make_tool(folder, version):
    """A program with the name of the browser tool that prints this version. Its path."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, system.TOOL)
    with open(path, "w", encoding="utf-8") as f:
        f.write("#!/" f"bin/sh\necho '{system.TOOL} {version}'\n")
    os.chmod(path, 0o755)
    return path


class ToolTest(unittest.TestCase):
    """The browser tool: one place names the program, and a program that is too old is one clear line."""
    setUp = SaveTest.setUp

    def ask(self, version=None, saved=True):
        folder = os.path.join(self.my, "tools")
        path = make_tool(folder, version) if version else os.path.join(folder, system.TOOL)
        if saved:
            settings.set(f"computer.tools.{system.TOOL}", path)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.defpath}):
            code = system.main(["tool"], find=None)
        return code, out.getvalue().strip(), err.getvalue().strip()

    def test_the_saved_program_is_the_tool_and_with_none_the_one_on_the_search_path(self):
        self.assertEqual(self.ask("99.0.0", saved=False), (0, system.TOOL, ""))
        self.assertEqual(self.ask("99.0.0"), (0, os.path.join(self.my, "tools", system.TOOL), ""))

    def test_an_old_program_after_an_update_with_no_new_setup_is_one_line(self):
        for version in ("0.34.0", "0.45.0", "no version"):
            code, out, err = self.ask(version)
            self.assertEqual((code, out, len(err.splitlines())), (1, "", 1), version)
            self.assertIn("/setup computer", err)
        self.assertEqual(self.ask("0.100.0")[0], 0)  # numbers, not letters

    def test_a_program_that_is_not_there_is_one_line(self):
        code, out, err = self.ask()
        self.assertEqual((code, out, len(err.splitlines())), (1, "", 1))
        self.assertIn("not installed", err)


class ReadyTest(unittest.TestCase):
    """The first line of the search agents and of the forms when the browser is missing."""
    setUp = SaveTest.setUp

    def line(self, part, installed=None):
        try:
            return system.ready(part, browser=lambda kind: installed)
        except system.Lacking as error:
            return str(error)

    def test_with_no_browser_the_line_names_the_browsers_to_install(self):
        with mock.patch.object(system, "browsers", lambda kind, **places: iter(())):
            for part in system.PARTS:
                self.assertEqual(self.line(part), system.NO_BROWSER + ", then type /setup browser")
                with mock.patch.object(system, "refused", lambda kind: ["the reason"]):  # an installed browser that is too old
                    self.assertEqual(self.line(part), system.NO_BROWSER + ", then type /setup browser. the reason")
        self.assertTrue(all(name in system.NO_BROWSER for name in (*system.APPS, system.FIREFOX)))

    def test_with_a_browser_the_line_names_the_step_that_is_missing(self):
        for part in system.PARTS:
            self.assertIn("scripts/system.py save", self.line(part, "a browser"))
        system.save(self.found)  # its program is not on this computer
        for part, key in (("search", "program"), ("form", "form_program")):
            self.assertIn(f"set {system.KEYS[key]} ", self.line(part, "a browser"))
            with mock.patch.object(system, "browsers", lambda kind, **places: iter(())):
                self.assertRegex(self.line(part), "Install one of.*, then type /setup browser")  # the browser was removed and no other one is there
            settings.set(system.KEYS[key], sys.executable)
            self.assertIsNone(self.line(part))

    def test_a_browser_that_no_table_names_is_a_browser(self):
        settings.set(system.KEYS["program"], sys.executable)
        self.assertIn("scripts/system.py save", self.line("search"))

    def test_a_computer_file_that_cannot_be_read_keeps_its_own_line(self):
        with open(os.path.join(self.my, "computer.json"), "w", encoding="utf-8") as f:
            f.write("{")
        with self.assertRaises(settings.SettingsError):
            system.ready("search", browser=lambda kind: None)

    def test_the_command_gives_one_line(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), mock.patch.object(system, "browsers", lambda kind, **places: iter(())):
            self.assertEqual(system.main(["ready", "search"], find=None), 1)
        self.assertEqual(err.getvalue(), f"system: {system.NO_BROWSER}, then type /setup browser\n")


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "the browser script needs bash and jq")
class BrowserScriptTest(unittest.TestCase):
    SCRIPT = os.path.join(ROOT, "scripts", "browser.sh")

    def run_script(self, *args, my=None, **more):
        env = {**os.environ, settings.VARIABLE: my or tempfile.gettempdir(), **more}
        return subprocess.run([self.SCRIPT, *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)

    def test_the_self_test_passes_with_the_block_of_local_files(self):
        done = self.run_script("self-test")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "self-test passed"), done.stderr)

    @unittest.skipIf(sys.platform == "darwin", "macOS finds a browser by its application, not on the search path")
    def test_with_no_values_in_the_computer_file_a_start_names_the_command_that_writes_them(self):
        with tempfile.TemporaryDirectory() as my:
            os.symlink(sys.executable, os.path.join(my, system.COMMANDS[0]))  # a browser is on the search path
            done = self.run_script("start", "20000", my=my, PATH=my + os.pathsep + os.environ["PATH"])
        self.assertEqual(done.returncode, 1)
        self.assertIn("scripts/system.py save", done.stderr)
        self.assertEqual(len(done.stderr.strip().splitlines()), 1)

    def values(self, my, program, tool):
        env = {**os.environ, settings.VARIABLE: my}
        for key, value in ((system.KEYS["program"], program), (system.KEYS["first"], "20000"), (system.KEYS["profiles"], my),
                           (f"computer.tools.{system.TOOL}", tool)):
            subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "settings.py"), "set", key, value],
                           env=env, check=True, capture_output=True)

    def test_a_browser_that_was_removed_is_one_line_at_once(self):
        with tempfile.TemporaryDirectory() as my:
            self.values(my, os.path.join(my, "no-such-browser"), make_tool(os.path.join(my, "tools"), "99.0.0"))
            done = self.run_script("start", "20000", my=my)
        self.assertEqual((done.returncode, len(done.stderr.strip().splitlines())), (1, 1), done.stderr)
        self.assertRegex(done.stderr, "Install one of|is not installed")

    def test_a_stop_ends_the_process_of_the_tool_for_this_port_only(self):
        with tempfile.TemporaryDirectory() as my:
            tool = make_tool(os.path.join(my, "tools"), "99.0.0")
            with open(tool, "a", encoding="utf-8") as f:
                f.write('echo "$1 $AGENT_BROWSER_SESSION $AGENT_BROWSER_NO_VERSION_CHECK" >> "$0.calls"\n')
            self.values(my, "no-such-browser", tool)
            done = self.run_script("stop", "20007", my=my)
            self.assertEqual((done.returncode, done.stdout), (0, "stopped 20007\n"), done.stderr)
            with open(tool + ".calls", encoding="utf-8") as f:
                ended = [line.split() for line in f if line.startswith("close")]
        self.assertEqual(ended, [["close", *system.tool_environment("search-agent-20007").values()]])  # one place names both values

    def test_with_a_tool_that_is_too_old_no_browser_is_started(self):
        with tempfile.TemporaryDirectory() as my:
            started = os.path.join(my, "started")
            program = os.path.join(my, "browser")
            with open(program, "w", encoding="utf-8") as f:
                f.write("#!/" f"bin/sh\ntouch '{started}'\n")
            os.chmod(program, 0o755)
            self.values(my, program, make_tool(os.path.join(my, "tools"), "0.34.0"))
            done = self.run_script("start", "20000", my=my)
            self.assertEqual((done.returncode, done.stdout, len(done.stderr.strip().splitlines())), (1, "", 1), done.stderr)
            self.assertIn("/setup computer", done.stderr)
            self.assertFalse(os.path.exists(started))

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
