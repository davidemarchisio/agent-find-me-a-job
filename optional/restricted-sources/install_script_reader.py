#!/usr/bin/env python3
"""The install step for JobSpy, the library of the script readers for Indeed and Glassdoor and of the reader for LinkedIn.

Commands: install_script_reader.py        say if the install is needed. It installs nothing.
          install_script_reader.py run    install the library, only when a reader that
                                          calls it is on
Python:   needed(items)                   True when such a reader is on
          state(items)                    "no switch", "installed" or "needed"
          install(items, run)             (exit code, message)

Exit 0: the library is installed, or the first command ran. Exit 3: no switch, so nothing was
installed. Exit 1: the install failed.

The rules:
- The library is installed, not copied: no file of it is in this repo. The dependency list is
  script-reader-requirements.txt, with one fixed version.
- When no script reader of Indeed or of Glassdoor and no reader for LinkedIn is on, nothing
  is installed. A browser reader, or a reader of another source, installs nothing. These
  readers are on by default, so setup shows the install step in the sources step.
- The install goes into the Python environment of this project (the folder .venv), whatever
  Python runs this file. When there is no such environment, this file makes it. So a Python
  that the system manages, and that refuses a package, is no problem. A search starts these
  readers with the Python of the project environment too (scripts/job_sources.py). After the
  install this file asks that Python for the library, and says in one line that a search sees it.
- This file never asks for admin rights. Setup shows the command to the user and runs it only
  after a yes.

Test: python3 optional/restricted-sources/test_script_reader.py
"""
import os
import subprocess
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_reader  # noqa: E402  (it adds the folder scripts to the path)
import settings  # noqa: E402
import sources  # noqa: E402

VERSION = "import importlib.metadata, sys; print(importlib.metadata.version(sys.argv[1]))"


def needed(items):
    return any(script_reader.switched_on(items, source) for source in script_reader.SOURCES)


def _installed():
    """True when the Python that a search starts for these readers has the library in the fixed version."""
    done = subprocess.run([settings.path("python"), "-c", VERSION, script_reader.PACKAGE], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True)
    return done.returncode == 0 and done.stdout.strip() == script_reader.pinned()


def state(items, installed=None):
    return "no switch" if not needed(items) else "installed" if (installed or _installed)() else "needed"


def install(items, run=None, installed=None):
    """(exit code, message). It installs only for the state "needed": it makes the project environment
    when there is none, installs the library there, and asks the Python of a search for the library."""
    run, installed = run or subprocess.run, installed or _installed
    now = state(items, installed)
    if now == "no switch":
        return 3, "no reader that calls the library is on: nothing is installed"
    if now == "installed":
        return 0, "the library is installed, and a search sees it: nothing to do"
    folder = os.path.join(settings.path("repo"), ".venv")
    python = os.path.join(folder, "bin", "python")
    if not os.path.isfile(python) and run([sys.executable, "-m", "venv", folder], stdin=subprocess.DEVNULL).returncode:
        return 1, "the install failed: the project environment was not made. The computer step of setup names the package that is missing"
    if run([python, "-m", "pip", "install", "--requirement", script_reader.REQUIREMENTS], stdin=subprocess.DEVNULL).returncode:
        return 1, "the install failed: the lines above name the cause"
    if not installed():
        return 1, f"the install failed: a search does not see the library. {script_reader.INSTALL}"
    return 0, "the library is installed, and a search sees it"


def main(args):
    try:
        items = sources.load_all()
        if not args:
            now = state(items)
            print(f"{now}: {script_reader.INSTALL}" if now == "needed" else now)
            return 0
        if args == ["run"]:
            code, message = install(items)
            print(message, file=sys.stderr if code else sys.stdout)
            return code
    except (sources.SourcesError, settings.SettingsError, OSError, ValueError) as error:
        print("install_script_reader:", type(error).__name__, file=sys.stderr)
        return 1
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
