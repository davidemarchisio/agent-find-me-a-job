#!/usr/bin/env python3
"""The start step of setup: the kind of login, the guard of the personal folder, the system, the script.

Commands:
  setup_start.py login                 exit 1 with the stop message, when Claude Code runs with an API key
  setup_start.py repo                  make the personal folder and its own repo, with a local identity. For a new repo it
                                       saves the time of the message that started setup: the tokens are counted from there
  setup_start.py system                find the system and save it: linux, wsl, macos or windows
  setup_start.py agent                 two lines: how many hooks and plugins of the user's own agent program run here,
                                       and that the user needs to do nothing
  setup_start.py agent names           one line: their names, and how the user switches them off for this folder
  setup_start.py take FILE             copy the CV file of the user into the folder of the documents; it prints the
                                       path of the copy and the path of the personal folder
  setup_start.py script cv SOURCE      the script of the CV; it is saved. Exit 3: the script is not Latin. A second line
                                       names the language of the text, from the common words of the languages of
                                       regions/. It is not saved, and it can be "not known"
  setup_start.py script language TEXT  the script of a language, from its name in its own writing. Exit 3: not Latin
  setup_start.py off SCRIPT            switch off the search and the documents in that script, after the "ok" of the user

SOURCE is a file (text, DOCX, or PDF when the program pdftotext is there) or the text itself.

The repo of the personal folder is a guard: with it, no command of the outer repo takes a file of the
personal folder. So `repo` runs before the first answer is saved, and `system`, `script cv` and `off`
refuse to save without it. The identity in it is local and holds no name of the user, so a record
works also when the home folder has no git settings.

The kind of login comes from the program `claude` (auth status) and from the two variables of the
environment that hold a key. Only the name of the method is read. No output holds a value of the user.

`agent` reads two settings files of Claude Code: the file of the user in the home folder, and the local
file of this folder. It reads the names of the hook events and of the plugins that are on. It changes
no file: the setup of the agent program belongs to the user.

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


NO_AGENT_PARTS = "your agent program: no hook and no plugin of your own found for this folder"
AGENT_COUNTS = ("Your agent program also runs {found} of your own in this folder (a hook is a command that your agent program "
                "starts by itself). Setup changes none of them.\nYou need to do nothing. To see their names and how to switch "
                "them off for this folder, type \"show my hooks\".")
AGENT_PARTS = ("your agent program runs {found} of your own in this folder too. Setup changes none of them. "
               "Each one can add text and work to each step of setup, and that costs context. "
               "To switch a plugin off for this folder only, write \"enabledPlugins\": {{\"NAME\": false}} into the file "
               ".claude/settings.local.json. Hooks have one switch for all of them: \"disableAllHooks\": true in the same file; "
               "it stops the write guard of this system too")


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


def agent(home=None, root=None, names=False):
    """Two lines: the number of the hook events and of the plugins of the user that run in this folder. With names,
    one line with each name and the way to switch them off. Nothing is changed."""
    read = []
    for folder, name in ((home or os.path.expanduser("~"), "settings.json"), (root or settings.ROOT, "settings.local.json")):
        try:
            with open(os.path.join(folder, ".claude", name), encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            data = {}
        except (OSError, ValueError):
            return f"your agent program: the settings file {name} cannot be read, so its hooks and plugins are not checked. Setup goes on"
        read.append(data if isinstance(data, dict) else {})
    user, local = read
    def part(data, name):  # a value of another form counts as no value
        return data[name] if isinstance(data.get(name), dict) else {}
    off = local.get("disableAllHooks") or user.get("disableAllHooks")
    events = sorted({event for data in read if not off for event, entries in part(data, "hooks").items()
                     if isinstance(entries, list) and any(isinstance(entry, dict) and entry.get("hooks") for entry in entries)})
    plugins = {**part(user, "enabledPlugins"), **part(local, "enabledPlugins")}
    on = sorted(name for name, state in plugins.items() if state is True)
    if not events and not on:
        return NO_AGENT_PARTS
    count = lambda group, word: f"{len(group)} {word}{'' if len(group) == 1 else 's'}"  # noqa: E731
    if names:
        return AGENT_PARTS.format(found=" and ".join(f"{count(group, word)} ({', '.join(group)})" for group, word in (
            (events, "hook event"), (on, "plugin")) if group))
    return AGENT_COUNTS.format(found=" and ".join(
        ([f"hooks for {count(events, 'event')}"] if events else []) + ([count(on, "plugin")] if on else [])))


def take(source):
    """Copy the CV file of the user into the folder of the documents. It gives the path of the copy."""
    _guarded()
    source = settings.given(source)
    if not os.path.isfile(source) and shutil.which("wslpath"):  # a path in the form of Windows
        done = subprocess.run(["wslpath", "-u", source], capture_output=True, text=True)
        source = done.stdout.strip() or source
    if not os.path.isfile(source):
        raise StartError("no file at this path: give the full path of the CV file")
    target = os.path.join(settings.path("documents"), os.path.basename(source))
    try:
        with open(source, "rb") as f:
            content = f.read()
        if os.path.exists(target):
            with open(target, "rb") as f:
                if f.read() != content:
                    raise StartError("a file with this name is in the folder of the documents already, with another content: give the file another name")
            return target
        os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
        with open(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(content)
    except OSError as problem:
        raise StartError(f"the file cannot be copied ({type(problem).__name__})") from None
    return target


def _text(source):
    """The text of the source: of a file when the source names one, if not the source itself."""
    place = settings.given(source)
    if not os.path.isfile(place):
        return source
    source = place
    kind = os.path.splitext(source)[1].lower()
    try:
        if kind == ".docx":
            with zipfile.ZipFile(source) as f:
                # the end of a paragraph is the end of a line: a later check compares the lines
                return re.sub(r"<[^>]+>", " ", f.read("word/document.xml").decode("utf-8").replace("</w:p>", "\n"))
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


def language(text):
    """The language of a text, or None when its common words name none of the languages of regions/ clearly."""
    folder, lists = os.path.join(settings.path("repo"), "regions"), {}
    for place in ("language-words.json", *(os.path.join(name, "region.json") for name in sorted(os.listdir(folder)))):
        try:
            with open(os.path.join(folder, place), encoding="utf-8") as f:
                lists.update(json.load(f).get("language_words", {}))
        except OSError:  # a file of the folder is no pack
            continue
    words = re.findall(r"[^\W\d_]+", text.casefold())
    share = {name: sum(word in common.casefold().split() for word in words) / max(len(words), 1) for name, common in lists.items()}
    best, second = sorted(share, key=share.get, reverse=True)[:2]
    # A CV of short lists has fewer common words than other texts: a clear lead over the next language is asked too.
    # Spanish shares most common words with Portuguese and has none of these letters.
    return best if share[best] >= max(0.12, 2 * share[second]) and (best != "Portuguese" or re.search("[ãõç]", text.casefold())) else None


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
            new = not _has_repo()
            repo()
            if new:
                import run_metrics  # only here: the other commands need no record of a session
                started = run_metrics.local(run_metrics.began())
                if started:  # in the zone of this computer, as the date of a search is
                    settings.set("setup-state.started", started.astimezone().isoformat(timespec="seconds"))
            print("the personal folder has its own repo and a local identity")
        elif args == ["system"]:
            _guarded()
            name = system()
            settings.set("computer.system", name)
            print(f"system: {name}")
        elif len(args) == 2 and args[0] == "take":
            print(f"copied: {take(args[1])}\nthe personal folder is here: {settings.path('my')}")
        elif args in (["agent"], ["agent", "names"]):
            print(agent(names=len(args) == 2))
        elif len(args) == 3 and args[0] == "script" and args[1] in ("cv", "language"):
            name = script(args[1], args[2])
            print(f"script: {name}")
            if args[1] == "cv" and name == text_script.LATIN:
                print(f"language: {language(_text(args[2])) or 'not known. Read the first lines of the text to name it'}")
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
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
