#!/usr/bin/env python3
"""The parity check: the documents of one application against the fixed look and the fixed rules.

    parity_check.py check FOLDER       compile the CV and the letter of the folder of one application, and
                                       compare the .tex files and the PDF files with the expectations
    parity_check.py counts FOLDER...   for each folder: the structure and the counts of its PDF files.
                                       With two folders, also each count that differs

The expectations are one file: scripts/parity-expectations.json. They hold the look and the rules that a
document must have: the header, the summary, the order of the sections, the form of a job, no page limit
for the CV, the layout of the letter, the names of the PDF files, and three rules of the content. The
file holds structure only.

`check` prints one line for each difference, with the word "differs" first, and then one line with the
count. Exit 0: no difference. Exit 1: one or more. Exit 2: the call is wrong. It works on the personal
folder that the settings name, so a test gives it a copy of an invented person.

The rule of the content "matching facts" is a rule of words: a word of 6 letters or more that a list
line of the master shares with the ad must be in the tailored CV. A fact that the ad names with another
word is not seen: the verifier reads that.

`counts` reads the PDF files that are in a folder and compiles nothing. It takes a file whose name
starts with "cv" as a CV and one whose name starts with "cover" as a letter, in any case of the letters.
It prints numbers only: pages, headings in capital letters, list lines, list lines below each heading,
words. It prints no text of a document, so its output can be shown to another person.
"""
import glob
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
import latex_build  # noqa: E402
import settings  # noqa: E402
import verify_application as verify  # noqa: E402

EXPECTED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "parity-expectations.json")
ITEM = re.compile(r"\\item\b")
LONG = re.compile(r"[^\W\d_]{6,}")  # a word that can name a fact


def expectations():
    with open(EXPECTED, encoding="utf-8") as f:
        return json.load(f)


def text_of(pdf):
    shown = subprocess.run([latex_build._tool("pdftotext"), pdf, "-"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return shown.stdout if shown.returncode == 0 else ""


def person(name):
    try:
        return settings.get("profile.person." + name)
    except settings.SettingsError:
        return ""


def items(tex):
    return [item.split("\\end{")[0] for item in ITEM.split(verify.COMMENT.sub("", tex))[1:]]


def check_header(shown, want):
    """The differences of the header in the text of the PDF of the CV."""
    found, name = [], person("name")
    if name.upper() not in shown or (name != name.upper() and name in shown):
        found.append(f"header: the name is not in {want['name']}")
    brief = re.sub(r"^(?:https?://)?(?:www\.)?", "", person("linkedin")).rstrip("/")
    lines = {"email": person("email"), "linkedin": brief, "phone": person("phone"), "place": person("city") + ", "}
    places = [shown.find(lines[part]) for part in want["contact_order"] if lines[part].strip(", ")]
    if -1 in places or places != sorted(places):
        found.append("header: the contact lines have not the order " + ", ".join(want["contact_order"]))
    if person("street") and person("street") in shown:
        found.append("header: the street is shown")
    return found


def check_job(own, want):
    """The differences of the form of a job in the tailored experience."""
    text, found = verify.COMMENT.sub("", own), []
    jobs = len(verify.headings(own))
    if not jobs or "\\hfill" in text:
        found.append(f"job: a job has no heading of the form {want['heading']}{{title}}{{employer}}{{dates}}")
    bare = sum(not item.lstrip().startswith(want["line_start"]) for item in items(own))
    if bare:
        found.append(f"job: {bare} list line(s) do not start with a bold word")
    if text.count(want["space_after_list"]) < jobs:
        found.append(f"job: the space {want['space_after_list']} is not after the list of each job")
    return found


def check_letter(tex, pages, want):
    """The differences of the layout of the letter."""
    text, found = "\n".join(line for line in tex.splitlines() if not re.match(r"\s*%(?!%)", line)), []
    places = [text.find(part) for part in want["order"]]
    if -1 in places or places != sorted(places):
        found.append("letter: the parts have not the order of the template: the subject, the date, the salutation, "
                     "the text, the closing, the name")
        return found
    head = text[places[0] + len(want["order"][0]):places[1]]
    if not re.fullmatch(r"\s*(?:\\vspace\{[^{}]*\}\s*)*\\textbf\{[^\n]*\}", head):
        found.append("letter: between the header and the date is not the one bold subject line: no address block")
    if not re.search(r"\\textbf\{[^\n]*\}\s*$", text[places[3]:places[4]]):
        found.append("letter: the salutation is not bold")
    if text[places[7] + len(want["order"][7]):].split("\\end{document}")[0].strip():
        found.append("letter: a line stands after the name")
    if pages != want["pages"]:
        found.append(f"letter: {pages} pages, not {want['pages']}")
    return found


def check_content(folder, master, local, want):
    """The differences of the three rules of the content."""
    found, read = [], verify.read
    own, base = (os.path.join(place, "experience.tex") for place in (os.path.join(folder, "sections"), settings.path("sections")))
    if os.path.isfile(base):
        mine = verify.headings(read(own)) if os.path.isfile(own) else verify.headings(read(base))
        gone = sum(heading not in mine for heading in verify.headings(read(base)))
        if gone:
            found.append(f"content: {gone} job(s) of the master are not in the tailored experience")
    for name in ("certifications.tex", "certifications-extended.tex"):
        pair = [os.path.join(place, name) for place in (settings.path("sections"), os.path.join(folder, "sections"))]
        if all(map(os.path.isfile, pair)):
            had, has = (len(items(read(path))) for path in pair)
            if has < had:
                found.append(f"content: the tailored {name[:-4]} hold {has} line(s), and the master holds {had}")
    copied = {os.path.basename(path) for path in local}
    shown = [read(path) for path in (*local, *(path for path in master if os.path.basename(path) not in copied))]
    kept = set(LONG.findall(verify.fold(verify.plain("\n".join(shown)))))
    asked = set(LONG.findall(verify.fold(read(os.path.join(folder, verify.AD)))))
    lost = sorted({word for path in master for item in items(read(path))
                   for word in LONG.findall(verify.fold(verify.plain(item))) if word in asked} - kept)
    found.extend(f"content: a line of the master matches the ad with the word '{word}', and the tailored CV does not "
                 "hold that word" for word in lost)
    return found


def check(folder):
    """Each difference of one application from the expectations, as a text."""
    want, folder = expectations(), os.path.abspath(folder)
    pack = settings.get("profile.regions")[0]
    found, pages = [], {}
    for name in (verify.CV, verify.LETTER):
        try:
            pages[name] = latex_build.build(os.path.join(folder, name))[1]
        except (latex_build.Problem, settings.SettingsError) as problem:
            found.append(f"compile: {name} did not compile: {problem}")
    shown = text_of(os.path.join(folder, "cv.pdf")) if verify.CV in pages else ""
    if shown:
        found += check_header(shown, want["header"])
    order = list(latex_build.sections_of(pack))
    if order != want["sections"]:
        found.append("sections: the order of the region is " + ", ".join(order) + ", not " + ", ".join(want["sections"]))
    local = sorted(glob.glob(os.path.join(folder, "sections", "*.tex")))
    master = sorted(glob.glob(os.path.join(settings.path("sections"), "*.tex")))
    files = {os.path.basename(path)[:-4]: path for path in (*master, *local)}  # the copy of the application wins
    heads = [re.search(r"\\section\*?\{([^{}]*)\}", verify.COMMENT.sub("", verify.read(files[name])))
             for name in order if name in files]
    places = [shown.find(verify.plain(head.group(1)).strip().upper()) for head in heads if head]
    if shown and (-1 in places or places != sorted(places)):
        found.append("sections: the headings of the sections have another order in the PDF than in the region")
    summary = files.get("summary")
    if not summary or not verify.COMMENT.sub("", verify.read(summary)).lstrip().startswith("\\section"):
        found.append("summary: the summary is not a section with its heading")
    own = os.path.join(folder, "sections", "experience.tex")
    if os.path.isfile(own):
        found += check_job(verify.read(own), want["job"])
    limit = latex_build._region(pack, "page_limits", {}).get("cv")
    if limit:
        found.append(f"cv: the region sets a page limit of {limit} for the CV, and the expectation is: {want['cv_page_limit']}")
    if verify.LETTER in pages:
        found += check_letter(verify.read(os.path.join(folder, verify.LETTER)), pages[verify.LETTER], want["letter"])
    made = list(latex_build.names("Employer", "Role").values())
    asked = [name.format(person=latex_build._safe(person("name")), employer="Employer", role="Role") for name in want["pdf_names"]]
    if made != asked:
        found.append("pdf names: the names of the copies for an employer are not " + " and ".join(want["pdf_names"]))
    return found + check_content(folder, master, local, want["content"])


def counts(folder):
    """{kind: the counts of one PDF} for the CV and the letter of a folder. Numbers only."""
    result = {}
    # The plain file of this system is first: a copy with the name for an employer can be older.
    for pdf in sorted(glob.glob(os.path.join(folder, "*.pdf")), key=lambda path: (os.path.basename(path) not in latex_build.PLAIN, path)):
        kind = {"cv": "cv", "co": "letter"}.get(os.path.basename(pdf).lower()[:2])
        shown = text_of(pdf) if kind and kind not in result and os.path.basename(pdf).lower().startswith(("cv", "cover")) else ""
        if not shown:
            continue
        lines = [line.strip() for line in shown.splitlines() if line.strip()]
        below, heads = [], 0
        for line in lines:
            if len(line) > 3 and line == line.upper() and re.fullmatch(r"[^\W\d_][^\d]*", line):
                heads += 1
                below.append(0)
            elif line.startswith(("•", "–", "-")) and below:
                below[-1] += 1
        result[kind] = {"pages": len([page for page in shown.split("\f") if page.strip()]), "headings": heads,
                        "list lines": sum(below), "list lines below each heading": " ".join(map(str, below)) or "0",
                        "words": len(verify.words(shown))}
    return result


def main(args):
    if len(args) == 2 and args[0] == "check" and os.path.isdir(args[1]):
        try:
            found = check(args[1])
        except (settings.SettingsError, OSError) as problem:
            print(f"differs: the check did not run: {problem}")
            return 1
        for line in found:
            print("differs: " + line)
        print(f"{len(found)} difference(s) from the expectations")
        return int(bool(found))
    if len(args) >= 2 and args[0] == "counts" and all(map(os.path.isdir, args[1:])):
        seen = [counts(folder) for folder in args[1:]]
        for number, one in enumerate(seen, 1):
            for kind in ("cv", "letter"):
                values = one.get(kind)
                print(f"folder {number}, {kind}: " + (", ".join(f"{name} {value}" for name, value in values.items())
                                                     if values else "no PDF"))
        if len(seen) == 2:
            for kind in ("cv", "letter"):
                first, second = (one.get(kind, {}) for one in seen)
                for name in first.keys() & second.keys():
                    if first[name] != second[name]:
                        print(f"differs: {kind}, {name}: {first[name]} and {second[name]}")
        return 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
