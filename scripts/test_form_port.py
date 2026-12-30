#!/usr/bin/env python3
"""Tests of the port way to fill a form (scripts/form_port.py).

No test starts a browser and no test makes a request: a stand-in takes the place of the command-line
browser tool and keeps each command that it gets. Each test works in an empty personal folder.
Run: python3 scripts/test_form_port.py
"""
import base64
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import form_port  # noqa: E402
import settings  # noqa: E402
import setup_browser  # noqa: E402
import system  # noqa: E402
from test_job_flags import make_person  # noqa: E402

FORM = 20100  # a number that this test plants


class Tool:
    """The stand-in of the browser tool: it keeps each command, and it answers as a field that holds what was filled."""

    def __init__(self, code=0, holds=None):
        self.calls, self.code, self.holds = [], code, holds

    def __call__(self, command, **options):
        self.calls.append(command)
        self.session = options["env"]["AGENT_BROWSER_SESSION"]
        self.version_check = options["env"]["AGENT_BROWSER_NO_VERSION_CHECK"]
        words = command[3:]
        if words[:1] == ["fill"] and self.holds is None:
            self.filled = words[2]
        out = (self.holds if self.holds is not None else getattr(self, "filled", "")) if words[:2] == ["get", "value"] else "done"
        return subprocess.CompletedProcess(command, self.code, out + "\n", "a line of the tool\n" if self.code else "")


class Page(Tool):
    """The stand-in for a browser of Windows: it answers each script with the next answer of the list."""

    def __init__(self, *answers, fails=()):
        super().__init__()
        self.answers, self.fails, self.scripts = list(answers), fails, []

    def __call__(self, command, **options):
        done = super().__call__(command, **options)
        words = command[3:]
        if words[0] in self.fails:
            return subprocess.CompletedProcess(command, 1, "", "✗ Element not found\n")
        if words[0] == "eval":
            self.scripts.append(options["input"])
            done.stdout = json.dumps(self.answers.pop(0)) + "\n"
        return done

    def words(self):
        return [call[3:] for call in self.calls]


class Case(unittest.TestCase):
    def setUp(self):
        self.my = make_person(self)
        patch = mock.patch.object(system, "browser_tool", lambda: system.TOOL)  # the test of the program is in test_system.py
        patch.start()
        self.addCleanup(patch.stop)
        self.tool = Tool()

    def run_main(self, *args, tool=None, port=lambda: FORM):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = form_port.main(list(args), run=tool or self.tool, port=port)
        return code, out.getvalue(), err.getvalue()

    def words(self, *args):
        """The words that the tool got for one command, after its name and the port."""
        self.tool.calls.clear()
        code, _, err = self.run_main(*args)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.tool.calls), 1)
        self.assertEqual(self.tool.calls[0][1:3], ["--cdp", str(FORM)])
        return self.tool.calls[0][3:]


class FormPortTest(Case):
    def test_each_command_is_one_command_of_the_tool_on_the_port_of_the_form_browser(self):
        self.assertEqual(self.words("tabs"), ["tab", "list"])
        self.assertEqual(self.tool.session, f"form-browser-{FORM}")  # not the session of a search agent
        self.assertEqual(self.tool.version_check, "1")  # the tool sends no request of its own
        self.tool.calls.clear()
        code, _, err = self.run_main("open", "http://localhost:1/")  # a new tab first, then the address in it
        self.assertEqual(code, 0, err)
        self.assertEqual([call[1:] for call in self.tool.calls],
                         [["--cdp", str(FORM), "tab", "new"], ["--cdp", str(FORM), "open", "http://localhost:1/"]])
        self.assertEqual(self.words("tab", "t2"), ["tab", "t2"])
        self.assertEqual(self.words("read"), ["snapshot"])
        self.assertEqual(self.words("fill", "@e1", "Erika Musterfrau"), ["fill", "@e1", "Erika Musterfrau"])
        self.assertEqual(self.words("select", "@e2", "Germany"), ["select", "@e2", "Germany"])
        self.assertEqual(self.words("check", "@e3"), ["check", "@e3"])
        self.assertEqual(self.words("value", "@e1"), ["get", "value", "@e1"])
        self.assertEqual(self.words("click", "@e4"), ["click", "@e4"])

    def test_the_output_of_the_tool_is_printed(self):
        self.assertEqual(self.run_main("read"), (0, "done\n", ""))

    def test_the_tool_is_the_one_program_of_the_system(self):
        with mock.patch.object(system, "browser_tool", lambda: "the program"):
            self.words("tabs")
        self.assertEqual(self.tool.calls[0][0], "the program")

    def test_upload_takes_a_file_of_the_personal_folder_only(self):
        inside = os.path.join(self.my, "applications", "cv.pdf")
        os.makedirs(os.path.dirname(inside))
        with open(inside, "wb"):
            pass
        self.assertEqual(self.words("upload", "@e5", inside), ["upload", "@e5", inside])
        outside = os.path.join(os.path.dirname(self.my), "other.pdf")
        for path in (outside, os.path.join(self.my, "applications", "nothing.pdf"), self.my, "cv.pdf"):
            self.tool.calls.clear()
            code, out, err = self.run_main("upload", "@e5", path)
            self.assertEqual((code, out, self.tool.calls), (1, "", []), path)
            self.assertIn("personal folder", err)

    def test_no_command_passes_an_option_to_the_tool(self):
        """No stealth mode, no other client name, no other port: an argument that reads as an option is refused."""
        for args in (("open", "--user-agent=x"), ("fill", "--cdp", "1"), ("fill", "@e1", "--headers"),
                     ("check", "-x"), ("tab", "--session"), ("select", "@e1", "--profile")):
            code, out, err = self.run_main(*args)
            self.assertEqual((code, out, self.tool.calls), (2, "", []), args)
        self.assertEqual(self.words("fill", "@e1", "-5 %"), ["fill", "@e1", "-5 %"])  # a text can start with a minus sign
        self.assertEqual({words for words, _ in form_port.COMMANDS.values()},
                         {("tab", "list"), ("open",), ("tab",), ("snapshot",), ("fill",), ("select",),
                          ("check",), ("get", "value"), ("upload",), ("click",)})

    def test_wrong_call_gives_the_usage(self):
        for args in ((), ("fill", "@e1"), ("read", "x"), ("eval", "1"), ("cookies",), ("upload", "@e1"), ("open", "")):
            code, out, err = self.run_main(*args)
            self.assertEqual((code, out, self.tool.calls), (2, "", []), args)
            self.assertIn("form_port.py read", err)

    def test_a_failure_of_the_tool_is_exit_1_with_its_line(self):
        code, out, err = self.run_main("click", "@e9", tool=Tool(code=1))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("a line of the tool", err)

    def test_the_line_of_the_error_holds_no_note_of_the_tool(self):
        def noisy(command, **options):
            return subprocess.CompletedProcess(command, 1, "", "[agent-browser] launched browser\n✗ No option matched\n"
                                               "Available options:\n{}\n⚠ This browser is behind the current stable release\n")
        code, out, err = self.run_main("select", "@e1", "x", tool=noisy)
        self.assertEqual((code, out, err), (1, "", "form_port: the browser tool failed: No option matched.\n"))

    def test_a_browser_that_another_control_program_holds_is_one_line_with_the_repair(self):
        def held(command, **options):
            return subprocess.CompletedProcess(command, 1, "", "✗ CDP connection failed: The browser already has an " + form_port.HELD + ".\nEnd it\n")
        code, out, err = self.run_main("read", tool=held)
        self.assertEqual((code, out, len(err.strip().splitlines())), (1, "", 1))
        self.assertIn("Close the window of the job browser, then start it again: scripts/form_browser.sh", err)

    def test_a_note_of_the_tool_is_no_part_of_a_value(self):
        def noisy(command, **options):
            return subprocess.CompletedProcess(command, 0, "the value\n", "[agent-browser] launched browser\n")
        self.assertEqual(self.run_main("value", "@e1", tool=noisy), (0, "the value\n", ""))

    def test_no_tool_or_an_old_one_on_this_computer_is_one_line(self):
        def lacking():
            raise system.Lacking("the tool is too old")
        with mock.patch.object(system, "browser_tool", lacking):
            code, out, err = self.run_main("tabs")
        self.assertEqual((code, out, self.tool.calls), (1, "", []))
        self.assertEqual(err, "form_port: the tool is too old.\n")

    def test_form_browser_that_does_not_answer(self):
        def port():
            raise setup_browser.BrowserError("the job browser does not answer on its port")
        code, out, err = self.run_main("read", port=port)
        self.assertEqual((code, out, self.tool.calls), (1, "", []))
        self.assertIn("does not answer", err)

    def test_own_browser_of_the_user_has_no_port(self):
        settings.set("computer.forms", "own browser")
        ended, out, err = self.run_main("read")
        self.assertEqual((ended, out, self.tool.calls), (1, "", []))
        self.assertIn("no port", err)
        self.assertEqual(settings.get("computer.forms"), "own browser")
        # Setup can save this way after a change to a new profile: its test asks the port, not the old choice.
        self.assertEqual(self.run_main("test")[0], 0)
        self.assertEqual(settings.get("computer.forms"), form_port.WAY)

    def test_fill_with_an_empty_text_empties_a_field(self):
        self.assertEqual(self.words("fill", "@e1", ""), ["fill", "@e1", ""])

    def test_setup_test_fills_a_page_of_this_computer_and_saves_the_way(self):
        code, out, err = self.run_main("test")
        self.assertEqual(code, 0, err)
        self.assertEqual(settings.get("computer.forms"), form_port.WAY)
        self.assertIn("saved: computer.forms", out)
        new, opened, filled, read, closed = (call[3:] for call in self.tool.calls)
        self.assertEqual(new, ["tab", "new"])
        self.assertEqual(opened[0], "open")
        self.assertRegex(opened[1], r"^http://localhost:\d+/$")
        self.assertEqual(filled[:2], ["fill", form_port.TEST_FIELD])
        self.assertEqual(read, ["get", "value", form_port.TEST_FIELD])
        self.assertEqual(closed, ["tab", "close"])
        self.assertFalse(any("click" in call or "check" in call for call in self.tool.calls))  # nothing is submitted

    def test_setup_test_fails_when_the_field_does_not_hold_the_text(self):
        for tool in (Tool(holds=""), Tool(code=1)):
            code, out, err = self.run_main("test", tool=tool)
            self.assertEqual((code, out), (1, ""))
            self.assertIn("forms by hand", err)
            self.assertNotEqual(setup_browser.value("computer.forms"), form_port.WAY)

    def test_port_is_a_value_of_the_forms_field(self):
        self.assertIn(form_port.WAY, settings.FORMS)


class WindowsUploadTest(Case):
    """A browser of Windows cannot read a path of WSL: the bytes of the file go into the field."""

    def setUp(self):
        super().setUp()
        settings.set(setup_browser.PROGRAM, os.path.join(os.sep, "place", "browser.exe"))
        self.folder = os.path.join(self.my, "applications")
        os.makedirs(self.folder)

    def file(self, name, content=b"%PDF-1"):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as f:
            f.write(content)
        return path

    def given(self, script):
        """The values that a script got: the text after the function is JSON."""
        return json.loads("[" + script[script.rindex(form_port.ARGUMENTS) + len(form_port.ARGUMENTS):].removesuffix(")") + "]")

    def test_upload_takes_a_file_of_the_personal_folder_only(self):
        for path in (os.path.join(os.path.dirname(self.my), "other.pdf"), self.my, "cv.pdf"):
            code, out, err = self.run_main("upload", "@e5", path)
            self.assertEqual((code, out, self.tool.calls), (1, "", []), path)
            self.assertIn("personal folder", err)

    def test_a_selector_gets_the_bytes_with_one_script_and_no_path(self):
        # focus does nothing on a hidden field: a selector is searched in the page itself
        page = Page({"held": [["cv.pdf", 6]]})
        code, out, err = self.run_main("upload", "#cv", self.file("cv.pdf"), tool=page)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("cv.pdf", out)
        self.assertEqual(page.words(), [["eval", "--stdin"]])
        field, files, _ = self.given(page.scripts[0])
        self.assertEqual(field, "#cv")
        self.assertEqual(files, [{"name": "cv.pdf", "type": "application/pdf", "data": base64.b64encode(b"%PDF-1").decode()}])
        self.assertNotIn(self.folder, page.scripts[0])

    def test_firefox_gets_the_bytes_on_each_system(self):
        settings.set(setup_browser.PROGRAM, os.path.join(os.sep, "bin", system.FIREFOX_COMMANDS[0]))
        page = Page({"held": [["cv.pdf", 6]]})
        self.assertEqual(self.run_main("upload", "#cv", self.file("cv.pdf"), tool=page)[0], 0)
        self.assertEqual(page.words(), [["eval", "--stdin"]])

    def test_a_mark_takes_the_focus_away_first_so_that_no_other_field_gets_the_file(self):
        page = Page(True, {"held": [["cv.pdf", 6]]})
        self.assertEqual(self.run_main("upload", "@e3", self.file("cv.pdf"), tool=page)[0], 0)
        self.assertEqual(page.words(), [["eval", "--stdin"], ["focus", "@e3"], ["eval", "--stdin"]])
        self.assertIn("blur", page.scripts[0])
        self.assertIsNone(self.given(page.scripts[1])[0])

    def test_a_mark_as_the_tree_of_the_page_shows_it_is_a_mark_too(self):
        # `read` shows [ref=e3]. With no "@" it is no selector of the page: an agent would give up the upload
        for field in ("e3", "ref=e3"):
            page = Page(True, {"held": [["cv.pdf", 6]]})
            self.assertEqual(self.run_main("upload", field, self.file("cv.pdf"), tool=page)[0], 0, field)
            self.assertEqual(page.words(), [["eval", "--stdin"], ["focus", "@e3"], ["eval", "--stdin"]])

    def frames(self, page):
        """The frames that the tool went into, by their marks."""
        return [words[1].split('"')[1] if '"' in words[1] else words[1] for words in page.words() if words[0] == "frame"]

    def test_a_field_in_a_frame_of_a_frame_and_back_to_the_main_page(self):
        page = Page(True, {"frames": ["a"]}, {"frames": ["b"]}, {"held": [["cv.pdf", 6]]})
        self.assertEqual(self.run_main("upload", "@e3", self.file("cv.pdf"), tool=page)[0], 0)
        self.assertEqual(self.frames(page), ["a", "main", "a", "b", "main"])
        self.assertEqual(page.words()[-1], ["frame", "main"])
        tokens = [self.given(script)[2] for script in page.scripts[1:]]
        self.assertEqual(len(set(tokens)), 3)  # an old mark never names another frame

    def test_a_hidden_field_in_a_frame_is_found_by_its_selector_also_when_another_frame_went_away(self):
        none = {"error": "no field", "frames": []}

        class Page2(Page):
            def __call__(self, command, **options):
                if '"gone"' in command[-1]:
                    self.calls.append(command)
                    return subprocess.CompletedProcess(command, 1, "", "✗ Element not found\n")
                return super().__call__(command, **options)
        page = Page2({"error": "no field", "frames": ["gone", "a", "b"]}, none, {"held": [["cv.pdf", 6]]})
        code, _, err = self.run_main("upload", "#cv", self.file("cv.pdf"), tool=page)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.frames(page), ["gone", "main", "a", "main", "b", "main"])
        page = Page({"error": "no field", "frames": ["a"]}, none)
        code, _, err = self.run_main("upload", "#cv", self.file("cv.pdf"), tool=page)
        self.assertEqual((code, page.words()[-1]), (1, ["frame", "main"]))
        self.assertIn("no field", err)

    def test_the_tool_is_back_in_the_main_page_after_a_failure_in_a_frame(self):
        page = Page(True, {"frames": ["a"]}, {"error": "the field is no file field"})
        code, out, err = self.run_main("upload", "@e3", self.file("cv.pdf"), tool=page)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no file field", err)
        self.assertEqual(page.words()[-1], ["frame", "main"])
        page = Page(True, {"frames": ["a"]}, fails=("frame",))  # the frame went away
        code, out, err = self.run_main("upload", "@e3", self.file("cv.pdf"), tool=page)
        self.assertEqual((code, page.words()[-1]), (1, ["frame", "main"]))
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_frames_with_no_end_stop_and_the_tool_goes_back(self):
        page = Page(True, *[{"error": "too many frames", "frames": ["a"]}] * (form_port.DEPTH + 1))
        code, _, err = self.run_main("upload", "@e3", self.file("cv.pdf"), tool=page)
        self.assertEqual((code, page.words()[-1]), (1, ["frame", "main"]), err)
        self.assertIn("too many frames", err)

    @unittest.skipUnless(shutil.which("node"), "the check of a script needs Node.js")
    def test_each_script_can_be_read_as_a_script(self):
        # What the scripts do in a page needs a real browser: no test starts one.
        for script in (form_port.BLUR, form_port.SET + 'null, [], "x")'):
            done = subprocess.run(["node", "--check", "-"], input=script, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_first_error_is_named_when_the_way_back_fails_too(self):
        class Gone(Page):
            def __call__(self, command, **options):
                if command[3:] == ["frame", "main"]:
                    return subprocess.CompletedProcess(command, 1, "", "✗ the way back failed\n")
                return super().__call__(command, **options)
        err = self.run_main("upload", "@e3", self.file("cv.pdf"), tool=Gone(True, {"frames": ["a"]}, fails=("frame",)))[2]
        self.assertIn("Element not found", err)

    def test_a_tool_or_a_file_that_the_system_refuses_is_one_line(self):
        def refused(command, *_, **options):
            raise PermissionError(command[0])
        path = self.file("cv.pdf")
        code, out, err = self.run_main("upload", "#cv", path, tool=refused)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("cannot be started (PermissionError)", err)
        with mock.patch.object(form_port, "open", refused, create=True):
            self.assertIn("cannot be read (PermissionError)", self.run_main("upload", "#cv", path)[2])

    def test_several_files_and_a_name_with_signs_of_a_script(self):
        names = ['Zeugnis "Ä".png', "it's ${`<script>\\.docx", "Foto.JPG", "x.unknown"]
        page = Page({"held": [[name, 6] for name in names]})
        code, _, err = self.run_main("upload", "#many", *map(self.file, names), tool=page)
        self.assertEqual(code, 0, err)
        files = self.given(page.scripts[0])[1]
        self.assertEqual([one["name"] for one in files], names)
        self.assertEqual([one["type"] for one in files], [
            "image/png", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "image/jpeg", ""])

    def test_exit_0_only_when_the_field_holds_the_names_and_the_sizes(self):
        for held, words in (([], "emptied the field"), ([["cv.pdf", 5]], "does not hold"), ([["other.pdf", 6]], "does not hold")):
            code, out, err = self.run_main("upload", "#cv", self.file("cv.pdf"), tool=Page({"held": held}))
            self.assertEqual((code, out), (1, ""))
            self.assertIn(words, err)

    def test_an_answer_that_cannot_be_read_is_one_line(self):
        for answer in (None, "text", {}):
            code, _, err = self.run_main("upload", "#cv", self.file("cv.pdf"), tool=Page(answer))
            self.assertEqual((code, len(err.strip().splitlines())), (1, 1), err)


class TextTest(unittest.TestCase):
    def text(self, *path):
        with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
            return f.read()

    def test_application_command_names_each_command_of_the_port_way_and_the_order_of_the_ways(self):
        text = self.text(".claude", "commands", "apply.md")
        step = text[text.index("## Step 6"):text.index("## Step 7B")]
        self.assertIn('the browser extension when it answers, then the port of the form browser, then "forms by hand"', step)
        way = step[step.index("**With the port way**"):step.index("**With `test`")]
        for name in form_port.COMMANDS:
            self.assertIn(f"`python3 scripts/form_port.py {name}", way, name)
        # This way names only tools of the system: no tool of one agent program, and no way around a rule.
        self.assertNotIn("mcp", way.lower())
        self.assertIn("no other client name, no changed network path and no way around a puzzle", way)

    def test_an_agent_with_no_extension_goes_to_the_port_way_and_looks_for_no_device_id(self):
        text = self.text(".claude", "commands", "apply.md")
        step = text[text.index("## Step 6"):text.index("## Step 7A")]
        none = next(line for line in step.splitlines() if line.startswith("**With no browser tools of an extension:**"))
        self.assertLess(step.index(none), step.index("python3 scripts/settings.py get computer.device_id"))
        for words in ("Look for no device ID", "`scripts/form_browser.sh`", "`python3 scripts/form_port.py tabs`", "step 7A", "step 7B",
                      "`own browser`", "`/setup browser`", "do not name an extension"):
            self.assertIn(words, none)
        submit = self.text(".claude", "commands", "apply-submit.md")
        self.assertIn("or when you have no browser tools of an extension", submit)
        # "own browser" has no port: the tool refuses, and the card is left out with that line.
        self.assertIn("When `python3 scripts/form_port.py tabs` ends with exit 1, leave each card out and say its line", submit)

    def test_setup_tests_the_port_way_before_it_records_forms_by_hand(self):
        text = self.text(".claude", "setup-text.md")
        step = text[text.index("## /setup accounts"):text.index("## /setup forms")]
        self.assertLess(step.index("python3 scripts/form_port.py test"), step.index("python3 scripts/setup_browser.py by-hand"))

    def test_docs_say_which_ways_exist_and_how_to_change_the_way(self):
        text = self.text("docs", "install.md")
        for words in ("`own browser`", "`browser`", "`port`", "`by hand`", "python3 scripts/form_port.py test", "/setup browser"):
            self.assertIn(words, text)
        # The extension is one way for one agent program, and no text promises more for it than its maker does.
        for words in ("The extension is one way, for one agent program", "The help page of its maker names the browser that it supports",
                      "With another agent program, setup asks nothing about an extension"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
