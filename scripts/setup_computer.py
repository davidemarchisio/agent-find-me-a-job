#!/usr/bin/env python3
"""The computer step of setup: the programs, the hooks, the allow rules, the backup folder, two tests.

Commands:
  setup_computer.py look [--no-admin] [FEATURE...]     find each program of the list, save its place, name what is missing
  setup_computer.py install [--no-admin] [FEATURE...]  run the installs for the user only, after the yes of the user. One
                                                       line for each install and one for a warning of its installer;
                                                       the raw output goes to the file install.log of my/logs/
  setup_computer.py hooks                              turn on the three hooks and prove it with a refused test message
  setup_computer.py rules                              show the allow rules by purpose
  setup_computer.py rules write                        write them into the local settings file, after the yes of the user
  setup_computer.py rules off                          remove them
  setup_computer.py backup FOLDER|none                 save the backup folder; it is outside this folder. A path in the
                                                       form of Windows (a drive letter first) is taken on WSL.
                                                       The tool scripts/backup.py makes the backups in it
  setup_computer.py pdf [LANGUAGE [TEXT]]              compile a test PDF in the language of the CV
  setup_computer.py browser                            start the search browser on a local test page

The list is scripts/dependencies.json. A FEATURE is a condition of that list: timer, sheet, pass-cli, herdr.
Installs need two approvals. The first is one admin line: `look` prints it, the user runs it, and no
command of this script runs it or any other command with admin rights. The second is the list of
installs for the user only: `install` runs it. With --no-admin, TeX Live for the user only is a part
of that second list, and no admin line is needed for LaTeX.

LANGUAGE is the name of the language, or its name for the LaTeX package babel. It is needed only when
the list has no entry for the language of the CV; then TEXT is a line in that language with its special
letters. With an entry, TEXT replaces the test line of the list.

Examples:
  setup_computer.py look --no-admin timer          no admin line, and the programs of the timer too
  setup_computer.py install --no-admin timer       the same words as the `look` before it
  setup_computer.py backup "D:/<folder>"           a folder outside this folder, here in the form of Windows
  setup_computer.py backup none                    no backup
  setup_computer.py pdf                            the language of the CV has an entry in the list
  setup_computer.py pdf Deutsch                    the language by its name
  setup_computer.py pdf icelandic "Þetta er próf"  a language with no entry: its name for babel, and a line in it

On Windows with no WSL each command stops. No output holds a value of the user.

Test: python3 scripts/test_setup_computer.py
"""
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import job_fetch  # noqa: E402
import latex_build  # noqa: E402
import settings  # noqa: E402
import setup_start  # noqa: E402
import system  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = ("pre-commit", "commit-msg", "pre-push")
HOOKS_FOLDER = ".githooks"
LOCAL = (".claude", "settings.local.json")
ADMIN_WORDS = ("sudo", "doas", "su", "pkexec")
NEVER = ("send", "submit", "account", "install", "push")  # no allow rule holds one of these words
BACKUP = "computer.backup_folder"
# An install writes only in the named places (scripts/write-places.json). The list gives pip and npm a flag
# for their caches; this variable stops the cache that npm makes in the temporary folder.
QUIET = {"NODE_DISABLE_COMPILE_CACHE": "1"}
NONE = "none"
INSTALL_LOG = "install.log"
WHOLE = f"The whole output is in the file {INSTALL_LOG} of the folder my/logs/"
NETWORK = (r"could not resolve|name resolution|network is unreachable|network error|connection (broken|refused|reset|error|timed out)"
           r"|timed out|newconnectionerror|certificate verify failed|ENOTFOUND|ETIMEDOUT|ECONNRE|EAI_AGAIN")
ERRORS = r"\b(error|failed|fatal)\b|ERR!|cannot|could not|not found"
WARNINGS = (r"missing dependencies|missing librar", r"\bwarn(ing)?\b")
WINDOWS = """Setup stops here: Windows with no WSL is not supported.
What to do: install the Windows Subsystem for Linux, open this folder in it, then type /setup again."""
MACOS = "macOS: this system is built, not tested. Ask the user before you go on."
TRAILER = "a test message\n\nCo-authored-by: Claude <test@test.invalid>\n"
PAGE_WORD = "Testseite"
IDENTITY = "".join("\\newcommand{\\person%s}{%s}\n" % (part, "Setup Test" if part == "name" else "")
                   for part in ("name", "street", "postcode", "city", "phone", "email"))


class ComputerError(Exception):
    """A problem of the computer step. The text never holds a value."""


def _data(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


def _system():
    """The system. Windows stops each command."""
    try:
        name = settings.get("computer.system")
    except settings.SettingsError:
        name = setup_start.system()
    if name == "windows":
        raise ComputerError(WINDOWS)
    return name


def _texlive():
    return os.path.join(os.path.expanduser("~"), _data("dependencies.json")["texlive_user"]["folder"])


def find(program, at_least=None):
    """The place of a program: on the search path, or where an install for the user only puts it. One that is older
    than at_least does not count."""
    repo = settings.path("repo")
    places = [os.path.join(repo, ".venv", "bin"), os.path.join(repo, "node_modules", ".bin"),
              *sorted(glob.glob(os.path.join(_texlive(), "tl", "bin", "*")))]
    found = (shutil.which(program), shutil.which(program, path=os.pathsep.join(places)))
    return next((place for place in found if place and (not at_least or system.new_enough(place, at_least))), None)


def _there(entry):
    """The place of the program of an entry, True for an entry with a test command that passes, or None."""
    if "file" in entry:  # a program of LaTeX that works only with this file of a package
        return find(entry["program"]) if _has_language(entry) else None
    if "test" not in entry:
        return find(entry["program"], entry.get("at_least"))
    try:
        done = subprocess.run(entry["test"], cwd=settings.path("repo"), capture_output=True, stdin=subprocess.DEVNULL)
    except OSError:
        return None
    return True if done.returncode == 0 else None


def _wanted(entries, features):
    return [entry for entry in entries if entry["when"] == "always" or entry["when"] in features]


def language(name=None):
    """The entry of the list for the language of the CV, or None when the list has none."""
    if name is None:
        try:
            name = settings.get("profile.document_language")
        except settings.SettingsError:
            return None
    name = name.strip().lower()
    return next((entry for entry in _data("dependencies.json")["languages"]
                 if name in entry["names"] or name == entry["babel"]), None)


def _has_language(entry):
    """LaTeX has the file of an entry. For a language the data of babel are enough: the style uses them (cvstyle.sty)."""
    tool = find("kpsewhich")
    names = [entry["file"], *([f"babel-{entry['babel']}.tex"] if "babel" in entry else [])]
    return bool(tool) and any(subprocess.run([tool, name], capture_output=True, stdin=subprocess.DEVNULL).returncode == 0
                              for name in names)


def _unique(words):
    return list(dict.fromkeys(words))


def _admin_lines(missing, tongue, manager, own_tex):
    """The lines that the user runs for the missing programs of the system, and what has no line.

    own_tex: TeX Live for the user only is installed in this run, so no line names a part of LaTeX.
    tongue: the entry of the language of the CV, when its LaTeX package is missing."""
    programs = [entry for entry in missing if not (own_tex and entry.get("tex"))]
    key = {"apt-get": "apt", "brew": "brew"}.get(manager)
    names = [word for entry in programs for word in ([entry[key]] if key and entry.get(key) else [])]
    no_line = [entry["program"] for entry in programs if not (key and entry.get(key))]
    if tongue and not own_tex:
        if key == "apt" and tongue.get("apt"):
            names.append(tongue["apt"])
        elif not any(entry.get("tex") for entry in programs):  # a full install of LaTeX brings each language
            no_line.append(f"the LaTeX package of the language of the CV ({tongue['collection']} of TeX Live)")
    if not names:
        return [], no_line
    start = _data("dependencies.json")["admin"][manager]
    if key == "apt":
        return [f"{start} {' '.join(_unique(' '.join(names).split()))}"], no_line
    casks = _unique(name.split()[1] for name in names if name.startswith("--cask "))
    plain = _unique(name for name in names if not name.startswith("--cask "))
    return ([f"{start} {' '.join(plain)}"] if plain else []) + [f"{start} --cask {cask}" for cask in casks], no_line


def _texlive_lines(tongue):
    collection = tongue["collection"] if tongue else ""
    return [line.replace("{collection}", collection).rstrip() for line in _data("dependencies.json")["texlive_user"]["lines"]]


def _installs(features, no_admin, tongue):
    """The installs for the user only that are still missing, as (program, commands). A command is a list or a shell line."""
    found = []
    if no_admin and not find("pdflatex"):
        found.append(("TeX Live for the user only", _texlive_lines(tongue)))
    seen = []  # two installs share a command, or one holds each word of another: it is shown and run once
    for entry in _wanted(_data("dependencies.json")["user"], features):
        if not _there(entry):
            found.append((entry["program"], [command for command in entry["commands"]
                                             if not any(set(_words(command)) <= set(_words(one)) for one in seen)]))
            seen += entry["commands"]
    return found


def _words(command):
    return _shown(command).split()


def _shown(command):
    return command if isinstance(command, str) else " ".join(command)


def look(features=(), no_admin=False):
    """Find each program, save its place, and give the lines of the screen."""
    kind = _system()
    setup_start._guarded()
    listed = _data("dependencies.json")
    lines = [MACOS] if kind == "macos" else []
    found, missing = [], []
    for entry in _wanted(listed["programs"], features):
        place = _there(entry)
        (found if place else missing).append(entry)
        if isinstance(place, str):
            settings.set(f"computer.tools.{entry['program']}", place)
    for entry in _wanted(listed["user"], features):
        place = _there(entry)
        if isinstance(place, str):
            settings.set(f"computer.tools.{entry['program']}", place)
        if place:
            found.append(entry)
        elif entry.get("at_least") and find(entry["program"]):
            lines.append(f"{entry['program']}: the one on this computer is older than version {entry['at_least']}, which this system "
                         "needs. The install of approval 2 is for this folder only: a program of the user stays as it is")
    tongue = language()
    tex_there = not any(entry.get("tex") for entry in missing)
    need_language = bool(tongue) and not (tex_there and _has_language(tongue))
    lines.append("found: " + (", ".join(entry["program"] for entry in found) or "none"))
    if tongue is None:
        lines.append("the list has no LaTeX package for the language of the CV, or that language is not saved yet: "
                     "run `pdf LANGUAGE TEXT` with the name of the language for babel. When that test fails, "
                     "the user installs the language package of TeX Live")
    manager = next((name for name in listed["admin"] if shutil.which(name)), None)
    own_tex = no_admin and not find("pdflatex")
    admin, no_line = _admin_lines(missing, tongue if need_language else None, manager, own_tex)
    user = _installs(features, no_admin, tongue)
    if not admin and (no_line or user):  # the screen has two groups: a group with no line says so
        lines.append("approval 1, the admin line: not needed")
    if admin:
        lines.append("approval 1, the admin line. The user runs it in a terminal. Setup never runs it:")
        lines += [f"  {line}" for line in admin]
        if not find("pdflatex") and not no_admin:
            lines.append("  with no admin rights: run `look --no-admin`. TeX Live is then installed for the user only")
    if no_line:
        lines.append("missing, and this list has no install line for it on this system. The user installs it "
                     "with the package manager of the system or from the site of the program: " + ", ".join(no_line))
    if user:
        lines.append("approval 2, the installs for the user only. After the yes, run `install` with the same arguments:")
        lines += [f"  {_shown(command)}" for _, commands in user for command in commands]
    elif admin or no_line:
        lines.append("approval 2, the installs for the user only: not needed")
    if not (admin or no_line or user):
        lines.append("missing: none")
    return lines


def _no_admin_rights(command):
    words = re.split(r"[\s;&|()'\"`]+", _shown(command))
    if any(os.path.basename(word) in ADMIN_WORDS for word in words):
        raise ComputerError("an install of the list asks for admin rights: setup does not run it")


def install(features=(), no_admin=False, run=None):
    """Run each install for the user only that is still missing. It gives the lines and the count of failures."""
    _system()
    setup_start._guarded()
    run = run or subprocess.run
    lines, failed, warned = [], 0, False
    os.makedirs(settings.path("logs"), exist_ok=True)
    with open(os.path.join(settings.path("logs"), INSTALL_LOG), "wb+", buffering=0) as log:
        for program, commands in _installs(features, no_admin, language()):
            code, begin = 0, log.tell()
            for command in commands:
                _no_admin_rights(command)
                argv = ["sh", "-c", command] if isinstance(command, str) else command
                try:
                    code = run(argv, cwd=settings.path("repo"), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                               env={**os.environ, **QUIET}).returncode
                except OSError:
                    code = 1
                if code:
                    break
            failed += bool(code)
            log.seek(begin)
            said = [line.strip(" \t║") for line in log.read().decode("utf-8", "replace").splitlines()]
            lines.append(f"FAILED: {program}. {WHOLE}" if code else f"installed: {program}")
            # the line that names what is missing says more than the first line with the word "warning"
            warning = next((line for word in WARNINGS for line in said if re.search(word, line, re.I)), None)
            if code:
                spoken = [line for line in said if line]
                why = next((line for word in (NETWORK, ERRORS) for line in reversed(spoken) if re.search(word, line, re.I)),
                           spoken[-1] if spoken else "")
                if why:
                    lines.append(f"  the installer said: {why[:200]}")
                if re.search(NETWORK, why, re.I):
                    lines.append("  this looks like a fault of the network: test your connection, then run the install again")
            if warning and not code:
                warned = True
                lines.append(f"  a warning of the installer: {warning[:200]}")
    if warned:
        lines.append("You need to do nothing about a warning. A later part of this step starts the search browser: if a library is "
                     f"missing, that part names the one line to run. {WHOLE}")
    return lines or ["nothing to install"], failed


def _git(*args):
    return subprocess.run(["git", "-C", settings.path("repo"), *args], capture_output=True, text=True, stdin=subprocess.DEVNULL)


def hooks():
    """Turn on the hooks of this folder and prove that git runs them. It gives the lines of the report."""
    _system()
    repo = settings.path("repo")
    for name in HOOKS:
        if not os.access(os.path.join(repo, HOOKS_FOLDER, name), os.X_OK):
            raise ComputerError(f"the hook {name} is missing or cannot run")
    if _git("config", "--local", "core.hooksPath", HOOKS_FOLDER).returncode:
        raise ComputerError("git did not save the setting of the hooks")
    lines = [f"hook {name}: on" for name in HOOKS]
    version = tuple(map(int, re.findall(r"\d+", _git("--version").stdout)[:2]))
    if version < (2, 36):
        return lines + ["not proven: this git is older than 2.36 and cannot run one hook alone"]
    with tempfile.TemporaryDirectory() as folder:
        message = os.path.join(folder, "message")
        with open(message, "w", encoding="utf-8") as f:
            f.write(TRAILER)
        if _git("hook", "run", "commit-msg", "--", message).returncode == 0:
            raise ComputerError("the hooks are set, and git did not refuse the test message")
    return lines + ["proven: git refused a test message with a co-author trailer"]


def _rules():
    purposes = _data("allow-rules.json")["purposes"]
    return purposes, [rule for purpose in purposes for rule in purpose["rules"]]


def _local():
    """The local settings file of Claude Code in this folder: (its path, its content)."""
    target = os.path.join(settings.path("repo"), *LOCAL)
    if not os.path.exists(target):
        return target, {}
    try:
        with open(target, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("permissions", {}), dict) \
            or not isinstance(data.get("permissions", {}).get("allow", []), list):
        raise ComputerError("the local settings file of Claude Code cannot be read: it is not changed")
    return target, data


def rules(act=None):
    """Show the allow rules, write them, or remove them. It gives the lines of the screen."""
    purposes, shipped = _rules()
    if act is None:
        return [line for purpose in purposes for line in (f"{purpose['purpose']}:", *(f"  {rule}" for rule in purpose["rules"]))]
    target, data = _local()
    allow = data.get("permissions", {}).get("allow", [])
    gone = act == "off" and os.path.exists(target) and not [rule for rule in allow if rule not in shipped] \
        and data in ({}, {"permissions": {"allow": allow}})
    if act == "write":
        data.setdefault("permissions", {})["allow"] = allow + [rule for rule in shipped if rule not in allow]
    else:
        kept = [rule for rule in allow if rule not in shipped]
        if kept:
            data["permissions"]["allow"] = kept
        elif "permissions" in data:
            data["permissions"].pop("allow", None)
            if not data["permissions"]:
                del data["permissions"]
    if data:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
    elif gone:
        os.remove(target)
    if act == "write":
        return [f"written: {len(shipped)} allow rules. To remove them: /setup permissions off"]
    return ["removed: the allow rules of this system" + (". The local settings file held nothing else and is gone" if gone else "")]


def _inside(folder, outer):
    return os.path.commonpath([folder, outer]) == outer


def backup(place):
    """Save the backup folder, or "none". It gives the lines of the screen."""
    _system()
    setup_start._guarded()
    if place == NONE:
        settings.set(BACKUP, NONE)
        return ["saved: no backup folder",
                "WARNING: with no backup, a broken disk or a deleted personal folder loses the CV, the applications and the tracker"]
    if re.match(r"[A-Za-z]:[\\/]", place):  # a path in the form of Windows: WSL has the program that changes it
        done = subprocess.run(["wslpath", "-u", place], capture_output=True, text=True) if shutil.which("wslpath") else None
        if not done or done.returncode:
            raise ComputerError("a path in the form of Windows is read on WSL only: give the path in the form of Linux")
        place = done.stdout.strip()
        if not place:  # an empty path would become this folder
            raise ComputerError("the program wslpath gave no path for this path of Windows: give the path in the form of Linux")
    folder = os.path.realpath(os.path.expanduser(place))
    if not os.path.isdir(folder):
        raise ComputerError("the backup folder is not there: the user makes it first")
    if any(_inside(folder, os.path.realpath(settings.path(name))) for name in ("repo", "my")):
        raise ComputerError("the backup folder must be outside this folder and outside the personal folder")
    settings.set(BACKUP, folder)
    return [f"saved: {BACKUP}",
            f"say to the user in one sentence that this folder is saved, with its full path: python3 scripts/settings.py get {BACKUP}",
            "say to the user: the first daily or weekly search of a day makes one backup of the personal folder there, as one "
            "ZIP file. The newest 7 stay",
            "say to the user: the file is not encrypted, and it holds the CV and the applications. A folder of a cloud service "
            "sends them to that service"]


def pdf(name=None, text=None):
    """Compile a test PDF in the language of the CV, with the letters of that language. It gives the language."""
    _system()
    tongue, text = language(name), " ".join((text or "").split())
    if not tongue and not (name and text):
        raise ComputerError("the list has no entry for the language of the CV: give the name of the language for babel, and a line of text in it")
    babel, sample = (tongue["babel"], text or tongue["sample"]) if tongue else (name, text)
    if not latex_build.WORD.fullmatch(babel):
        raise ComputerError("the name of the language for babel is one word in small letters")
    sample = " ".join(sample.split())
    document = "\\documentclass[11pt]{article}\n\\usepackage{cvstyle_v2}\n\\begin{document}\n%s\n\\end{document}\n" % latex_build.escape(sample)
    tool = find("pdflatex")
    if not tool:
        raise ComputerError("pdflatex is not installed")
    with tempfile.TemporaryDirectory() as folder:
        # The style reads the name and the contact data of the person: the test gives it a stand-in with no value.
        for file, content in (("test.tex", document), ("identity.tex", IDENTITY)):
            with open(os.path.join(folder, file), "w", encoding="utf-8") as f:
                f.write(content)
        env = {**os.environ, "TEXINPUTS": os.pathsep.join([folder, latex_build.LATEX, ""])}
        done = subprocess.run([tool, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "-jobname", "test",
                               rf"\def\regionlanguage{{{babel}}}\input{{test.tex}}"],
                              cwd=folder, env=env, capture_output=True, stdin=subprocess.DEVNULL)
        log = ""
        if os.path.exists(os.path.join(folder, "test.log")):
            with open(os.path.join(folder, "test.log"), encoding="utf-8", errors="replace") as f:
                log = f.read()
        if done.returncode or not os.path.exists(os.path.join(folder, "test.pdf")):
            reason = re.search(r"^! (?:LaTeX|Package \w+) Error: ([^\n]*)", log, re.M)
            raise ComputerError("the test PDF did not compile" + (f": {reason.group(1)}" if reason else ""))
        if latex_build.MISSING.search(log):
            raise ComputerError("the test PDF has a missing character: the font has no such letter")
        reader = find("pdftotext")
        if not reader:
            raise ComputerError("pdftotext is not installed")
        shown = subprocess.run([reader, os.path.join(folder, "test.pdf"), "-"], capture_output=True, stdin=subprocess.DEVNULL)
        if latex_build._fold(sample) not in latex_build._fold(shown.stdout.decode("utf-8", "replace")):
            raise ComputerError("the text of the test PDF does not hold each letter of the test line")
    return babel


def browser(read=job_fetch.crawl4ai):
    """Start the search browser on a local page. No request leaves the computer."""
    _system()
    tool = find("crwl")
    if not tool:
        raise ComputerError("the search browser is not installed: run `look`")
    with tempfile.TemporaryDirectory() as folder:
        page = os.path.join(folder, "page.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write(f"<html><body><h1>{PAGE_WORD}</h1><p>a local page of setup</p></body></html>\n")
        try:
            status, _, text = read("file://" + page, tool=tool)
        except OSError:
            status, text = None, ""
    if status != 200 or PAGE_WORD not in text:
        raise ComputerError("the search browser did not start, or it did not read the local test page. On Linux it can "
                            "need libraries of the system: the user runs `.venv/bin/playwright install-deps` in a "
                            "terminal. That command asks for admin rights, so setup never runs it")


def _options(args):
    """(the features, no admin) of the arguments of look and install. ValueError for an unknown one."""
    listed = _data("dependencies.json")
    known = {entry["when"] for entry in (*listed["programs"], *listed["user"])} - {"always"}
    features = [arg for arg in args if arg != "--no-admin"]
    if not known.issuperset(features):
        raise ValueError
    return features, "--no-admin" in args


def _passed(mark):
    """Save the day on which a part of the step passed: the state of the step reads it (scripts/setup_state.py)."""
    settings.set("setup-state." + mark, datetime.date.today().isoformat())


def main(args):
    command, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if command == "look":
            print("\n".join(look(*_options(rest))))
        elif command == "install":
            lines, failed = install(*_options(rest))
            print("\n".join(lines))
            if failed:
                return 1
        elif command == "hooks" and not rest:
            print("\n".join(hooks()))
            _passed("hooks_on")
        elif command == "rules" and rest in ([], ["write"], ["off"]):
            _system()
            print("\n".join(rules(*rest)))
        elif command == "backup" and len(rest) == 1:
            print("\n".join(backup(rest[0])))
        elif command == "pdf" and len(rest) <= 2:
            print(f"passed: the test PDF compiles in the language {pdf(*rest)} with no missing character")
            _passed("pdf_tested")
        elif command == "browser" and not rest:
            browser()
            print("passed: the search browser starts")
            _passed("browser_tested")
        else:
            raise ValueError
    except ValueError:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    except (ComputerError, setup_start.StartError, settings.SettingsError) as error:
        print(f"setup: {error}", file=sys.stderr)
        return 1
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"setup: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
