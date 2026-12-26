#!/usr/bin/env python3
"""The checks of one application that a script can make: the files, the PDF, the counts, the phrases, the numbers.

    verify_application.py FOLDER    FOLDER is the folder of one application, below the applications folder

The limits come from the first region pack of the profile, never from this file. Each line of the output
is one result:

    passed:  the check found no problem
    FAILED:  the application is not ready, with the reason
    CHECK:   a script cannot decide this: the verifier reads the place and decides

The checks:
- files: the ad (ad.md), the CV (cv.tex) and the letter (cover-letter.tex) are in the folder;
- compile: scripts/latex_build.py makes each PDF, with its checks of the page limit, the fonts and the text;
- paper: each page of each PDF has the paper size of the region;
- sections: the CV loads each section file of the folder of the application: the order of the region names
  it, or the CV has a line \\input for it. A file that the CV does not load is not in the PDF;
- letter: the text between the two marks of the template has the count of paragraphs and of words of the
  rule letter_counts of the region. A region with no such values has no such check. No word of the
  template in capital letters is left. The line of a letter that passed gives both counts;
- phrases: the letter and the CV hold no phrase of the lists avoid_phrases and gap_phrases of the region.
  A phrase of offer_phrases is a CHECK: it is good only when the ad asks for that statement;
- numbers: each number in digits of the letter and of the tailored text is in the sections of the personal folder,
  in the facts file or in the ad. A number that is in none of them reads as invented. A number that is
  written as a word is not seen;
- years: each year of the experience section of the personal folder is in the tailored one. A missing
  year is a CHECK: an employment was removed, and the user must have said yes to that.

Exit 0: no line with FAILED. Exit 1: one or more. Exit 2: the call is wrong.
The script changes no file but the two PDF files, and it prints no text of a document but the phrase,
the number or the year that it found.
"""
import glob
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
import latex_build  # noqa: E402
import settings  # noqa: E402

AD, CV, LETTER = "ad.md", "cv.tex", "cover-letter.tex"
START, END = "%% letter text starts", "%% letter text ends"  # the marks of latex/cover-letter.tex
SIZES = {"a4": (595.28, 841.89), "letter": (612.0, 792.0)}  # in points, as pdfinfo prints them
LAYOUT = re.compile(r"\\(?:documentclass|usepackage|vspace|hspace|setlength|begin|end|input)\*?"
                    r"(?:\[[^\]]*\])?(?:\{[^{}]*\})*|\\\\(?:\[[^\]]*\])?")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
INPUT = re.compile(r"\\input\s*\{\s*(?:sections/)?([^{}/\s]+?)(?:\.tex)?\s*\}")
SIZE = re.compile(r"Page\s+\d+\s+size:\s+([\d.]+) x ([\d.]+) pts")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def plain(tex):
    """The text of a .tex file that a reader sees: no comment, no layout command, no command name."""
    text = re.sub(r"(?m)(?<!\\)%.*$", "", tex)
    text = LAYOUT.sub(" ", text)
    return re.sub(r"\\[A-Za-z]+\*?|[{}]", " ", text)


def words(text):
    return re.findall(r"[^\W_][\w'’.,-]*", text)  # a number is a word too


def fold(text):
    return " ".join(text.casefold().split())


def region(pack, field, default):
    try:
        return settings.get(".".join(("region", pack, field)))
    except settings.SettingsError:
        return default


def placeholders():
    """The words in capital letters that the template of the letter holds in place of a text."""
    lines = plain(read(os.path.join(latex_build.LATEX, LETTER))).splitlines()
    return [line.strip() for line in lines if re.fullmatch(r"\s*[A-Z][A-Z ]+", line)]


def letter_text(tex):
    """The text between the two marks, or None when a mark is missing."""
    if tex.count(START) != 1 or tex.count(END) != 1 or tex.index(START) > tex.index(END):
        return None
    return plain(tex[tex.index(START) + len(START):tex.index(END)])


def check_letter(tex, counts):
    """The problems of the counts of the letter. With no problem: the counts, as a text."""
    body = letter_text(tex)
    if body is None:
        return [f"the letter has not the two marks of the template, each one time: '{START}' and '{END}'"]
    paragraphs = [block for block in re.split(r"\n\s*\n", body) if words(block)]
    count = len(words(body))
    left = set(placeholders()) & {line.strip() for line in plain(tex).splitlines()}
    problems = [f"a word of the template is left in the letter: {word}" for word in sorted(left)]
    if "paragraphs" in counts and len(paragraphs) != int(counts["paragraphs"]):
        problems.append(f"the letter has {len(paragraphs)} paragraphs, the region gives {counts['paragraphs']}")
    if "words_min" in counts and count < int(counts["words_min"]):
        problems.append(f"the letter has {count} words, the region gives {counts['words_min']} or more")
    if "words_max" in counts and count > int(counts["words_max"]):
        problems.append(f"the letter has {count} words, the region gives {counts['words_max']} or fewer: cut text")
    return problems or f"{len(paragraphs)} paragraphs, {count} words"


def found(phrases, text):
    """Each phrase of the list that the text holds, as whole words."""
    text = fold(text)
    return [phrase for phrase in phrases if re.search(rf"(?<!\w){re.escape(fold(phrase))}(?!\w)", text)]


def check_paper(pdf, paper):
    shown = subprocess.run([latex_build._tool("pdfinfo"), "-l", "999", pdf], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
    sizes = SIZE.findall(shown.stdout)
    wide, high = SIZES[paper]
    if shown.returncode or not sizes:
        return ["the paper size of the PDF cannot be read"]
    if all(abs(float(w) - wide) < 2 and abs(float(h) - high) < 2 for w, h in sizes):
        return []
    return [f"a page has not the paper size of the region: {paper}"]


def not_loaded(cv, names, pack):
    """Each section file of the application that the CV does not load: its text is not in the PDF."""
    text = re.sub(r"(?m)(?<!\\)%.*$", "", cv)
    loaded = set(INPUT.findall(text)) | (set(latex_build.sections_of(pack)) if "\\cvsections" in text else set())
    return [name for name in names if name[:-4] not in loaded]


def verify(folder):
    """Each result as (mark, text). The marks: passed, FAILED, CHECK."""
    results = []

    def result(name, problems, mark="FAILED"):
        if isinstance(problems, str):  # no problem, and a text that says what was counted
            results.append(("passed", f"{name}: {problems}"))
        else:
            results.extend((mark, f"{name}: {problem}") for problem in problems)
            if not problems:
                results.append(("passed", name))

    folder = os.path.abspath(folder)
    missing = [name for name in (AD, CV, LETTER) if not os.path.isfile(os.path.join(folder, name))]
    result("files", [f"the file is missing: {name}" for name in missing])
    if missing:
        return results
    pack = settings.get("profile.regions")[0]
    paper = region(pack, "paper", "a4")
    for name in (CV, LETTER):
        try:
            pdf, _ = latex_build.build(os.path.join(folder, name))
        except (latex_build.Problem, settings.SettingsError) as problem:
            result("compile " + name, [str(problem)])
            continue
        result("compile " + name, [])
        result("paper " + name, check_paper(pdf, paper))

    letter = read(os.path.join(folder, LETTER))
    counts = region(pack, "rules.letter_counts", {}).get("values", {})
    result("letter", check_letter(letter, counts))

    local = sorted(glob.glob(os.path.join(folder, "sections", "*.tex")))
    result("sections", [f"the CV does not load the section file sections/{name}, so its text is not in the PDF: add the "
                        f"line \\input{{sections/{name[:-4]}}} to {CV}, or move the text to a section that the CV loads"
                        for name in not_loaded(read(os.path.join(folder, CV)), map(os.path.basename, local), pack)])
    master = sorted(glob.glob(os.path.join(settings.path("sections"), "*.tex")))
    tailored = plain("\n".join([letter, read(os.path.join(folder, CV)), *map(read, local)]))
    # The CV also shows each section of the personal folder that has no copy in the application.
    copied = {os.path.basename(path) for path in local}
    shown = tailored + plain("\n".join(read(path) for path in master if os.path.basename(path) not in copied))
    for field in ("avoid_phrases", "gap_phrases"):
        result(field, [f"the phrase is in the letter or the CV: {p}" for p in found(region(pack, field, []), shown)])
    result("offer_phrases", [f"good only when the ad asks for it: {p}"
                             for p in found(region(pack, "offer_phrases", []), shown)], "CHECK")

    facts = settings.path("facts")
    sources = [read(path) for path in (*master, os.path.join(folder, AD), *([facts] if os.path.isfile(facts) else []))]
    known = set(NUMBER.findall("\n".join(sources)))
    unknown = sorted(set(NUMBER.findall(tailored)) - known)
    result("numbers", [f"not in the sections, the facts or the ad: {number}" for number in unknown])

    own = os.path.join(folder, "sections", "experience.tex")
    base = os.path.join(settings.path("sections"), "experience.tex")
    if os.path.isfile(own) and os.path.isfile(base):
        gone = sorted(set(YEAR.findall(plain(read(base)))) - set(YEAR.findall(plain(read(own)))))
        result("years", [f"a year of the experience is not in the tailored CV: {year}" for year in gone], "CHECK")
    return results


def main(args):
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        results = verify(args[0])
    except settings.SettingsError as problem:
        print(f"FAILED: settings: {problem}")
        return 1
    for mark, text in results:
        print(f"{mark}: {text}")
    return int(any(mark == "FAILED" for mark, _ in results))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
