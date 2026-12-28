#!/usr/bin/env python3
"""The job browser part of the accounts step of setup: the form browser, its port and its device ID.

The job browser is the form browser: the browser in which the form of an application is filled.

  setup_browser.py defaults          print the four defaults of the accounts step. It asks nothing.
  setup_browser.py look              take the first supported browser that is installed, a profile of its
                                     own and a free port. Save them and show them. A saved value stays; a
                                     saved port that another program uses is replaced.
  setup_browser.py list              each supported browser that is installed, with its number
  setup_browser.py use NUMBER        change the form browser to that one of the list. It gets a profile
                                     of its own and a new port, and the saved device ID is removed.
  setup_browser.py marker            print the address of the marker tab. The form browser must answer:
                                     scripts/form_browser.sh starts it.
  setup_browser.py device ID MARKER  the browser with this device ID opened the marker tab. When the tab
                                     is in the form browser: save the ID, record that the agent fills the
                                     forms, and close the tab. Exit 1: the tab is not there, so this is
                                     another browser, and nothing is saved.
  setup_browser.py by-hand           record "forms by hand": the extension gave no answer

The marker tab: the extension of the agent program opens the marker address in one browser. The form
browser lists its tabs on its own port. The browser whose tab is in that list is the form browser.
The marker address is a page of the port of the form browser on this computer: no request leaves it.

Exit 1: a value is missing, the browser does not answer, or the marker tab is not there. Exit 2: the call is wrong.
Test: python3 scripts/test_setup_browser.py
"""
import json
import os
import secrets
import socket
import subprocess
import sys
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
import settings  # noqa: E402
import system  # noqa: E402

PROGRAM, PROFILE, PORT = (system.KEYS[name] for name in ("form_program", "form_profile", "form_port"))
DEVICE, FORMS = "computer.device_id", "computer.forms"
BROWSER, BY_HAND = settings.FORMS
HOST = "127.0.0.1"
MARKER = "marker="  # the marker address ends with this word and one random value
BY_HAND_TEXT = ("recorded: forms by hand. The application command prepares the answers and the files, "
                "and you fill the form. /setup browser tries the extension again.")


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


def windows_ask(address):
    """The text of a page, asked on Windows. None: no answer.

    A browser of Windows listens on the loopback of Windows. WSL reaches it only in some network modes,
    so the request program of Windows asks in its place.
    """
    try:
        done = subprocess.run(["curl.exe", "-s", "--max-time", "3", address], capture_output=True,
                              text=True, timeout=10, stdin=subprocess.DEVNULL, cwd=os.sep)
    except (OSError, subprocess.SubprocessError):
        return None
    return None if done.returncode else done.stdout


def ask(port, page, windows_ask=windows_ask):
    """The answer of the browser at this port to one page of its own, as JSON or text. None: no answer."""
    address = f"http://{HOST}:{port}/json/{page}"
    try:
        with LOCAL.open(address, timeout=3) as reply:
            text = reply.read().decode("utf-8", "replace")
    except (OSError, urllib.error.URLError, ValueError):
        text = windows_ask(address) if system.is_windows(value(PROGRAM) or "") else None
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return text


def answers(port, ask=ask):
    """True when a browser answers at this port: another program that listens there is not one."""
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
    portals = ("the login helper types the login" if not missing else "you sign in yourself, in the job browser"
               + (f" (the login helper is off: computer.tools.{missing[0]} is not set)" if len(missing) == 1 else ""))
    send = value("profile.email.send") != "off"  # with no value, the email of an application is sent
    return [
        f"the tracker: {'a local CSV file' if storage == 'csv' else storage}",
        "the portals: " + portals,
        "the emails: " + ("sent with your mail connection" if send else "prepared and not sent"),
        "the timer: this step offers the scheduled tracker update, and it is on after your ok",
    ]


def look(find=system.find, save=system.save, ask=ask, port_is_free=port_is_free, form_port=system.form_port):
    """Find and save the form browser. The lines for the screen."""
    found = find()
    save(found)
    program, port = value(PROGRAM), value(PORT)
    if not program:
        raise BrowserError(f"no supported browser is found. Install one of: {', '.join(system.APPS)}")
    if port is None or value(PROFILE) is None:
        raise BrowserError("the system named no port or no place for the profile")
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
    for key in (DEVICE, FORMS):  # the extension is not in the new profile
        settings.clear(key)
    return [f"job browser: {program}", f"port: {port}",
            "The extension is not in the new profile: install it there and sign in, then find the device ID again."]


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
    return f"http://{HOST}:{port()}/json/version?{MARKER}{token or secrets.token_hex(8)}"


def device(found, address):
    """Save the device ID when the marker tab is in the form browser. The lines for the screen."""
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


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "defaults" and not rest:
            lines = defaults()
        elif command == "look" and not rest:
            lines = look()
        elif command == "list" and not rest:
            lines = [f"{number}. {program}" for number, program in enumerate(installed(), 1)] or \
                [f"no supported browser is found. Install one of: {', '.join(system.APPS)}"]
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
    sys.exit(main(sys.argv[1:]))
