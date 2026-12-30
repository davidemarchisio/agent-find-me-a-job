#!/usr/bin/env python3
"""The job browser part of the accounts step of setup: the form browser, its port and its device ID.

The job browser is the form browser: the browser in which the form of an application is filled.

  setup_browser.py defaults          print the four defaults of the accounts step. It asks nothing.
  setup_browser.py look              take the first supported browser that is installed, a profile of its
                                     own and a free port. Save them and show them. A saved value stays; a
                                     saved port that another program uses is replaced. The choice "own
                                     browser" ends.
  setup_browser.py list              each supported browser that is installed, with its number, and one line for
                                     an installed one that cannot do the work.
                                     Exit 1: there is none, and the line names the browsers to install.
                                     When the form browser is or will be Firefox, the last line says that
                                     setup goes the port way: no extension of an agent program works there
  setup_browser.py use NUMBER        change the form browser to that one of the list. It gets a profile
                                     of its own and a new port, and the saved device ID is removed.
  setup_browser.py marker            print the address of the marker tab. The form browser must answer:
                                     scripts/form_browser.sh starts it.
  setup_browser.py device ID MARKER  the browser with this device ID opened the marker tab. When the tab
                                     is in the form browser: save the ID, record that the agent fills the
                                     forms, and close the tab. Exit 1: the tab is not there, so this is
                                     another browser, and nothing is saved.
  setup_browser.py by-hand           record "forms by hand": the port way failed its test, and an extension
                                     gave no answer or is not there (scripts/form_port.py test)
  setup_browser.py own ID [SECONDS]  the form browser is the browser that the user uses, with its extension.
                                     The first line is the address of a page of this computer. The command
                                     waits (120 s, or SECONDS) until the browser with this device ID opens
                                     it: run it in the background, and open the address with the tools of
                                     the extension. Then the ID is saved, and "own browser" is recorded.
                                     No profile is made and no file of the profile of the user is read.
  setup_browser.py helper            one line: the login helper is on, off, or not asked
  setup_browser.py helper PROGRAM VAULT   turn the login helper on: save the command-line program of the
                                     password manager and the name of the vault with the logins of the portals
  setup_browser.py helper none       turn the login helper off: the user signs in to each portal
  setup_browser.py helper-test       prove one time that the helper types a login: it opens a page of this
                                     computer in the form browser, and the helper makes the test item in the
                                     vault and types its login there. One line. Exit 1: the line names the
                                     one step that repairs it. No password is printed, asked or saved.
  setup_browser.py switches [mail]   the screen "Sending and submitting": only the switches that do something in
                                     this setup now, and that the user did not answer. With the word mail:
                                     the session has a mail connection that sends an email. The last line
                                     names the field of each switch, for the session and not for the user.

The marker tab: the extension of the agent program opens the marker address in one browser. The form
browser lists its tabs on its own port. The browser whose tab is in that list is the form browser.
The marker address is a page of the port of the form browser on this computer: no request leaves it.

Exit 1: a value is missing, the browser does not answer, or the marker tab is not there. Exit 2: the call is wrong.
Test: python3 scripts/test_setup_browser.py
"""
import http.server
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
import settings  # noqa: E402
import setup_state  # noqa: E402
import system  # noqa: E402

PROGRAM, PROFILE, PORT = (system.KEYS[name] for name in ("form_program", "form_profile", "form_port"))
DEVICE, FORMS = "computer.device_id", "computer.forms"
BROWSER, BY_HAND, OWN, PORT_WAY = settings.FORMS
NO_EXTENSION = ("for you, not for the screen: this browser works through its port only. Load python3 scripts/setup_state.py text accounts 2, "
                "go on there, and say nothing about an extension")
HOST = "127.0.0.1"
MARKER = "marker="  # the marker address ends with this word and one random value
NO_MARKER = ("the job browser is Firefox: no extension of an agent program works there, so it needs no marker tab and no device ID. "
             "Test the port way: python3 scripts/form_port.py test")
BY_HAND_TEXT = ("recorded: forms by hand. The application command prepares the answers and the files, "
                "and you fill the form. /setup browser tries again.")
NO_BROWSER = (f"{system.NO_BROWSER}, then type /setup browser. "
              "Until then I prepare the answers and the files, and you fill each form yourself")
# The login helper (scripts/fill_login.js) is on when both values are saved. "none" is the answer of a user who wants none.
MANAGER, VAULT, NONE = "computer.tools.password_manager", "computer.tools.password_vault", "none"
HELPER = os.path.join(settings.ROOT, "scripts", "fill_login.js")
TEST_ITEM = "agent-find-me-a-job test login"  # the item that the test makes in the vault, one time
TEST_PAGE = (b'<!doctype html><title>Test page</title><form method="post" action="/"><input type="email" name="email">'
             b'<input type="password" name="p1"><input type="password" name="p2">'
             b'<button type="submit">Create account</button></form>')
# The screen "Sending and submitting": what each switch does.
SWITCHES = {
    "profile.apply.submit": "Submit: I fill the form of the employer and submit it. Off: I stop before the last button, and you submit.",
    "profile.apply.consent": "Consent: I tick a required box of the data and privacy policy of the employer. Off: I tick none. "
                             "I never tick a box that the form does not require.",
    "profile.apply.accounts": "New accounts: with the login helper and your password manager, I make a new account on a portal that "
                              "needs one. Off: I ask you before each new account.",
    "profile.email.send": "Email: when an ad asks for the documents by email, I send that email with your mail connection. "
                          "Off: I prepare it, and you send it.",
}
# The one step that repairs a failed test, for each code of the helper.
REPAIRS = {
    "no-playwright": "Install the package of the helper after the yes of the user: npm install --no-save playwright",
    "pass-login": "The user writes the access token of the agent into the file pass-token of the folder {secrets}",
    "pass-item": "Check the name of the vault and the rights of the token in the password manager",
    "pass-create": "Check the name of the vault and the rights of the token in the password manager",
    "no-browser": "Start the job browser: scripts/form_browser.sh",
    "old-node": "The user installs Node.js 22 or newer: the helper needs it for Firefox",
    "browser-busy": "Close the window of the job browser, and start it again: scripts/form_browser.sh",
}


class BrowserError(Exception):
    """A problem that stops a command. Its text holds no value of the user."""


def value(key):
    """A value of the settings, or None when it is not there."""
    try:
        return settings.get(key)
    except settings.SettingsError as error:
        if str(error).startswith("missing"):
            return None
        raise


LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # a page of this computer goes through no proxy


def windows_ask(address, method="GET"):
    """The text of a page, asked on Windows. None: no answer.

    A browser of Windows listens on the loopback of Windows. WSL reaches it only in some network modes,
    so the request program of Windows asks in its place.
    """
    try:
        done = subprocess.run(["curl.exe", "-s", "-X", method, "--max-time", "3", address], capture_output=True,
                              text=True, timeout=10, stdin=subprocess.DEVNULL, cwd=os.sep)
    except (OSError, subprocess.SubprocessError):
        return None
    return None if done.returncode else done.stdout


def ask(port, page, windows_ask=windows_ask, method="GET"):
    """The answer of the browser at this port to one page of its own, as JSON or text. None: no answer."""
    firefox = page == system.FIREFOX_PAGE
    address = f"http://{HOST}:{port}/{'' if firefox else 'json/'}{page}"
    try:
        with LOCAL.open(urllib.request.Request(address, method=method), timeout=3) as reply:
            text = reply.read().decode("utf-8", "replace")
    except (OSError, urllib.error.URLError, ValueError) as error:
        if firefox and isinstance(error, urllib.error.HTTPError):  # it answers this page with an error, and its words are the sign
            return error.read().decode("utf-8", "replace")
        ask_windows = windows_ask if method == "GET" else lambda address: windows_ask(address, method)
        text = ask_windows(address) if system.is_windows(value(PROGRAM) or "") else None
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return text


def is_firefox():
    """True when the form browser is Firefox: it has no extension, no list of tabs and no version page on its port."""
    return system.is_firefox(value(PROGRAM) or "")


def answers(port, ask=ask):
    """True when a browser answers at this port: another program that listens there is not one."""
    if is_firefox():
        return system.FIREFOX_SIGN in str(ask(port, system.FIREFOX_PAGE))
    return isinstance(ask(port, "version"), dict)


def port_is_free(port):
    """True when no program of this system listens on the port."""
    with socket.socket() as probe:
        try:
            probe.bind((HOST, port))
        except OSError:
            return False
    return True


def defaults():
    """The four defaults of the step, as lines for the screen. The first three come from the settings as they are."""
    storage = settings.get("computer.tracker.storage")
    # the login helper needs both values (scripts/fill_login.js): with one of them it is off
    helper = {key: value("computer.tools." + key) for key in ("password_manager", "password_vault")}
    missing = [key for key in helper if not helper[key]]
    half = len(missing) == 1 and helper_state() != "off"  # "none" is an answer, not a missing value
    portals = ("the login helper types the login" if not missing else "you sign in yourself, in the job browser"
               + (f" (the login helper is off: computer.tools.{missing[0]} is not set)" if half else ""))
    send = value("profile.email.send") != "off"  # with no value, the email of an application is sent
    return [
        f"the tracker: {'a local CSV file' if storage == 'csv' else storage}",
        "the portals: " + portals,
        "the emails: " + ("sent with your mail connection. With no mail connection I prepare each email, and you send it" if send else "prepared and not sent"),
        "the timer: " + ("this step offers the scheduled tracker update, and it is on after your ok"
                         if setup_state.tested("tracker-timer") else
                         "the scheduled tracker update is not a part of setup yet. /setup timer turns it on"),
    ]


def switches(mail=False):
    """The lines of the screen of the switches: one that does nothing in this setup, or that has an answer, is left out."""
    fills = value(FORMS) in (BROWSER, OWN, PORT_WAY)
    works = {"profile.apply.submit": fills, "profile.apply.consent": fills,
             "profile.apply.accounts": fills and helper_state() == "on", "profile.email.send": mail}
    shown = [key for key, does in works.items() if does and value(key) is None]
    if not shown:
        return ["no switch does something now, or each one has its answer: show no screen and ask nothing"]
    return ["I make an application with no question at each step. This is on, and you can switch it off:",
            *(f"{number}. {SWITCHES[key]}" for number, key in enumerate(shown, 1)),
            *(["I solve no captcha: that stays your step. I never read, type or copy a password."] if fills else []),
            ("Keep this on?" if len(shown) == 1 else "Keep all of them on?") + " (ok / change / later)",
            "for you, not for the screen: " + ", ".join(f"{number} = {key}" for number, key in enumerate(shown, 1))]


def look(find=system.find, save=system.save, ask=ask, port_is_free=port_is_free, form_port=system.form_port):
    """Find and save the form browser. The lines for the screen."""
    found = find()
    save(found)
    program, port = value(PROGRAM), value(PORT)
    if not program:
        raise BrowserError(". ".join([NO_BROWSER, *refused()]))
    if port is None or value(PROFILE) is None:
        raise BrowserError("the system named no port or no place for the profile")
    if value(FORMS) == OWN:  # the user takes a job browser now: with the old choice, form_browser.sh starts nothing
        for key in (DEVICE, FORMS):
            settings.clear(key)
    state = "it answers on its port"
    if not answers(port, ask):
        state = "not started"
        # A port of Windows cannot be tested from WSL: Windows named it, and it stays.
        if not system.is_windows(program) and not port_is_free(port):
            port = form_port(program, value(system.KEYS["first"]))  # for the saved program, not for the found one
            if port is None:
                raise BrowserError("the system named no free port")
            settings.set(PORT, str(port))
            state = "not started; the saved port was in use, a new one is saved"
    return [f"job browser: {program}", f"port: {port}", f"profile: {value(PROFILE)}", f"state: {state}"]


def installed(kind=None):
    return list(system.browsers(system.system() if kind is None else kind))


def refused():
    return system.refused(system.system())


def port_only(programs):
    """The line for the agent when the form browser is Firefox, or will be: setup asks no question about an extension."""
    saved = value(PROGRAM)
    chosen = saved if saved in programs else (programs or [""])[0]  # a saved one that is not installed now does not count
    return [NO_EXTENSION] if system.is_firefox(chosen) else []


def use(number, programs, profiles=system.profiles, form_port=system.form_port):
    """Change the form browser to one of the list. The lines for the screen."""
    if not 1 <= number <= len(programs):
        raise BrowserError(f"the list has no browser with this number: it has {len(programs)}")
    program = programs[number - 1]
    if program == value(PROGRAM):
        return ["no change: this is the job browser already"]
    folder = profiles(program)
    port = form_port(program, value(system.KEYS["first"]))
    if folder is None or port is None:
        raise BrowserError("the system named no port or no place for the profile")
    # A profile of one browser is not a profile of another: each program gets its own folder.
    name = os.path.splitext(os.path.basename(program))[0].lower().replace(" ", "-")
    settings.set(PROGRAM, program)
    settings.set(PROFILE, os.path.join(folder, f"{system.FORM_PROFILE}-{name}"))
    settings.set(PORT, str(port))
    for key in (DEVICE, FORMS):  # the new profile is empty: nothing of the old one was proven in it
        settings.clear(key)
    return [f"job browser: {program}", f"port: {port}",
            "This job browser has a new, empty profile: sign in there again. The steps after this one start again.",
            *port_only(programs)]


def port():
    """The saved port of the form browser, when the browser answers there."""
    saved = value(PORT)
    if saved is None:
        raise BrowserError("no port is saved: run first: python3 scripts/setup_browser.py look")
    if not answers(saved):
        raise BrowserError("the job browser does not answer on its port: start it with scripts/form_browser.sh")
    return saved


def marker(token=None):
    """The address of the marker tab."""
    if is_firefox():
        raise BrowserError(NO_MARKER)
    return f"http://{HOST}:{port()}/json/version?{MARKER}{token or secrets.token_hex(8)}"


def device(found, address):
    """Save the device ID when the marker tab is in the form browser. The lines for the screen."""
    if is_firefox():
        raise BrowserError(NO_MARKER)
    token = address.rpartition(MARKER)[2] if MARKER in address else ""
    if not found or any(sign.isspace() for sign in found) or not token.isalnum():
        raise BrowserError("give the device ID and the marker address, as they were printed")
    saved = port()
    tabs = ask(saved, "list")
    tabs = [tab for tab in tabs if isinstance(tab, dict)] if isinstance(tabs, list) else []
    mine = [tab for tab in tabs if MARKER + token in str(tab.get("url", ""))]
    if not mine:
        raise BrowserError("the marker tab is not in the job browser: this device ID is of another browser. "
                           "Nothing is saved")
    settings.set(DEVICE, found)
    settings.set(FORMS, BROWSER)
    for tab in mine:
        ask(saved, f"close/{tab.get('id')}")
    return [f"saved: {DEVICE}, {FORMS}", "The extension answers in the job browser: the agent fills the forms there."]


class _OwnPage(http.server.BaseHTTPRequestHandler):
    """The page that the browser of the user opens: the server sees that the marker came."""

    def do_GET(self):  # noqa: N802 - the name is the interface
        self.server.seen = self.server.seen or self.path.endswith(self.server.marker)
        body = b"<!doctype html><title>Setup</title><p>The extension answers. You can close this tab.</p>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def own(found, wait=120, say=print):
    """The form browser is the browser that the user uses, with its extension. The lines for the screen.

    The command says the address of a page of this computer and waits. The agent opens that address with the
    tools of the extension in the browser with this device ID. When the page was opened, the extension
    answers: the device ID is saved. No profile is made, nothing is installed, and no file of the profile
    of the user is read.
    """
    if not found or any(sign.isspace() for sign in found):
        raise BrowserError("give the device ID of the connected browser, as the extension printed it")
    server = http.server.HTTPServer((HOST, 0), _OwnPage)
    server.marker, server.seen, server.timeout = MARKER + secrets.token_hex(8), False, 1
    try:
        # The name localhost, so that a browser of Windows reaches a page of WSL.
        say(f"http://localhost:{server.server_address[1]}/?{server.marker}")
        end = time.monotonic() + wait
        while not server.seen and time.monotonic() < end:
            server.handle_request()
    finally:
        server.server_close()
    if not server.seen:
        raise BrowserError(f"no browser opened the page in {wait} s: the extension gave no answer. Nothing is saved")
    settings.set(DEVICE, found)
    settings.set(FORMS, OWN)
    return [f"saved: {DEVICE}, {FORMS}",
            "The extension answers in your own browser: the agent fills the forms there. Nothing was installed.",
            "Your logins in that browser stay yours. No script reads a cookie or a password of it, and no reader "
            "of a job source uses it.",
            "The login helper needs a browser with a port of its own: it does not work in your own browser."]


def helper_state():
    """on: both values are saved. off: the user answered "none". Else: not asked."""
    manager, vault = value(MANAGER), value(VAULT)
    return "off" if manager == NONE else "on" if manager and vault else "not asked"


def helper(program=None, vault=None, which=shutil.which):
    """The state of the login helper, or the save of the answer of the user. The lines for the screen."""
    if program is None:
        return [f"the login helper: {helper_state()}"]
    if program == NONE and vault is None:
        settings.set(MANAGER, NONE)
        settings.clear(VAULT)
        return ["the login helper: off. You sign in to each portal yourself, in the job browser, and a new account "
                "on a portal is a step of yours.",
                "To turn it on at a later time, type /setup helper"]
    if not vault or not vault.strip() or not (which(program) or os.path.isfile(program)):
        raise BrowserError("the program of the password manager is not found on this computer: the user installs it, "
                           "or gives its full path. Nothing is saved")
    settings.set(MANAGER, program)
    settings.set(VAULT, vault)
    return [f"saved: {MANAGER}, {VAULT}", "the login helper: on",
            f"The user writes the access token of the agent into the file pass-token of the folder {settings.path('secrets')}, "
            "never into the chat. Only the user can read that file.",
            "Then prove it one time: python3 scripts/setup_browser.py helper-test"]


class _TestPage(http.server.BaseHTTPRequestHandler):
    """The page of the test: a sign-up form. The server keeps only whether a password came, never the password."""

    def reply(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 - the name is the interface
        self.reply(TEST_PAGE)

    def do_POST(self):  # noqa: N802
        sent = urllib.parse.parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace"))
        self.server.typed = bool(sent.get("p1")) and sent.get("p1") == sent.get("p2")
        self.reply(b"<!doctype html><title>Done</title><h1>Welcome</h1>")

    def log_message(self, *args):
        pass


def _open_test_page(saved, address):
    """Open the page of the test in a new tab of the form browser."""
    if not is_firefox():
        ask(saved, "new?" + address, method="PUT")
        return
    import form_port  # it imports this module: only here, and only for the browser with no list of tabs
    try:
        form_port.command(("tab", "new"), [])
        form_port.command(("open",), [address])
    except form_port.PortError as error:
        raise BrowserError(f"the login helper: the test failed. The page of the test does not open: {error}") from None


def _close_test_page(saved, address):
    """Close the tab of the test, and no other tab."""
    if is_firefox():
        import form_port
        try:  # the helper leaves its tab in front, and the tool takes the tab in front
            if form_port.command(("get", "url"), []).strip().startswith(address):
                form_port.command(("tab", "close"), [])
        except form_port.PortError:
            pass  # the tab stays open: it is a page of this computer
        return
    tabs = ask(saved, "list")
    for tab in tabs if isinstance(tabs, list) else []:
        if isinstance(tab, dict) and str(tab.get("url", "")).startswith(address):
            ask(saved, f"close/{tab.get('id')}")


def helper_test(run=subprocess.run, which=shutil.which):
    """Prove that the helper types a login into a page of this computer. The one line for the screen."""
    if helper_state() != "on":
        raise BrowserError("the login helper is not on: run first: python3 scripts/setup_browser.py helper PROGRAM VAULT")
    if value(FORMS) == OWN:
        raise BrowserError("the login helper needs a job browser with a port of its own: it does not work in your own "
                           "browser, where you are signed in already. /setup browser changes the browser")
    saved = port()
    if not which("node"):
        raise BrowserError("the login helper: the test failed. Node.js is not installed: the user installs it")
    server = http.server.ThreadingHTTPServer((HOST, 0), _TestPage)
    server.typed = False
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    # The name localhost, so that a browser of Windows reaches a page of WSL.
    address = f"http://localhost:{server.server_address[1]}/"
    command = ["node", HELPER, "--create", TEST_ITEM, "--url", address, "--email", "test@localhost"]
    if value("profile.apply.accounts") == "off":  # the test page is a page of this computer, and the user asked for the test
        command += ["--yes", "localhost"]
    try:
        _open_test_page(saved, address)
        try:
            said = run(command, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            said = "failed: error"
    finally:
        _close_test_page(saved, address)
        server.shutdown()
        server.server_close()
        thread.join()
    if said == "ok" and server.typed:
        return ["the login helper: tested. It typed a login of the password manager into a page of this computer."]
    code = "the page got no password" if said == "ok" else said.removeprefix("failed: ") or "no answer"
    repair = REPAIRS.get(code.split(" ")[0], "The head of scripts/fill_login.js explains the code").format(
        secrets=settings.path("secrets"))
    raise BrowserError(f"the login helper: the test failed ({code}). {repair}. Then run the test again")


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "helper" and len(rest) in (0, 2) or command == "helper" and rest == [NONE]:
            lines = helper(*rest)
        elif command == "helper-test" and not rest:
            lines = helper_test()
        elif command == "own" and len(rest) in (1, 2) and rest[-1:] != [""] and (len(rest) == 1 or rest[1].isdigit()):
            lines = own(rest[0], *(int(n) for n in rest[1:]), say=lambda line: print(line, flush=True))
        elif command == "defaults" and not rest:
            lines = defaults()
        elif command == "switches" and rest in ([], ["mail"]):
            lines = switches(mail=bool(rest))
        elif command == "look" and not rest:
            lines = look()
        elif command == "list" and not rest:
            lines, others = [f"{number}. {program}" for number, program in enumerate(installed(), 1)], refused()
            if not lines:
                raise BrowserError(". ".join([NO_BROWSER, *others]))
            lines += [f"not in the list: {line}" for line in others] + port_only(installed())
        elif command == "use" and len(rest) == 1 and rest[0].isdigit():
            lines = use(int(rest[0]), installed())
        elif command == "marker" and not rest:
            lines = [marker()]
        elif command == "device" and len(rest) == 2:
            lines = device(*rest)
        elif command == "by-hand" and not rest:
            settings.set(FORMS, BY_HAND)
            lines = [BY_HAND_TEXT]
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (BrowserError, system.NotSupported, settings.SettingsError) as error:
        print(f"setup_browser: {error}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
