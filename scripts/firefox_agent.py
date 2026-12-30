#!/usr/bin/env python3
"""Firefox for the search agents: a copy of the installed program that opens no file of this computer.

An agent reads pages that nobody checked, so its browser must open no local file (scripts/browser.sh). Firefox has a
policy for that, and it reads its policies from the folder of the program only. That folder belongs to the user, and to
change it needs an administrator. So the agents get a copy of it (about 400 MB, one time for each version), beside their
profiles. The copy has the policy. The Firefox of the user is read, and never changed.

- One copy serves each agent. Each agent has its own profile and its own process.
- The copy never updates itself: after an update of the Firefox of the user, the next start makes a new copy. An old
  copy goes when no agent used it for one day.
- A policy that a company set for the whole computer can be stronger than the one of the copy. So the block counts only
  when it is proven, at each start: by each form of an address, by its source view, by a redirect and by a link of a page.

Python:   start(port), fault(port)
Commands: firefox_agent.py start PORT   for scripts/browser.sh: make the copy and the profile, and print the program and the
                                        options of its start, one on each line. Exit 1, with one line: it cannot be started
          firefox_agent.py proof PORT   for scripts/browser.sh: exit 0 when the browser on this port opens no local file.
                                        Exit 1, with one line, in each other case
"""
import fcntl
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
import settings  # noqa: E402
import system  # noqa: E402

COPY, HALF = "firefox-copy-", "firefox-half-"  # the start of the name of a copy, and of one that is not whole, beside the profiles
FILES, SOURCE = "file:///", "view-source:file:///"
# With no policy, Firefox opens a file by each of these: also in capital letters, with the name of this computer, and on a
# share of the network. It refuses a file in an archive (jar:) by itself.
ADDRESSES = (FILES, "FILE:///", "file://localhost/", "file://///localhost/share/")
BLOCKED = "NS_ERROR_BLOCKED_BY_POLICY"  # the answer of Firefox to an address that a policy blocks
DAY = 24 * 60 * 60


def _application(program):
    """(the folder to copy, the folder of application.ini in it). On macOS the folder to copy is the application."""
    folder = os.path.dirname(os.path.realpath(program))
    contents = os.path.dirname(folder)
    for whole, place in ((folder, folder), (os.path.dirname(contents), os.path.join(contents, "Resources"))):
        if os.path.isfile(os.path.join(place, "application.ini")):
            return whole, place
    raise system.Lacking(f"{program} cannot be copied for the search agents: its folder is not beside it. Install the package of its "
                         f"maker (https://www.mozilla.org), or one of: {', '.join(system.APPS)}. Then type /setup browser")


def _block(place):
    """Write the policy into the copy. The policies that the program came with stay."""
    file = os.path.join(place, "distribution", "policies.json")
    try:
        with open(file, encoding="utf-8") as f:
            policies = json.load(f)["policies"]
        blocked = [one for one in policies.get("WebsiteFilter", {}).get("Block", []) if one != f"{FILES}*"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):  # there is none, or it is damaged
        policies, blocked = {}, []
    policies.update(WebsiteFilter={"Block": [*blocked, f"{FILES}*"]}, DisableAppUpdate=True)  # with no exception of the program
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(f"{file}.new", "w", encoding="utf-8") as f:
        json.dump({"policies": policies}, f)
    os.replace(f"{file}.new", file)  # another agent can start now: it reads a whole file


def _copy(program, profiles):
    """The program of the copy. The copy is made when it is not there."""
    whole, place = _application(program)
    with open(os.path.join(place, "application.ini"), encoding="utf-8", errors="replace") as f:
        build = re.search(r"(?m)^BuildID=(\w+)", f.read())
    copy = os.path.join(profiles, COPY + (build[1] if build else "0"))
    os.makedirs(profiles, exist_ok=True)
    with open(__file__, encoding="utf-8") as lock:  # a file of this computer: agents that start at one time make one copy
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name in os.listdir(profiles):  # with the lock, no other start works on it
            if name.startswith(HALF):
                shutil.rmtree(os.path.join(profiles, name), ignore_errors=True)
        if not os.path.isdir(copy):
            half = tempfile.mkdtemp(prefix=HALF, dir=profiles)  # it gets its name when it is whole
            target = os.path.join(half, os.path.basename(whole))
            shutil.copytree(whole, target, ignore_dangling_symlinks=True)
            for folder, _, _ in os.walk(target):  # the folder of a program can be closed for a write
                os.chmod(folder, 0o755)
            os.rename(half, copy)
        _block(os.path.join(copy, os.path.basename(whole), os.path.relpath(place, whole)))  # at each start: the copy can be an old one
        os.utime(copy)
        for name in os.listdir(profiles):
            old = os.path.join(profiles, name)
            if name.startswith(COPY) and old != copy and os.path.getmtime(old) < time.time() - DAY:
                shutil.rmtree(old, ignore_errors=True)
    return os.path.join(copy, os.path.basename(whole), os.path.relpath(os.path.realpath(program), whole))


def start(port):
    """The program and the options of the start, for the agent of this port."""
    program, profiles = settings.get(system.KEYS["program"]), settings.get(system.KEYS["profiles"])
    said = system.refusal(program)
    if said:
        raise system.Lacking(said)
    try:
        copy = _copy(program, profiles)
    except (OSError, shutil.Error) as error:
        raise system.Lacking(f"the copy of {system.FIREFOX} for the search agents cannot be made ({type(error).__name__}). "
                             "It needs about 400 MB below the folder of the browser profiles") from None
    # The name of the folder holds the port: the stop of scripts/browser.sh finds the processes by it.
    return [copy, *system.firefox_options(program, port, os.path.join(profiles, f"search-agent-{port}", "firefox"))]


class _Page(http.server.BaseHTTPRequestHandler):
    """A page of this computer with three links, and a redirect to the local files."""
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", FILES)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(f'<a id="file" href="{FILES}">1</a> <a id="source" href="{SOURCE}">2</a> <a id="next" href="/next">3</a>'.encode())


def fault(port):
    """None when the running browser of this port opens no local file, or else what is not proven."""
    tool = system.browser_tool()

    def ask(*words):
        done = subprocess.run([tool, "--cdp", str(port), *words], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        return (done.stdout + done.stderr).strip()

    def goes(link, url):
        """True when a click on the link brings the tab to this address."""
        ask("click", link)
        for _ in range(10):
            if ask("get", "url") == url:
                return True
            time.sleep(0.2)
        return False
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    page = f"http://localhost:{server.server_port}"
    try:
        if not all(BLOCKED in ask("open", address) for address in ADDRESSES):
            return "an address"
        if BLOCKED not in ask("open", f"{page}/redirect"):
            return "a redirect"
        ask("open", f"{page}/")
        ask("open", SOURCE)
        if ask("get", "url") != f"{page}/":
            return "the source view of an address"
        for link in ("#file", "#source"):
            ask("click", link)
            time.sleep(0.3)
            if ask("get", "url") != f"{page}/":
                return "a link of a page"
        return None if goes("#next", f"{page}/next") else "no link of the test page works"
    except subprocess.TimeoutExpired:
        return "the browser tool gave no answer"
    finally:
        server.shutdown()
        server.server_close()


def main(args):
    if len(args) != 2 or args[0] not in ("start", "proof") or not args[1].isdigit():
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        if args[0] == "start":
            print("\n".join(start(int(args[1]))))
            return 0
        found = fault(int(args[1]))
    except (system.Lacking, settings.SettingsError) as error:
        print(f"firefox_agent: {error}", file=sys.stderr)
        return 1
    if found:
        print(f"firefox_agent: the block of the local files is not proven: {found}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
