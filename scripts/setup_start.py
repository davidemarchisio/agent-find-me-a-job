#!/usr/bin/env python3
"""The start step of setup: the kind of login, the guard of the personal folder, the system, the script.

Commands:
  setup_start.py login                 exit 1 with the stop message, when Claude Code runs with an API key
  setup_start.py repo                  make the personal folder and its own repo, with a local identity
  setup_start.py system                find the system and save it: linux, wsl, macos or windows
  setup_start.py script cv SOURCE      the script of the CV; it is saved. Exit 3: the script is not Latin
  setup_start.py script language TEXT  the script of a language, from its name in its own writing. Exit 3: not Latin
  setup_start.py off SCRIPT            switch off the search and the documents in that script, after the "ok" of the user

SOURCE is a file (text, DOCX, or PDF when the program pdftotext is there) or the text itself.

The repo of the personal folder is a guard: with it, no command of the outer repo takes a file of the
personal folder. So `repo` runs before the first answer is saved, and `system`, `script cv` and `off`
refuse to save without it. The identity in it is local and holds no name of the user, so a record
works also when the home folder has no git settings.

The kind of login comes from the program `claude` (auth status) and from the two variables of the
environment that hold a key. Only the name of the method is read. No output holds a value of the user.

Test: python3 scripts/test_setup_start.py
"""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import zipfile

sys.dont_write_bytecode = True  # a command writes nothing in this folder
import settings  # noqa: E402
import text_script  # noqa: E402

IDENTITY = {"user.name": "setup", "user.email": "setup@localhost"}
KEY_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
PLAN = "claude.ai"  # the method that `claude auth status` names for a login with a Claude plan
STOP = """Setup stops here: Claude Code runs with an API key, not with a Claude plan.
This system is built for a Claude plan. With a key, each search and each application is paid at API prices, and the limits of this system do not count that cost.
What to do: log in with your Claude plan (type /login), then type /setup again."""
NO_REPO = "the personal folder has no repo of its own: run `python3 scripts/setup_start.py repo` first"


class StartError(Exception):
    """A problem of the start step. The text never holds a value."""


def login(environ=None, run=subprocess.run):
    """The kind of login: "plan", "key", or "not known" when the program claude gives no answer."""
    environ = os.environ if environ is None else environ
    if any(environ.get(name) for name in KEY_VARIABLES):
        return "key"
    try:
        done = run(["claude", "auth", "status", "--json"], capture_output=True, text=True, timeout=30)
        status = json.loads(done.stdout)
        method = status.get("authMethod")
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return "not known"
    if done.returncode or status.get("loggedIn") is False or not isinstance(method, str) or not method:
        return "not known"
    return "plan" if method == PLAN else "key"


def _has_repo():
    return os.path.exists(os.path.join(settings.path("my"), ".git"))


def repo():
    """Make the personal folder and its repo, and set the local identity. A repo that is there is kept."""
    my = settings.path("my")
    os.makedirs(my, exist_ok=True)
    steps = [] if _has_repo() else [["init", "--quiet"]]
    steps += [["config", "--local", name, value] for name, value in IDENTITY.items()]
    for args in steps:
        # Without the repo, git would write the identity into the outer repo: stop at the first failure.
        if subprocess.run(["git", "-C", my, *args], capture_output=True).returncode or not _has_repo():
            raise StartError("git did not make the repo of the personal folder")


def _guarded():
    if not _has_repo():
        raise StartError(NO_REPO)


def system():
    name = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}.get(platform.system())
    if not name:
        raise StartError("this system is not known: linux, wsl, macos and windows are")
    if name == "linux" and "microsoft" in platform.release().lower():
        name = "wsl"
    return name


def _text(source):
    """The text of the source: of a file when the source names one, if not the source itself."""
    if not os.path.isfile(source):
        return source
    kind = os.path.splitext(source)[1].lower()
    try:
        if kind == ".docx":
            with zipfile.ZipFile(source) as f:
                return re.sub(r"<[^>]+>", " ", f.read("word/document.xml").decode("utf-8"))
        if kind == ".pdf":
            if not shutil.which("pdftotext"):
                raise StartError("no program reads this PDF yet: read the file yourself and give 20 lines of its text in place of the file")
            return subprocess.run(["pdftotext", source, "-"], capture_output=True, check=True, timeout=60).stdout.decode("utf-8", "replace")
        with open(source, encoding="utf-8") as f:
            return f.read()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError):
        raise StartError("the file cannot be read as text: give 20 lines of its text in place of the file") from None


def script(what, source):
    """The script of the CV or of a language. The script of the CV is saved."""
    if what == "cv":
        _guarded()
    name = text_script.main_script(_text(source))
    if not name:
        raise StartError("the text has no letter")
    if what == "cv":
        settings.set("profile.document_script", name)
    return name


def off(name):
    """Add the script to the scripts that are switched off. It gives the whole list."""
    _guarded()
    if not re.fullmatch(r"[A-Z]+", name) or name == text_script.LATIN:
        raise StartError("not the name of a script that can be switched off")
    try:
        names = settings.get(text_script.FIELD)
    except settings.SettingsError:
        names = []
    names = [*names, *([] if name in names else [name])]
    settings.set(text_script.FIELD, names)
    return names


def main(args):
    try:
        if args == ["login"]:
            kind = login()
            if kind == "key":
                print(STOP)
                return 1
            print("login: a Claude plan" if kind == "plan" else "login: not known, the program claude gave no answer. Setup goes on")
        elif args == ["repo"]:
            repo()
            print("the personal folder has its own repo and a local identity")
        elif args == ["system"]:
            _guarded()
            name = system()
            settings.set("computer.system", name)
            print(f"system: {name}")
        elif len(args) == 3 and args[0] == "script" and args[1] in ("cv", "language"):
            name = script(args[1], args[2])
            print(f"script: {name}")
            if name != text_script.LATIN:
                print("not Latin: show the fixed message of the start step")
                return 3
        elif len(args) == 2 and args[0] == "off":
            print(f"switched off: {', '.join(off(args[1]))}")
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (StartError, settings.SettingsError) as error:
        print(f"setup: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"setup: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
