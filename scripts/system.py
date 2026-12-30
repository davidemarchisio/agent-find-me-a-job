#!/usr/bin/env python3
"""The system module: it finds the system of this computer and a browser for the search agents.

Systems:  wsl, linux, macos. Windows with no WSL is not supported.
Browsers: those of the tables below, in their order: four, and three as a program of Windows. The first that is installed is used.
          Firefox comes last. It must have version 150 or newer, and the Snap package is refused. The search agents get a copy of it
          that opens no file of this computer (scripts/firefox_agent.py).

Python:   system(), language(), browsers(kind), browser(kind), refusal(browser), profiles(browser), free_port(browser),
          form_port(browser, first), ready(part), browser_tool(), tool_environment(session),
          firefox_options(program, port, folder), find(), save(found)
Commands: system.py detect   print what is found, as JSON
          system.py save     write it to the computer file: the system, the browser, the place of
                             the profiles and the first port of the search agents, and the same
                             browser with its own profile and its own port as the form browser
                             (scripts/form_browser.sh). A value that is set stays; only the
                             system is written each time.
          system.py tool     print the program of the browser tool: the saved one, or the one on the search path.
                             Exit 1, with one line: it is not installed, or it is too old for this system
          system.py ready search|form   exit 0: the computer file names the browser of the search agents, or
                             the form browser, and it is installed. Exit 1, with one line: what the user does
          system.py sign search|form   for the scripts that start or ask a browser: the words with which it answers on its
                             port when it is Firefox, which has no version page there. Nothing for each other browser
          system.py start    for scripts/form_browser.sh: make the folder of the profile of the form browser, and print the options
                             of its start, one on each line. Exit 1, with one line: this browser cannot be started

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
TOOL = "agent-browser"  # the command-line browser tool of the system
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
# The last browser: below a program folder of Windows, as a command of Linux, and as the program of an application of macOS.
FIREFOX, FIREFOX_VERSION = "Firefox", 150  # the browser tool cannot control an older one
FIREFOX_WINDOWS = "Mozilla Firefox/firefox.exe"
FIREFOX_COMMANDS = ("firefox", "firefox-esr")
FIREFOX_APP = "Firefox.app/Contents/MacOS/firefox"
# Firefox answers a plain request for this page of its port with these words. The request takes no control session: there is only one.
FIREFOX_PAGE, FIREFOX_SIGN = "session", "The handshake request has incorrect Upgrade header"
FIREFOX_MARK = "// Written by scripts/system.py at each start of the form browser."
# With a debugging port, Firefox sets values for tests of web pages: they switch its warnings of dangerous pages off. The first
# value here keeps them on. The others: no first page, no question for the default browser, no import, no report to its maker.
# The last four: a form works also when its window is behind another one, its tab is never thrown away to save memory, and no
# saved password comes into a page by itself, where an agent could read it.
FIREFOX_VALUES = {
    "remote.prefs.recommended": False, "browser.aboutwelcome.enabled": False, "browser.preonboarding.enabled": False,
    "termsofuse.bypassNotification": True, "startup.homepage_welcome_url": "about:blank", "startup.homepage_welcome_url.additional": "",
    "browser.startup.homepage_override.mstone": "ignore", "browser.shell.checkDefaultBrowser": False,
    "datareporting.policy.dataSubmissionEnabled": False, "datareporting.policy.dataSubmissionPolicyBypassNotification": True,
    "browser.sessionstore.resume_from_crash": False, "toolkit.startup.max_resumed_crashes": -1, "browser.warnOnQuit": False,
    "browser.tabs.warnOnClose": False,
    "focusmanager.testmode": True, "widget.windows.window_occlusion_tracking.enabled": False, "browser.tabs.unloadOnLowMemory": False,
    "signon.autofillForms": False}
NO_BROWSER = f"no supported browser is found. Install one of: {', '.join(APPS)}, {FIREFOX} (version {FIREFOX_VERSION} or newer)"
PARTS = {"search": ("program", "first", "profiles"), "form": ("form_program", "form_port", "form_profile")}


class NotSupported(Exception):
    """This computer has a system that the search agents cannot use."""


class Lacking(Exception):
    """This computer lacks a program that the work needs. The text is one line for the user."""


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


def _installed(kind, windows, commands, applications, drive, apps, exists, which):
    """The program of each browser of these tables that is installed. A program comes one time."""
    if kind == "macos":
        yield from (place for place in (os.path.join(apps, name) for name in applications) if exists(place))
        return
    seen = set()
    if kind == "wsl":
        for place in windows:
            for folder in WINDOWS_FOLDERS:
                full = os.path.join(drive, folder, *place.split("/"))
                if exists(full):
                    yield full
    for found in map(which, commands):
        real = found and os.path.realpath(found)  # two names of one program are one browser
        if found and real not in seen:
            seen.add(real)
            yield found


def _firefoxes(kind, drive=None, apps=APPS_FOLDER, exists=os.path.isfile, which=shutil.which):
    drive = windows_drive() if drive is None and kind == "wsl" else drive
    return _installed(kind, [FIREFOX_WINDOWS], FIREFOX_COMMANDS, [FIREFOX_APP], drive, apps, exists, which)


def browsers(kind, drive=None, apps=APPS_FOLDER, exists=os.path.isfile, which=shutil.which):
    """The program of each browser that is installed and can do the work, in the order of the tables."""
    drive = windows_drive() if drive is None and kind == "wsl" else drive
    yield from _installed(kind, WINDOWS, COMMANDS, [os.path.join(name + ".app", "Contents", "MacOS", name) for name in APPS],
                          drive, apps, exists, which)
    yield from (program for program in _firefoxes(kind, drive, apps, exists, which) if refusal(program) is None)


def browser(kind, **places):
    """The program of the first browser that is installed, or None."""
    return next(browsers(kind, **places), None)


def refused(kind):
    """One line for each installed browser that cannot do the work."""
    return [line for line in map(refusal, _firefoxes(kind)) if line]


def is_firefox(program):
    return os.path.basename(program).lower().startswith(FIREFOX.lower())


def _firefox_version(program):
    """The version, as text, read with no window. "" when it cannot be read."""
    folder = os.path.dirname(os.path.realpath(program))
    for place in (folder, os.path.join(os.path.dirname(folder), "Resources")):  # the second one: an application of macOS
        try:
            with open(os.path.join(place, "application.ini"), encoding="utf-8", errors="replace") as f:
                found = re.search(r"(?m)^Version=(\d+(?:\.\d+)*)", f.read())
        except OSError:
            continue
        if found:
            return found[1]
    # A program of Windows prints nothing, and it can open a window: only one of Linux or macOS is asked.
    return "" if is_windows(program) else ".".join(map(str, version(program)))


def _is_snap(program):
    """True for the Snap package, also behind the small script with which a system starts it."""
    real = os.path.realpath(program)
    if os.path.basename(real) == "snap" or "/snap/" in real:
        return True
    try:
        with open(real, "rb") as f:
            return f.read(2) == b"#!" and b"/snap/bin/" in f.read(4096)
    except OSError:
        return False


def refusal(program):
    """One line when this installed browser cannot do the work, or None."""
    if not is_firefox(program):
        return None
    if not is_windows(program) and _is_snap(program):
        return (f"{program} is the Snap package of {FIREFOX}, which this system does not support. "
                f"Install the package of its maker: https://www.mozilla.org/firefox/linux/")
    found = _firefox_version(program)
    if found and int(found.split(".")[0]) >= FIREFOX_VERSION:
        return None
    has = f"has version {found}" if found else "has a version that cannot be read"
    return f"{program} {has}. This system needs {FIREFOX} {FIREFOX_VERSION} or newer: update it"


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


def version(program):
    """The version that a program prints, as numbers. () when it prints none."""
    found = re.search(r"\d+(?:\.\d+)+", _line([program, "--version"]) or "")
    return tuple(map(int, found[0].split("."))) if found else ()


def new_enough(program, at_least):
    """True when the program has this version or a newer one."""
    return version(program) >= tuple(map(int, at_least.split(".")))


def tool():
    """The browser tool: the program that the computer step saved, or its plain name."""
    key = f"computer.tools.{TOOL}"
    return settings.get(key) if _is_set(key) else TOOL


def browser_tool():
    """The browser tool, when it can do the work: each part of the system takes the program from here."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dependencies.json"), encoding="utf-8") as f:
        needed = next(entry["at_least"] for entry in json.load(f)["user"] if entry["program"] == TOOL)
    found = tool()
    if not shutil.which(found):
        raise Lacking(f"the tool {TOOL} is not installed: /setup computer installs it")
    if not new_enough(found, needed):
        raise Lacking(f"the tool {TOOL} is older than version {needed}, which this system needs: /setup computer installs "
                      "the right one in this folder, and it does not change a program of your own")
    return found


def _firefox_values(folder):
    """Write the values of the profile of the form browser. Only in a new folder, or in one that this function wrote before."""
    place = os.path.join(folder, "user.js")
    ours = False
    if os.path.exists(place):
        with open(place, encoding="utf-8", errors="replace") as f:
            ours = f.readline().strip() == FIREFOX_MARK
    if not ours and os.listdir(folder):
        raise Lacking(f"the folder {folder} holds files that this system did not make, so no browser is started with it. "
                      f"Name a new folder: python3 scripts/settings.py set {KEYS['form_profile']} FOLDER")
    with open(place, "w", encoding="utf-8") as f:
        f.write(f"{FIREFOX_MARK}\n")
        f.writelines(f"user_pref({json.dumps(name)}, {json.dumps(value)});\n" for name, value in FIREFOX_VALUES.items())


def _as_its_own(program, folder):
    """A folder in the form that this browser reads: one of Windows, started from WSL, needs the Windows form of the path."""
    own = _line(["wslpath", "-w", folder]) if is_windows(program) else folder
    if not own:
        raise Lacking("the place of the profile must be on a Windows drive")
    return own


def firefox_options(program, port, folder):
    """Make the profile of a Firefox in this folder. The options of its start."""
    try:
        os.makedirs(folder, exist_ok=True)
        _firefox_values(folder)
    except OSError:
        raise Lacking("the folder of the profile cannot be made") from None
    # --no-remote: the own Firefox of the user can be open at the same time, and it gets no tab of this one
    return ["--no-remote", "--remote-debugging-port", str(port), "--profile", _as_its_own(program, folder), "about:blank"]


def start_options():
    """Make the folder of the profile of the form browser. The options of its start."""
    program, port, folder = (str(settings.get(KEYS[name])) for name in ("form_program", "form_port", "form_profile"))
    said = refusal(program)
    if said:
        raise Lacking(said)
    if is_firefox(program):
        return firefox_options(program, port, folder)
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        raise Lacking("the folder of the profile cannot be made") from None
    return [f"--remote-debugging-port={port}", f"--user-data-dir={_as_its_own(program, folder)}", "--no-first-run", "--no-default-browser-check"]


def tool_environment(session):
    """The values of the environment for one call of the browser tool. A session of its own: no call uses the tab or
    the running process of another one, also not of the user. The tool asks no web page for its check of the version."""
    return {"AGENT_BROWSER_SESSION": session, "AGENT_BROWSER_NO_VERSION_CHECK": "1"}


def find():
    """What this computer has: the system, the browser, the place of the profiles, a first port.

    The form browser is the same program, with its own profile and its own port.
    """
    kind = system()
    program = browser(kind)
    found = {"system": kind, "program": program, "profiles": profiles(program) if program else None,
             "first": free_port(program) if program else None}
    if found["first"] is not None and _is_set(KEYS["form_port"]):  # the forms had their port first: it stays outside the block
        saved = int(settings.get(KEYS["form_port"]))
        if found["first"] <= saved < found["first"] + BLOCK:
            found["first"] = saved + 1 if saved + BLOCK <= 65535 else saved - BLOCK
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


def ready(part, browser=browser):
    """Raise Lacking when the search agents ("search") or the forms ("form") have no browser to start."""
    keys, lacks = [KEYS[name] for name in PARTS[part]], False
    for key in keys:
        try:
            settings.get(key)
        except settings.SettingsError as error:
            if not str(error).startswith("missing"):  # a file that cannot be read has its own line
                raise
            lacks = True
    there = _is_set(keys[0]) and shutil.which(settings.get(keys[0]))  # also a program that no table names
    if there and not lacks:
        return
    if not there and browser(system()) is None:
        raise Lacking(". ".join([f"{NO_BROWSER}, then type /setup browser", *refused(system())]))
    if lacks:
        raise Lacking("a value of the computer file is missing. Run first: python3 scripts/system.py save")
    raise Lacking(f"the browser that the computer file names is not installed. `python3 scripts/setup_browser.py list` shows the "
                  f"installed ones. Save one of them: python3 scripts/settings.py set {keys[0]} PROGRAM")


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
        if args not in (["detect"], ["save"], ["tool"], ["start"], *([word, part] for word in ("ready", "sign") for part in PARTS)):
            print(__doc__.strip(), file=sys.stderr)
            return 2
        if args == ["tool"]:
            print(browser_tool())
            return 0
        if args[0] == "sign":
            print(FIREFOX_SIGN if is_firefox(settings.get(KEYS[PARTS[args[1]][0]])) else "")
            return 0
        if args == ["start"]:
            print("\n".join(start_options()))
            return 0
        if args[0] == "ready":
            ready(args[1])
            return 0
        found = find()
        if args == ["detect"]:
            print(json.dumps(found, ensure_ascii=False, indent=2))
            return 0
        none = found["program"] is None and not _is_set(KEYS["program"])
        for key in () if none else save(found):
            print(f"saved: {key}")
        if none:
            print(f"system: {NO_BROWSER}. "
                  f"Or set the program yourself: {KEYS['program']}", file=sys.stderr)
            return 1
        missing = [key for key in KEYS.values() if not _is_set(key)]
        if missing:
            print(f"system: not found, set it yourself: {', '.join(missing)}", file=sys.stderr)
            return 1
    except (NotSupported, Lacking) as error:
        print(f"system: {error}", file=sys.stderr)
        return 1
    except settings.SettingsError as error:
        print(f"system: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
