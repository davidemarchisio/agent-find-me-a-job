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
                                                     of a file of the personal folder. FIELD is the file field
                                                     itself: for a hidden one, the CSS selector of the input
  python3 scripts/form_port.py value FIELD           the value that the field holds now: compare it
  python3 scripts/form_port.py click FIELD           press a button or a link
  python3 scripts/form_port.py test                  setup: fill one field of the local test form through
                                                     the port, read it back, submit nothing. Exit 0: the
                                                     way works, and computer.forms is saved as "port"

Each command is one command of the command-line browser tool of the system (scripts/system.py, browser_tool), on the saved port of the form browser and on no other port.
A browser of Windows, driven from WSL, cannot read a path of WSL: there `upload` puts the bytes of each file into the
field with a script (SET), and it reads the names and the sizes back from the field.
It runs in a session of its own, so the tab of a form stays its tab while a search agent uses the same tool.
The tool gets no other option from this file and none from an argument: no stealth mode, no other client
name, no proxy, no cookie file. It solves no puzzle that tests for a person: that is a step of the user.
The browser that the user uses ("own browser") has no port: this way needs the form browser with a
profile of its own, which scripts/form_browser.sh starts.

Exit: 0 done. 1 the browser or the tool gave no answer or failed, with one line. 2 the call is wrong.
Test: python3 scripts/test_form_port.py
"""
import base64
import contextlib
import json
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import threading

sys.dont_write_bytecode = True
import apply_form  # noqa: E402
import settings  # noqa: E402
import setup_browser  # noqa: E402
import system  # noqa: E402

DEPTH = 10  # a field in more frames than this, one in the other, is not reached
WAY = setup_browser.PORT_WAY
# The name of a command: the words of the tool, and the count of its arguments (None: a field and one file or more).
COMMANDS = {
    "tabs": (("tab", "list"), 0), "open": (("open",), 1), "tab": (("tab",), 1), "read": (("snapshot",), 0),
    "fill": (("fill",), 2), "select": (("select",), 2), "check": (("check",), 1), "value": (("get", "value"), 1),
    "upload": (("upload",), None), "click": (("click",), 1),
}
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"  # not in the list of each Python
FRAME = "data-form-port"  # the mark of a frame that is searched for the field, new for each script
ARGUMENTS = "})("  # the values of a script come after this sign, as JSON: no text is joined into a script
# The element that has the focus, also below a shadow root.
ACTIVE = """let a = document.activeElement;
  while (a && a.shadowRoot && a.shadowRoot.activeElement) a = a.shadowRoot.activeElement;"""
# With no field: the element that has the focus. The field can be in a frame, also one of another site, that no script of
# this page reads: each frame to search gets a mark, and the same script runs in it again.
SET = """((field, files, mark) => {
  """ + ACTIVE + """
  const marked = all => all.map((e, i) => { e.setAttribute('""" + FRAME + """', mark + '-' + i); return mark + '-' + i; });
  if (field) {
    const below = root => [root, ...[...root.querySelectorAll('*')].filter(e => e.shadowRoot).flatMap(e => below(e.shadowRoot))];
    const roots = below(document);
    try { a = roots.map(root => root.querySelector(field)).find(Boolean); }
    catch { return {error: 'the field is no mark of `read` and no CSS selector'}; }
    if (!a) return {error: 'the page has no field with this CSS selector',
                    frames: marked(roots.flatMap(root => [...root.querySelectorAll('iframe, frame')]))};
  } else if (a && a.matches('iframe, frame')) return {error: 'the field is in too many frames, one in the other', frames: marked([a])};
  if (!a || !a.matches('input[type=file]')) return {error: 'the field is no file field: give the CSS selector of the input for the file'};
  if (a.disabled) return {error: 'the file field is switched off in the page'};
  if (files.length > 1 && !a.multiple) return {error: 'the field takes one file only'};
  const all = new DataTransfer();
  for (const f of files) all.items.add(new File([Uint8Array.from(atob(f.data), c => c.charCodeAt(0))], f.name, {type: f.type}));
  a.files = all.files;
  a.dispatchEvent(new Event('input', {bubbles: true, composed: true}));
  a.dispatchEvent(new Event('change', {bubbles: true}));
  return {held: [...a.files].map(f => [f.name, f.size])};
""" + ARGUMENTS
BLUR = "(() => {" + ACTIVE + " if (a && a.blur) a.blur(); return true; })()"
# Firefox takes one control program at a time. One that was killed gives nothing back, and Firefox then says these words.
HELD = "active WebDriver BiDi session"
TEST_FIELD, TEST_TEXT = "input[name=name]", "port test"


class PortError(Exception):
    """A problem that stops a command. Its text holds no value of the user."""


def _file(path):
    """The path of one file to upload. Only a file of the personal folder."""
    path = settings.given(path)
    real, my = os.path.realpath(path), os.path.realpath(settings.path("my"))
    if not os.path.isabs(path) or not real.startswith(my + os.sep) or not os.path.isfile(real):
        raise PortError("not the full path of a file of the personal folder: nothing is uploaded")
    return path


def command(words, args, run=subprocess.run, port=setup_browser.port, text=None):
    """Run one command of the tool on the port of the form browser, with text on its input. Its output."""
    try:
        tool = system.browser_tool()
        number = str(port())
        # A session of its own: the tab of the form stays the tab of the tool while a search agent uses the same tool.
        done = run([tool, "--cdp", number, *words, *args], capture_output=True, text=True, timeout=120,
                   **({"stdin": subprocess.DEVNULL} if text is None else {"input": text}), env={**os.environ, **system.tool_environment(f"form-browser-{number}")})
    except system.Lacking as error:
        raise PortError(str(error)) from None
    except subprocess.TimeoutExpired:
        raise PortError("the browser tool gave no answer in 120 s") from None
    except OSError as error:
        raise PortError(f"the browser tool cannot be started ({type(error).__name__})") from None
    if done.returncode:
        # The tool prints its notes on the same channel, before and after the line of the error.
        lines = (done.stderr or done.stdout).strip().splitlines() or ["no line"]
        said = next((line for line in lines if line.startswith("✗")), lines[-1])
        if any(HELD in line for line in lines):
            raise PortError("the job browser is held by another control program, or by one that was stopped in the middle. "
                            "Close the window of the job browser, then start it again: scripts/form_browser.sh")
        raise PortError("the browser tool failed: " + said.lstrip("✗ "))
    return done.stdout


def _script(text, run, port):
    """Run one script in the page, and give its answer."""
    try:
        return json.loads(command(("eval",), ["--stdin"], run, port, text))
    except ValueError:
        raise PortError("the browser tool gave an answer that cannot be read") from None


def put(field, paths, run=subprocess.run, port=setup_browser.port):
    """Put the bytes of the files into a file field, with no path. The line for the screen."""
    files, held = [], []
    for path in paths:
        name = os.path.basename(path)
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as error:
            raise PortError(f"a file cannot be read ({type(error).__name__}): nothing is uploaded") from None
        kind = DOCX if name.lower().endswith(".docx") else mimetypes.guess_type(name)[0] or ""
        files.append({"name": name, "type": kind, "data": base64.b64encode(data).decode()})
        held.append([name, len(data)])
    mark = field.startswith("@")
    if mark:  # a mark reaches a field in a frame. With no focus first, a field that takes none leaves the old one active
        _script(BLUR, run, port)
        command(("focus",), [field], run, port)
    answer, places, inside = {}, [[]], False  # a place: the frames from the main page to it. The main page comes first
    try:
        while places:
            place = places.pop(0)
            if inside:
                command(("frame",), ["main"], run, port)
            try:
                for frame in place:
                    inside = True
                    command(("frame",), [f'[{FRAME}="{frame}"]'], run, port)
            except PortError:
                if mark:
                    raise
                continue  # a frame that went away, for example of an advertisement: the field can be in another one
            values = ", ".join(json.dumps(value) for value in (None if mark else field, files, secrets.token_hex(8)))
            answer = _script(SET + values + ")", run, port)
            answer = answer if isinstance(answer, dict) else {}
            if "frames" not in answer:
                break
            if len(place) < DEPTH:
                places += [[*place, frame] for frame in answer["frames"]]
    except PortError:  # the first error is the one that counts
        if inside:
            with contextlib.suppress(PortError):
                command(("frame",), ["main"], run, port)
        raise
    if inside:
        command(("frame",), ["main"], run, port)
    if "error" in answer:
        raise PortError(answer["error"])
    if answer.get("held") == []:
        raise PortError("the page took the files and emptied the field: read the page before you upload again")
    if answer.get("held") != held:
        raise PortError("the field does not hold the files that were given")
    return "uploaded: " + ", ".join(f"{name} ({size} bytes)" for name, size in held)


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
            "The agent fills the forms through the port of the job browser. "
            "One field of a page of this computer was filled and read back. Nothing was submitted."]


def main(args, run=subprocess.run, port=setup_browser.port):
    name, rest = (args[0], args[1:]) if args else ("", [])
    if rest and re.fullmatch(r"(ref=)?e\d+", rest[0]):  # a mark as the tree of `read` shows it: [ref=e3]
        rest = ["@" + rest[0].removeprefix("ref="), *rest[1:]]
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
            # The bytes, and not the path: a browser of Windows reads no path of WSL, and Firefox takes a path only with the
            # values for tests, which scripts/system.py keeps off.
            program = setup_browser.value(setup_browser.PROGRAM) or ""
            if name == "upload" and (system.is_windows(program) or system.is_firefox(program)):
                print(put(rest[0], files, run, port))
                return 0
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
