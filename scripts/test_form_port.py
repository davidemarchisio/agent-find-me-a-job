#!/usr/bin/env python3
"""Tests of the port way to fill a form (scripts/form_port.py).

No test starts a browser and no test makes a request: a stand-in takes the place of the command-line
browser tool and keeps each command that it gets. Each test works in an empty personal folder.
Run: python3 scripts/test_form_port.py
"""
import contextlib
import io
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import form_port  # noqa: E402
import settings  # noqa: E402
import setup_browser  # noqa: E402
from test_job_flags import make_person  # noqa: E402

FORM = 20100  # a number that this test plants


class Tool:
    """The stand-in of the browser tool: it keeps each command, and it answers as a field that holds what was filled."""

    def __init__(self, code=0, holds=None):
        self.calls, self.code, self.holds = [], code, holds

    def __call__(self, command, **options):
        self.calls.append(command)
        self.session = options["env"][form_port.SESSION]
        words = command[3:]
        if words[:1] == ["fill"] and self.holds is None:
            self.filled = words[2]
        out = (self.holds if self.holds is not None else getattr(self, "filled", "")) if words[:2] == ["get", "value"] else "done"
        return subprocess.CompletedProcess(command, self.code, out + "\n", "a line of the tool\n" if self.code else "")


class FormPortTest(unittest.TestCase):
    def setUp(self):
        self.my = make_person(self)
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

    def test_each_command_is_one_command_of_the_tool_on_the_port_of_the_form_browser(self):
        self.assertEqual(self.words("tabs"), ["tab", "list"])
        self.assertEqual(self.tool.session, f"form-browser-{FORM}")  # not the session of a search agent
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

    def test_the_tool_is_the_saved_program_or_its_plain_name(self):
        self.words("tabs")
        self.assertEqual(self.tool.calls[0][0], form_port.TOOL)
        settings.set(f"computer.tools.{form_port.TOOL}", os.path.join(os.sep, "place", form_port.TOOL))
        self.words("tabs")
        self.assertEqual(self.tool.calls[0][0], os.path.join(os.sep, "place", form_port.TOOL))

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

    def test_no_tool_on_this_computer(self):
        def missing(command, **options):
            raise FileNotFoundError(command[0])
        code, _, err = self.run_main("tabs", tool=missing)
        self.assertEqual(code, 1)
        self.assertIn("not installed", err)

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

    def test_setup_tests_the_port_way_before_it_records_forms_by_hand(self):
        text = self.text(".claude", "setup-text.md")
        step = text[text.index("## /setup accounts"):text.index("## /setup forms")]
        self.assertLess(step.index("python3 scripts/form_port.py test"), step.index("python3 scripts/setup_browser.py by-hand"))

    def test_docs_say_which_ways_exist_and_how_to_change_the_way(self):
        text = self.text("docs", "install.md")
        for words in ("`own browser`", "`browser`", "`port`", "`by hand`", "python3 scripts/form_port.py test", "/setup browser"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
