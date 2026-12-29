#!/usr/bin/env python3
"""The port way to fill a form: the form browser is driven through its debugging port.

It is for a session with no browser extension: each agent program with a shell can run it. The order
of the ways is: the extension when it answers, then this tool, then "forms by hand".

  python3 scripts/form_port.py tabs                  the open tabs, each with its ID
  python3 scripts/form_port.py open URL              open the address in a new tab, and work in that tab
  python3 scripts/form_port.py tab ID                work in another tab of the list
  python3 scripts/form_port.py read                  the page as a tree: each field, box and button with a
                                                     mark (@e1, @e2, ...). FIELD below is such a mark, or
                                                     a CSS selector. Read again after the page changed
  python3 scripts/form_port.py fill FIELD TEXT       empty the field and write the text
  python3 scripts/form_port.py select FIELD VALUE    choose one option of a list
  python3 scripts/form_port.py check FIELD           tick a box
  python3 scripts/form_port.py upload FIELD FILE...  give files to a file field. Each FILE is the full path
                                                     of a file of the personal folder
  python3 scripts/form_port.py value FIELD           the value that the field holds now: compare it
  python3 scripts/form_port.py click FIELD           press a button or a link
  python3 scripts/form_port.py test                  setup: fill one field of the local test form through
                                                     the port, read it back, submit nothing. Exit 0: the
                                                     way works, and computer.forms is saved as "port"

Each command is one command of the command-line browser tool of the system (computer.tools.agent-browser,
or its plain name), on the saved port of the form browser and on no other port.
It runs in a session of its own, so the tab of a form stays its tab while a search agent uses the same tool.
The tool gets no other option from this file and none from an argument: no stealth mode, no other client
name, no proxy, no cookie file. It solves no puzzle that tests for a person: that is a step of the user.
The browser that the user uses ("own browser") has no port: this way needs the form browser with a
profile of its own, which scripts/form_browser.sh starts.

Exit: 0 done. 1 the browser or the tool gave no answer or failed, with one line. 2 the call is wrong.
Test: python3 scripts/test_form_port.py
"""
import os
import subprocess
import sys
import threading

sys.dont_write_bytecode = True
import apply_form  # noqa: E402
import settings  # noqa: E402
import setup_browser  # noqa: E402
import system  # noqa: E402

TOOL = "agent-browser"
SESSION = "AGENT_BROWSER_SESSION"  # the value of the environment that names the session of the tool
WAY = setup_browser.PORT_WAY
# The name of a command: the words of the tool, and the count of its arguments (None: a field and one file or more).
COMMANDS = {
    "tabs": (("tab", "list"), 0), "open": (("open",), 1), "tab": (("tab",), 1), "read": (("snapshot",), 0),
    "fill": (("fill",), 2), "select": (("select",), 2), "check": (("check",), 1), "value": (("get", "value"), 1),
    "upload": (("upload",), None), "click": (("click",), 1),
}
TEST_FIELD, TEST_TEXT = "input[name=name]", "port test"


class PortError(Exception):
    """A problem that stops a command. Its text holds no value of the user."""


def _file(path):
    """The path of one file to upload, as the form browser reads it. Only a file of the personal folder."""
    path = settings.given(path)
    real, my = os.path.realpath(path), os.path.realpath(settings.path("my"))
    if not os.path.isabs(path) or not real.startswith(my + os.sep) or not os.path.isfile(real):
        raise PortError("not the full path of a file of the personal folder: nothing is uploaded")
    if system.is_windows(setup_browser.value(setup_browser.PROGRAM) or ""):  # a browser of Windows reads a Windows path
        return subprocess.run(["wslpath", "-w", path], capture_output=True, text=True, timeout=10,
                              stdin=subprocess.DEVNULL).stdout.strip() or path
    return path


def command(words, args, run=subprocess.run, port=setup_browser.port):
    """Run one command of the tool on the port of the form browser. Its output."""
    tool = setup_browser.value(f"computer.tools.{TOOL}") or TOOL
    try:
        number = str(port())
        # A session of its own: the tab of the form stays the tab of the tool while a search agent uses the same tool.
        done = run([tool, "--cdp", number, *words, *args], capture_output=True, text=True, timeout=120,
                   stdin=subprocess.DEVNULL, env={**os.environ, SESSION: f"form-browser-{number}"})
    except FileNotFoundError:
        raise PortError(f"the tool {TOOL} is not installed: /setup computer installs it") from None
    except subprocess.TimeoutExpired:
        raise PortError("the browser tool gave no answer in 120 s") from None
    if done.returncode:
        lines = (done.stderr or done.stdout).strip().splitlines()
        raise PortError("the browser tool failed: " + (lines[-1] if lines else "no line"))
    return done.stdout


def test(run=subprocess.run, port=setup_browser.port):
    """Setup: prove the way on the local test form, and save it. The lines for the screen."""
    made = apply_form.server()
    threading.Thread(target=made.serve_forever, daemon=True).start()
    try:
        # The name localhost, so that a browser of Windows reaches a page of WSL.
        command(("tab", "new"), [], run, port)
        try:
            command(("open",), [f"http://localhost:{made.server_address[1]}/"], run, port)
            command(("fill",), [TEST_FIELD, TEST_TEXT], run, port)
            held = command(("get", "value"), [TEST_FIELD], run, port).strip()
        finally:
            command(("tab", "close"), [], run, port)
    finally:
        made.shutdown()
        made.server_close()
    if held != TEST_TEXT or made.submissions:
        raise PortError("the field of the test form does not hold the text that was written")
    settings.set(setup_browser.FORMS, WAY)
    return [f"saved: {setup_browser.FORMS}",
            "The agent fills the forms through the port of the job browser: this way needs no browser extension. "
            "One field of a page of this computer was filled and read back. Nothing was submitted."]


def main(args, run=subprocess.run, port=setup_browser.port):
    name, rest = (args[0], args[1:]) if args else ("", [])
    words, count = COMMANDS.get(name, ((), -1))
    texts = rest[1:] if name == "fill" else []  # the text of a field can start with one minus sign
    plain = rest[:len(rest) - len(texts)]  # an empty text empties a field; each other argument holds a value
    wrong = not all(plain) or any(arg.startswith("-") for arg in plain) or any(arg.startswith("--") for arg in texts)
    try:
        if name == "test" and not rest:
            print("\n".join(test(run, port)))
        elif not wrong and (len(rest) == count or count is None and len(rest) > 1):
            # The test of setup asks the port itself. Each other command follows the saved choice of the user.
            if setup_browser.value(setup_browser.FORMS) == setup_browser.OWN:
                raise PortError("the browser that you use has no port: this way needs the job browser with a profile "
                                "of its own (/setup browser)")
            files = [_file(path) for path in rest[1:]] if name == "upload" else rest[1:]
            if name == "open":  # a new tab first: the address never replaces a page that the user reads
                command(("tab", "new"), [], run, port)
            print(command(words, rest[:1] + files, run, port), end="")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (PortError, setup_browser.BrowserError, settings.SettingsError) as error:
        fallback = ' Run: python3 scripts/setup_browser.py by-hand. It records "forms by hand".' if name == "test" else ""
        print(f"form_port: {error}.{fallback}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
