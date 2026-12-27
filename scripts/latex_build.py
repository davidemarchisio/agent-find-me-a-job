#!/usr/bin/env python3
"""The one compile script: a .tex file of the personal folder becomes a checked PDF.

    latex_build.py compile FILE [--pages N]   compile twice with pdfLaTeX, then check
    latex_build.py escape                     the text of stdin with each special character escaped

LaTeX searches in this order: the folder of the file, the personal folder, latex/ of the
repo. So a .tex file names a style, identity.tex and a section with no path, and it
compiles from any folder. A section of the personal folder wins over the empty one of latex/.

The first region pack of the profile sets the paper size, the language, the date format, the
section order and the page limits: the script gives them to LaTeX as commands, and writes no file.

The checks, after the second run:
- the page count is a limit: a document with fewer pages passes. The limit is --pages,
  or the entry of the region for the name of the file (page_limits: cv, cover-letter);
- no character is missing in a font. The script never replaces a character;
- the text of the PDF can be read: each page has words, and the name of the person is in it.

The PDF is written beside the .tex file. Exit 0: the PDF passed. Exit 1: it did not. After a compile
or a check that failed, no PDF stays, and the log of LaTeX stays beside the .tex file. A problem that
is found before the compile (the name of the file, the page limit, a value of the region, a missing
program) leaves each file as it is. Exit 2: the call is wrong.
"""
import datetime
import os
import re
import shutil
import subprocess
import sys
import unicodedata

sys.dont_write_bytecode = True
import settings  # noqa: E402

LATEX = os.path.join(settings.ROOT, "latex")
SPECIAL = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
    "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    '"': r"\textquotedbl{}",  # with some languages LaTeX reads this sign as the start of a short form
}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.tex")
WORD = re.compile(r"[a-z][a-z0-9_-]*")
PAGES = re.compile(r"Output written on .*\((\d+) pages?", re.S)
SECTIONS = ["summary", "experience", "education", "skills"]  # the order when the region names none
MISSING = re.compile(r"Missing character: There is no (\S+) ")


class Problem(Exception):
    """The document did not pass. The text names the check."""


def escape(text):
    """The text with each special character of LaTeX escaped."""
    return "".join(SPECIAL.get(sign, sign) for sign in text)


def _region(pack, field, default):
    """A value of the region. The pack is a name, or the values themselves when the user has no pack yet."""
    if isinstance(pack, dict):
        for name in field.split("."):
            pack = pack.get(name) if isinstance(pack, dict) else None
        return default if pack in settings.EMPTY else pack
    try:
        return settings.get(".".join(("region", pack, field)))
    except settings.SettingsError:
        return default


def _tool(name):
    try:
        tool = settings.get("computer.tools." + name)
    except settings.SettingsError:
        tool = name
    if not shutil.which(tool):
        raise Problem(f"the program is not installed, or computer.tools names a wrong place: {name}")
    return tool


def sections_of(pack):
    """The sections that the command \\cvsections of the style loads, in their order."""
    sections = _region(pack, "section_order", SECTIONS)
    try:  # a person with little work history: training comes first (scripts/setup_interview.py)
        early = [name for name in settings.get("profile.early_sections") if name in sections and name != "experience"]
    except settings.SettingsError:
        early = []
    if early and "experience" in sections:
        rest = [name for name in sections if name not in early]
        sections = rest[:rest.index("experience")] + early + rest[rest.index("experience"):]
    return sections


def region_commands(pack, today=None):
    """The commands that give LaTeX the values of the region."""
    paper = _region(pack, "paper", "a4")
    language = _region(pack, "latex_language", "english")
    sections = sections_of(pack)
    date = (today or datetime.date.today()).strftime(_region(pack, "date_format", "%Y-%m-%d"))
    if paper not in settings.PAPERS:
        raise Problem("the paper of the region must be one of: " + ", ".join(settings.PAPERS))
    if not all(isinstance(word, str) and WORD.fullmatch(word) for word in (language, *sections)):
        raise Problem("the language and each section of the region must be one word in small letters")
    values = {"regionpaper": paper + "paper", "regionlanguage": language,
              "regionsections": ",".join(sections), "regiondate": escape(date)}
    return "".join(rf"\def\{name}{{{value}}}" for name, value in values.items())


def _fold(text):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text).casefold())


def check_text(pdf, name):
    """The text of each page can be read, and it holds the name."""
    shown = subprocess.run([_tool("pdftotext"), pdf, "-"], capture_output=True, stdin=subprocess.DEVNULL)
    pages = shown.stdout.decode("utf-8", "replace").split("\f")[:-1]
    if shown.returncode or not pages or not all(re.search(r"[^\W\d_]{3}", page) for page in pages):
        raise Problem("a page of the PDF has no text that can be read")
    if _fold(name) not in _fold("".join(pages)):
        raise Problem("the text of the PDF does not hold the name of the person")


def build(tex, pages=None, region=None):
    """Compile the file twice and check the PDF. Returns (the PDF, its page count).

    region: the values of a region, for the CV step of setup when the user has no pack yet."""
    folder, name = os.path.split(os.path.abspath(tex))
    if not NAME.fullmatch(name) or not os.path.isfile(os.path.join(folder, name)):
        raise Problem("not a .tex file with a plain name (letters, digits, dot, hyphen)")
    job = name[:-4]
    pack = region if region is not None else settings.get("profile.regions")[0]
    limit = pages if pages is not None else _region(pack, "page_limits." + job, None)
    if not re.fullmatch(r"[1-9]\d{0,2}", str(limit)):
        raise Problem(f"no page limit: give --pages, or set region.<pack>.page_limits.{job}")
    places = [folder, settings.path("my"), LATEX]
    if any(os.pathsep in place for place in places):
        raise Problem("LaTeX cannot search in a folder with this sign in its path: " + os.pathsep)
    env = {**os.environ, "TEXINPUTS": os.pathsep.join([*places, ""])}  # the empty entry: the folders of LaTeX itself
    command = [_tool("pdflatex"), "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape",
               "-jobname", job, region_commands(pack) + rf"\input{{{name}}}"]
    base = os.path.join(folder, job)
    try:
        count = _checked_pdf(command, folder, env, base, limit)
    except (Problem, settings.SettingsError):
        _remove(base, ".pdf")  # a PDF that did not pass, or an older one, must not stay beside the file
        raise
    finally:
        _remove(base, ".aux", ".out")
    _remove(base, ".log")
    return base + ".pdf", count


def _remove(base, *ends):
    for end in ends:
        if os.path.exists(base + end):
            os.remove(base + end)


def _checked_pdf(command, folder, env, base, limit):
    """Run LaTeX twice and make each check. Returns the page count."""
    for _ in range(2):  # the second run gets the references and the page numbers right
        done = subprocess.run(command, cwd=folder, env=env, capture_output=True, stdin=subprocess.DEVNULL)
        if done.returncode:
            raise Problem(f"LaTeX stopped with an error, read the lines with '!' in {base}.log")
    with open(base + ".log", encoding="utf-8", errors="replace") as f:
        log = f.read()
    missing = sorted(set(MISSING.findall(log)))
    if missing:
        raise Problem("the font has no such character: " + " ".join(missing))
    count = PAGES.search(log)
    if not count:
        raise Problem(f"LaTeX wrote no PDF, read {base}.log")
    if int(count.group(1)) > int(limit):
        raise Problem(f"{count.group(1)} pages, the limit is {limit}: cut text")
    check_text(base + ".pdf", settings.get("profile.person.name"))
    return int(count.group(1))


def main(args):
    if args == ["escape"]:
        sys.stdout.write(escape(sys.stdin.read()))
        return 0
    if len(args) in (2, 4) and args[0] == "compile" and (len(args) == 2 or args[2] == "--pages"):
        try:
            pdf, count = build(args[1], args[3] if len(args) == 4 else None)
        except (Problem, settings.SettingsError) as problem:
            print(f"not passed: {problem}", file=sys.stderr)
            return 1
        print(f"passed: {pdf}, pages: {count}")
        return 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
