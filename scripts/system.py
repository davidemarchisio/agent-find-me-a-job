#!/usr/bin/env python3
"""The system module: it finds the system of this computer and a browser for the search agents.

Systems:  wsl, linux, macos. Windows with no WSL is not supported.
Browsers: those of the tables below, in their order: four, and three as a program of Windows. The first that is installed is used.

Python:   system(), language(), browsers(kind), browser(kind), profiles(browser), free_port(browser), form_port(browser, first),
          find(), save(found)
Commands: system.py detect   print what is found, as JSON
          system.py save     write it to the computer file: the system, the browser, the place of
                             the profiles and the first port of the search agents, and the same
                             browser with its own profile and its own port as the form browser
                             (scripts/form_browser.sh). A value that is set stays; only the
                             system is written each time.

This is the one shared file that names browsers and the standard places of their programs.
The values of one computer are in the computer file, and scripts/browser.sh reads them there.
"""
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys

sys.dont_write_bytecode = True
import settings  # noqa: E402

FOLDER = "agent-find-me-a-job"  # the folder of the system below the data folder of a Windows user
BLOCK = 100  # the search agents get this many ports, from the first port on
KEYS = {"system": "computer.system", "program": "computer.browsers.search_agents",
        "profiles": "computer.profiles.search_agents", "first": "computer.ports.search_agents",
        "form_program": "computer.browsers.form_browser", "form_profile": "computer.profiles.form_browser",
        "form_port": "computer.ports.form_browser"}
FORM_PROFILE = "form-browser"  # the profile of the form browser, beside the profiles of the search agents

# A browser of Windows, below one of the program folders of the Windows drive (WSL only).
WINDOWS_FOLDERS = ("Program Files", "Program Files (x86)")
WINDOWS = (
    "BraveSoftware/Brave-Browser/Application/brave.exe",
    "Google/Chrome/Application/chrome.exe",
    "Microsoft/Edge/Application/msedge.exe",
)
# A browser of Linux, by the name of its command.
COMMANDS = ("brave-browser", "brave", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
            "microsoft-edge", "microsoft-edge-stable")
# A browser of macOS, by the name of its application.
APPS = ("Brave Browser", "Google Chrome", "Chromium", "Microsoft Edge")
APPS_FOLDER = "/Applications"


class NotSupported(Exception):
    """This computer has a system that the search agents cannot use."""


def system(name=None, release=None, environ=None):
    """wsl, linux or macos. NotSupported for each other system."""
    name = platform.system() if name is None else name
    release = platform.release() if release is None else release
    environ = os.environ if environ is None else environ
    if name == "Darwin":
        return "macos"
    if name == "Linux":
        return "wsl" if "microsoft" in release.lower() or environ.get("WSL_DISTRO_NAME") else "linux"
    raise NotSupported("this system is not supported: use WSL 2 on Windows, Linux or macOS")


def _line(command):
    """The one line that a command prints. None when there is none."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL,
                              cwd=os.sep)  # a Windows command warns when its folder is a folder of WSL
    except (OSError, subprocess.SubprocessError):
        return None
    line = done.stdout.strip()
    return None if done.returncode or not line or "\n" in line else line


def language(kind=None, environ=None):
    """The language in which this computer speaks to its user, as a tag such as it-IT. None when it names none.
    On WSL it is the language of Windows: the Linux part has often none of its own."""
    environ = os.environ if environ is None else environ
    try:
        kind = system() if kind is None else kind
    except NotSupported:
        kind = None
    found = _line(["powershell.exe", "-NoProfile", "-Command", "(Get-UICulture).Name"]) if kind == "wsl" else None
    found = found or next((environ[name] for name in ("LC_ALL", "LC_MESSAGES", "LANG") if environ.get(name)), "")
    tag = re.fullmatch(r"([A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})*)(?:[.@].*)?", found)  # "C.UTF-8" and "POSIX" are none
    return tag[1].replace("_", "-") if tag else None


def _windows(command):
    """The one line that a Windows command prints, as a path of WSL. None when there is none."""
    line = _line(command)
    return _line(["wslpath", "-u", line]) if line and "%" not in line else None


def windows_port():
    """A port that is free on Windows now. None when Windows gives none."""
    line = _line(["powershell.exe", "-NoProfile", "-Command",
                  "$l = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0); $l.Start();"
                  " $l.LocalEndpoint.Port; $l.Stop()"])
    return int(line) if line and line.isdigit() else None


def windows_drive():
    """The Windows drive of the system, as WSL sees it."""
    return _windows(["cmd.exe", "/c", "echo %SystemDrive%\\"]) or "/mnt/c"


def windows_data():
    """The data folder of the Windows user, as WSL sees it."""
    return _windows(["cmd.exe", "/c", "echo %LOCALAPPDATA%"])


def browsers(kind, drive=None, apps=APPS_FOLDER, exists=os.path.isfile, which=shutil.which):
    """The program of each browser that is installed, in the order of the tables. A program comes one time."""
    if kind == "macos":
        places = [os.path.join(apps, name + ".app", "Contents", "MacOS", name) for name in APPS]
        yield from (place for place in places if exists(place))
        return
    seen = set()
    if kind == "wsl":
        drive = windows_drive() if drive is None else drive
        for place in WINDOWS:
            for folder in WINDOWS_FOLDERS:
                full = os.path.join(drive, folder, *place.split("/"))
                if exists(full):
                    yield full
    for found in map(which, COMMANDS):
        real = found and os.path.realpath(found)  # two names of one program are one browser
        if found and real not in seen:
            seen.add(real)
            yield found


def browser(kind, **places):
    """The program of the first browser that is installed, or None."""
    return next(browsers(kind, **places), None)


def is_windows(program):
    """A browser of Windows cannot keep its profile in a folder of WSL."""
    return program.lower().endswith(".exe")


def profiles(program, windows_data=windows_data):
    """The folder that holds one profile for each search agent. None when Windows names no data folder."""
    if not is_windows(program):
        return settings.path("browser-profiles")
    data = windows_data()
    return os.path.join(data, FOLDER, "browser-profiles") if data else None


def free_port(program, windows_port=windows_port):
    """A port that is free now. The block of the search agents starts there. None when Windows gives none.

    A browser of Windows cannot listen on a port that WSL names as free: Windows names its port.
    """
    if is_windows(program):
        first = windows_port()
    else:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            first = probe.getsockname()[1]
    return min(first, 65536 - BLOCK) if first else None


def form_port(program, first, free_port=free_port):
    """A port for the form browser, outside the block of the search agents. None when the system names none.

    The system often names a port beside the last one. Then the port is the one after the block, or the
    one before it when the block ends at the last port.
    """
    port = free_port(program)
    if port is None or first is None or not first <= port < first + BLOCK:
        return port
    return first + BLOCK if first + BLOCK <= 65535 else first - 1


def find():
    """What this computer has: the system, the browser, the place of the profiles, a first port.

    The form browser is the same program, with its own profile and its own port.
    """
    kind = system()
    program = browser(kind)
    found = {"system": kind, "program": program, "profiles": profiles(program) if program else None,
             "first": free_port(program) if program else None}
    try:  # the block of the search agents that the computer file names holds, when there is one
        first = int(settings.get(KEYS["first"]))
    except settings.SettingsError:
        first = found["first"]
    folder = found["profiles"]
    return {**found, "form_program": program, "form_profile": os.path.join(folder, FORM_PROFILE) if folder else None,
            "form_port": form_port(program, first) if program else None}


def _is_set(key):
    try:
        settings.get(key)
    except settings.SettingsError:
        return False
    return True


def save(found):
    """Write the found values to the computer file. The keys that were written."""
    written = []
    for name, key in KEYS.items():
        if found[name] is not None and (name == "system" or not _is_set(key)):
            settings.set(key, str(found[name]))
            written.append(key)
    return written


def main(args, find=find):
    try:
        if args not in (["detect"], ["save"]):
            print(__doc__.strip(), file=sys.stderr)
            return 2
        found = find()
        if args == ["detect"]:
            print(json.dumps(found, ensure_ascii=False, indent=2))
            return 0
        if found["program"] is None and not _is_set(KEYS["program"]):
            print(f"system: no browser is found. Install one of: {', '.join(APPS)}. "
                  f"Or set the program yourself: {KEYS['program']}", file=sys.stderr)
            return 1
        for key in save(found):
            print(f"saved: {key}")
        missing = [key for key in KEYS.values() if not _is_set(key)]
        if missing:
            print(f"system: not found, set it yourself: {', '.join(missing)}", file=sys.stderr)
            return 1
    except NotSupported as error:
        print(f"system: {error}", file=sys.stderr)
        return 1
    except settings.SettingsError as error:
        print(f"system: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
