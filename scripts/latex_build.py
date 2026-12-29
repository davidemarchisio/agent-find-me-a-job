#!/usr/bin/env python3
"""The one compile script: a .tex file of the personal folder becomes a checked PDF.

    latex_build.py compile FILE [--pages N]   compile twice with pdfLaTeX, then check
    latex_build.py own NAME                   copy the shared file latex/NAME to the folder latex of the personal folder,
                                              for a change of the look for one user. A copy that is there is kept
    latex_build.py template NAME              print the path of the template to copy: the own file of the personal
                                              folder when it is there, if not the shared file of latex/
    latex_build.py escape                     the text of stdin with each special character escaped
    latex_build.py named FOLDER --company "..." --role "..."
                                              copy cv.pdf and cover-letter.pdf of the folder of an application to
                                              the names that an employer gets, and print the path of each copy

LaTeX searches in this order: the folder of the file, the folder latex of the personal folder,
the personal folder, latex/ of the repo. So a .tex file names a style, identity.tex and a section
with no path, and it compiles from any folder. A section of the personal folder wins over the empty
one of latex/. A style or a template in the folder latex of the personal folder is used in place of
the shared file with the same name: the look of one user is changed there, never in latex/ of the
repo, so an update keeps it. The compile says which own files it used.

The first region pack of the profile sets the paper size, the language, the date format, the
section order and the page limits: the script gives them to LaTeX as commands, and writes no file.
A pack that names no language gets the language of the CV of the user (profile.document_language).
It also says if the header shows the street and the postcode: only when the rule photo_personal_data
of the pack has the value address = full. A pack can name the last line of a CV for each language of a CV
(cv_closing_line), such as the consent to the use of the personal data: the command \\cvclosing prints it.

The checks, after the second run:
- the page count is a limit: a document with fewer pages passes. The limit is --pages,
  or the entry of the region for the name of the file (page_limits: cv, cover-letter). A pack with
  no entry for the CV sets no limit for it: the pack for Germany is one. The master CV, cv.tex in
  the personal folder, has no limit of a pack: it holds the whole career;
- no character is missing in a font. The script never replaces a character;
- the text of the PDF can be read: each page has words, and the name of the person is in it.

The PDF is written beside the .tex file. Exit 0: the PDF passed. Exit 1: it did not. After a compile
or a check that failed, no PDF stays, and the log of LaTeX stays beside the .tex file. A problem that
is found before the compile (the name of the file, the page limit, a value of the region, a missing
program) leaves each file as it is. Exit 2: the call is wrong.

The name that an employer gets: `named` copies cv.pdf to CV_<person>_<employer>_<role>.pdf and
cover-letter.pdf to <letter>_<person>_<employer>_<role>.pdf, in the same folder. <letter> is the word for a
letter in the language of the letter (LETTERS), and Cover_Letter for each other language. A part holds only
letters and digits, with the sign _ between two words, and 40 characters at most: no sign that a file
system refuses stays. The plain files stay: the compile and the check of an application use them.
A compile that passes copies its PDF over each named copy of that document in the folder, and says so:
after a correction, no second run of `named` is needed.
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
NO_LIMIT = "999"  # the page limit of a CV when the pack names none
MISSING = re.compile(r"Missing character: There is no (\S+) ")
PLAIN = {"cv.pdf": "CV", "cover-letter.pdf": "Cover_Letter"}  # the PDF of a document, and the start of its sent name
# The start of the sent name of a letter in another language: the name of the language for the package babel.
LETTERS = {"ngerman": "Anschreiben", "naustrian": "Anschreiben", "nswissgerman": "Anschreiben",
           "italian": "Lettera_di_presentazione", "french": "Lettre_de_motivation", "spanish": "Carta_de_presentación",
           "portuguese": "Carta_de_apresentação", "brazilian": "Carta_de_apresentação", "dutch": "Motivatiebrief"}
STARTS = {"cv.pdf": ("CV",), "cover-letter.pdf": ("Cover_Letter", *sorted(set(LETTERS.values())))}
OWN_LANGUAGE = re.compile(r"(?m)^[^%\n]*\\newcommand\{\\documentlanguage\}\{([a-z]+)\}")  # the line of the templates


USED = []  # the own files of the personal folder that the last compile read, as names below its folder latex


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


def language_of(pack):
    """The language of the documents of a region, as babel names it: the value of the pack, or the language of
    the CV of the user when the pack names none (a setup of an older version saved none for a shipped pack)."""
    import setup_computer  # here: that file needs this one
    return _region(pack, "latex_language", None) or (setup_computer.language() or {}).get("babel", "english")


def region_commands(pack, today=None):
    """The commands that give LaTeX the values of the region."""
    paper = _region(pack, "paper", "a4")
    language = language_of(pack)
    sections = sections_of(pack)
    date = (today or datetime.date.today()).strftime(_region(pack, "date_format", "%Y-%m-%d"))
    if paper not in settings.PAPERS:
        raise Problem("the paper of the region must be one of: " + ", ".join(settings.PAPERS))
    if not all(isinstance(word, str) and WORD.fullmatch(word) for word in (language, *sections)):
        raise Problem("the language and each section of the region must be one word in small letters")
    # the header shows the street and the postcode only when the rule of the region asks for the full address
    asked = _region(pack, "rules.photo_personal_data", {}).get("values", {}).get("address")
    values = {"regionpaper": paper + "paper", "regionlanguage": language,
              "regionsections": ",".join(sections), "regiondate": escape(date),
              "regionaddress": "full" if asked == "full" else "city"}
    closing = _region(pack, "cv_closing_line", {})
    if not all(WORD.fullmatch(name) and isinstance(line, str) for name, line in closing.items()):
        raise Problem("the last line of a CV has the name of its language for babel, in small letters, and one text")
    return "".join(rf"\def\{name}{{{value}}}" for name, value in values.items()) + "".join(
        rf"\expandafter\def\csname regionclosing-{name}\endcsname{{{escape(line)}}}" for name, line in closing.items())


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
    # a pack that names no limit for the CV sets none: a long career needs its pages. The master CV of the
    # personal folder holds the whole career: no limit of a pack holds for it
    master = os.path.join(folder, name) == os.path.abspath(settings.path("cv"))
    limit = pages if pages is not None else NO_LIMIT if master else _region(
        pack, "page_limits." + job, NO_LIMIT if job == "cv" else None)
    if not re.fullmatch(r"[1-9]\d{0,2}", str(limit)):
        raise Problem(f"no page limit: give --pages, or set region.<pack>.page_limits.{job}")
    places = [folder, settings.path("latex"), settings.path("my"), LATEX]
    if any(os.pathsep in place for place in places):
        raise Problem("LaTeX cannot search in a folder with this sign in its path: " + os.pathsep)
    env = {**os.environ, "TEXINPUTS": os.pathsep.join([*places, ""])}  # the empty entry: the folders of LaTeX itself
    command = [_tool("pdflatex"), "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "-recorder",
               "-jobname", job, region_commands(pack) + rf"\input{{{name}}}"]
    base = os.path.join(folder, job)
    try:
        count = _checked_pdf(command, folder, env, base, limit)
    except (Problem, settings.SettingsError):
        _remove(base, ".pdf")  # a PDF that did not pass, or an older one, must not stay beside the file
        raise
    finally:
        USED[:] = _own(base + ".fls")
        _remove(base, ".aux", ".out", ".fls")
    _remove(base, ".log")
    return base + ".pdf", count


def _own(record):
    """The files of the folder latex of the personal folder that LaTeX read, from its record of the run."""
    own = os.path.join(os.path.abspath(settings.path("latex")), "")
    try:
        with open(record, encoding="utf-8", errors="replace") as f:
            return sorted({line[6:].strip()[len(own):] for line in f if line.startswith("INPUT " + own)})
    except OSError:
        return []


def own(name):
    """Copy the shared file latex/NAME to the folder latex of the personal folder. Returns (the path, True when new)."""
    name = name.removeprefix("latex/")  # the name as the texts write it: latex/cv.tex
    shared, target = os.path.join(LATEX, name), os.path.join(settings.path("latex"), name)
    if os.path.basename(name) != name or not os.path.isfile(shared):
        raise Problem("no shared file of latex/ has this name: give the name of a style or a template, with its ending")
    if os.path.exists(target):
        return target, False
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(shared, target)
    return target, True


def template(name):
    """The path of the template to copy: the own one of the personal folder first."""
    name = name.removeprefix("latex/")
    for folder in (settings.path("latex"), LATEX):
        if os.path.basename(name) == name and os.path.isfile(os.path.join(folder, name)):
            return os.path.join(folder, name)
    raise Problem("no template has this name")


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


def _safe(text, most=40):
    """A part of a file name: the letters and the digits of the text, joined with the sign _, and cut."""
    return "_".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text)))[:most].strip("_")


def _letter(folder):
    """The start of the sent name of the letter of an application, in the language of that letter."""
    try:
        with open(os.path.join(folder, "cover-letter.tex"), encoding="utf-8") as f:
            own = OWN_LANGUAGE.search(f.read())
    except OSError:
        own = None
    try:
        language = own.group(1) if own else language_of(settings.get("profile.regions")[0])
    except (settings.SettingsError, IndexError):  # no pack yet
        language = "english"
    return LETTERS.get(language, PLAIN["cover-letter.pdf"])


def names(company, role, folder=None):
    """{plain name: the name that an employer gets} for the CV and the letter of one application. With the folder of
    the application, the name of the letter is in the language of the letter."""
    rest = [_safe(settings.get("profile.person.name")), _safe(company), _safe(role)]
    kinds = {**PLAIN, "cover-letter.pdf": _letter(folder)} if folder else PLAIN
    return {plain: "_".join(part for part in (kind, *rest) if part) + ".pdf" for plain, kind in kinds.items()}


def sent(name, plain):
    """True when the file name is the name of a copy of this plain PDF for an employer, in each language."""
    return any(name.startswith(start + "_") for start in STARTS.get(plain, ()))


def named(folder, company, role):
    """Copy each plain PDF of the folder of an application to a name with the person, the employer and the
    role. The plain file stays. It gives {plain name: new name} for each PDF that is there."""
    done = {plain: name for plain, name in names(company, role, folder).items() if os.path.isfile(os.path.join(folder, plain))}
    for plain, name in done.items():
        shutil.copyfile(os.path.join(folder, plain), os.path.join(folder, name))
    return done


def again(pdf):
    """After a compile: copy the PDF over each named copy of it in its folder. It gives the names of the copies.
    A document that was corrected after `named` has so no old copy with the name that an employer gets."""
    folder, plain = os.path.split(os.path.abspath(pdf))
    copies = sorted(name for name in os.listdir(folder) if name.endswith(".pdf") and sent(name, plain))
    for name in copies:
        shutil.copyfile(pdf, os.path.join(folder, name))
    return copies


def main(args):
    if args == ["escape"]:
        sys.stdout.write(escape(sys.stdin.read()))
        return 0
    args = [*args[:1], *map(settings.given, args[1:2]), *args[2:]]
    if len(args) == 6 and (args[0], args[2], args[4]) == ("named", "--company", "--role") and os.path.isdir(args[1]):
        try:
            done = named(args[1], args[3], args[5])
        except settings.SettingsError as problem:
            print(f"not copied: {problem}", file=sys.stderr)
            return 1
        if not done:
            print("not copied: no PDF of a CV or a letter is in the folder: compile the documents first", file=sys.stderr)
            return 1
        print("\n".join(os.path.join(os.path.abspath(args[1]), name) for name in done.values()))
        return 0
    if len(args) in (2, 4) and args[0] == "compile" and (len(args) == 2 or args[2] == "--pages"):
        try:
            pdf, count = build(args[1], args[3] if len(args) == 4 else None)
        except (Problem, settings.SettingsError) as problem:
            print(f"not passed: {problem}", file=sys.stderr)
            return 1
        print(f"passed: {pdf}, pages: {count}")
        for name in again(pdf):
            print(f"made again from this PDF: the named copy {name}")
        print("style: " + (f"own files of the personal folder, in place of the shared ones: {', '.join(USED)}"
                           if USED else "the shared files of the system"))
        return 0
    if len(args) == 2 and args[0] in ("own", "template"):
        try:
            if args[0] == "template":
                print(template(args[1]))
            else:
                path, new = own(args[1])
                print(f"{'copied' if new else 'kept, it was there'}: {path}. Each compile uses it in place of the shared file")
        except (Problem, settings.SettingsError) as problem:
            print(f"not done: {problem}", file=sys.stderr)
            return 1
        return 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    settings.helped(__doc__)
    sys.exit(main(sys.argv[1:]))
