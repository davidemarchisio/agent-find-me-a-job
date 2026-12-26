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
- The install goes into the Python environment that runs this file. This file never asks for
  admin rights. A Python that the system manages can refuse the install: then the install
  fails with the message of the installer, and the user runs this file with the Python
  environment of this project. Setup shows the command to the user and runs it only after a yes.

Test: python3 optional/restricted-sources/test_script_reader.py
"""
import importlib.metadata
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_reader  # noqa: E402  (it adds the folder scripts to the path)
import settings  # noqa: E402
import sources  # noqa: E402

COMMAND = [sys.executable, "-m", "pip", "install", "--requirement", script_reader.REQUIREMENTS]


def needed(items):
    return any(script_reader.switched_on(items, source) for source in script_reader.SOURCES)


def _installed():
    try:
        return importlib.metadata.version(script_reader.PACKAGE) == script_reader.pinned()
    except importlib.metadata.PackageNotFoundError:
        return False


def state(items, installed=None):
    return "no switch" if not needed(items) else "installed" if (installed or _installed)() else "needed"


def install(items, run=None, installed=None):
    """(exit code, message). It runs the one install command, and only for the state "needed"."""
    now = state(items, installed)
    if now == "no switch":
        return 3, "no reader that calls the library is on: nothing is installed"
    if now == "installed":
        return 0, "the library is installed: nothing to do"
    done = (run or subprocess.run)(COMMAND, stdin=subprocess.DEVNULL)
    return (0, "the library is installed") if done.returncode == 0 else (1, "the install failed")


def main(args):
    try:
        items = sources.load_all()
        if not args:
            print(state(items))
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
