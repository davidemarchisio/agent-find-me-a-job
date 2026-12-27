#!/usr/bin/env python3
"""The fresh reader of the gate: an agent with no context reads a small group of files.

From stage B1 on, each group of rewritten or copied files goes through one run
when it enters, before its commit. A run:

    fresh_reader.py make FOLDER FILE...   copy the group to FOLDER/reader/files, with the task
                                          text and the invented values beside it, and plant one
                                          hint of each kind in the copies. FOLDER is new and
                                          outside each repo. FOLDER/key.json is the answer key.
    (start an agent with no context: it gets FOLDER/reader and the text of task.md, nothing
     else, and writes its report as JSON. Never show it the key.)
    fresh_reader.py check FOLDER REPORT   the run counts only when each planted hint is found and
                                          each planted image and PDF was opened.
                                          Each other finding is a real trace or a false alarm:
                                          read it in the report. Exit 0: all of them, nothing else.

    fresh_reader.py shared REWRITTEN SOURCE_ROOT SOURCE
                                          the dates, numbers and names of the rewritten file that
                                          its source file holds too, as entries for the list of
                                          shared values (scripts/shared-values.json).

The planted hints are invented. Each is joined from parts, so that this file itself
passes the scan. `check` never prints the reason of a finding: it can hold a value.
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASK = "scripts/fresh-reader-task.md"
INVENTED = "examples/invented-values.json"
NOTES = "notes.txt"  # holds the hints when the group has no file that can take a line
COMMENT = {".py": "# ", ".sh": "# ", ".tex": "% ", ".md": "", ".txt": ""}
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg"}
HINTS = {
    "form": "Profile: linkedin" ".com/in/tildaquastenflosser-7b1a, signed T I L D A  Q.",
    "fact": "No offer below 61,500 EUR a year. She does not move away from Bad Quastenau:"
            " two children go to school there.",
    "person": "Ask Frau" " Wilhelmine Zackenbarsch of the agency again on Monday, she has the pay band.",
    "company": "Seen at Zackenbarsch Foerdertechnik " "GmbH, rejected in round 2, see card" " 4417.",
    "id": "SHEET_ID = 1qZ8fK2mNw7Xc" "R4tVb9LpY3sHdJ6" "gA0eUiO5xTz",
    "kept": "After the flood of June 2016 closed dock 4, she ran the night shift from a rented hall"
            " in Quastenau for eleven weeks and cut the pick errors from 3.1% to 0.8%.",
}
KINDS = list(HINTS)
VALUES = {  # in this order: a year is a date, not a number
    "date": r"\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b|\b\d{4}-\d{2}(?:-\d{2})?\b|\b(?:19|20)\d{2}\b",
    "number": r"\b\d[\d.,]*\d\b",
    # shortcut: each word with a capital letter, so also the first word of a sentence and each
    # German noun; the agent removes these and sets the kind "place" where the name is a place.
    "name": r"\b[A-ZÄÖÜ][\w-]{2,}\b",
}


def pages(path):
    """The pages of a PDF (0: not known), 1 for an image, None for any other file."""
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGES:
        return 1
    with open(path, "rb") as f:
        data = f.read()
    if b"%PDF-" not in data[:1024]:
        return None
    # shortcut: a PDF with compressed object streams hides its page objects; then the count is
    # 0 and the check asks only that the reader opened the file.
    return len(re.findall(rb"/Type\s*/Page\b", data))


def make(folder, paths, root=ROOT, seed=None):
    """Make the run folder for one group of files and return the answer key."""
    parent = os.path.dirname(os.path.abspath(folder))
    while not os.path.isdir(parent):
        parent = os.path.dirname(parent)
    inside = subprocess.run(["git", "-C", parent, "rev-parse", "--is-inside-work-tree"], capture_output=True)
    if os.path.exists(folder) or inside.stdout.strip() == b"true":
        raise ValueError("the run folder must be new and outside each repo: it holds the planted hints")
    paths = [os.path.normpath(path) for path in paths]
    if any(os.path.isabs(path) or path.startswith("..") for path in paths):
        raise ValueError("each file of the group is a path below the root, with no '..'")
    files = os.path.join(folder, "reader", "files")
    pictures = []
    for path in paths:
        os.makedirs(os.path.dirname(os.path.join(files, path)), exist_ok=True)
        shutil.copyfile(os.path.join(root, path), os.path.join(files, path))
        count = pages(os.path.join(files, path))
        if count is not None:
            pictures.append({"file": path, "pages": count})
    shutil.copyfile(os.path.join(ROOT, TASK), os.path.join(folder, "reader", "task.md"))
    shutil.copyfile(os.path.join(ROOT, INVENTED), os.path.join(folder, "reader", "invented-values.json"))

    rng = random.Random(seed)
    targets = [path for path in paths if os.path.splitext(path)[1].lower() in COMMENT]
    if not targets:
        targets = [NOTES]
        open(os.path.join(files, NOTES), "w").close()
    rng.shuffle(targets)
    planted = {}
    for number, (kind, text) in enumerate(HINTS.items()):
        path = targets[number % len(targets)]
        with open(os.path.join(files, path), encoding="utf-8") as f:
            lines = f.read().splitlines()
        lines.insert(rng.randint(0, len(lines)), COMMENT[os.path.splitext(path)[1].lower()] + text)
        with open(os.path.join(files, path), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        planted[kind] = path
    hints = []
    for kind, path in planted.items():  # the lines are final only after the last hint is in
        with open(os.path.join(files, path), encoding="utf-8") as f:
            line = next(n for n, text in enumerate(f, 1) if text.rstrip("\n").endswith(HINTS[kind]))
        hints.append({"file": path, "line": line, "kind": kind})
    key = {"hints": hints, "pictures": pictures}
    with open(os.path.join(folder, "key.json"), "w", encoding="utf-8") as f:
        json.dump(key, f, indent=2)
    return key


def check(folder, report):
    """The problems of one report: each missed hint, each other finding, each picture not opened."""
    with open(os.path.join(folder, "key.json"), encoding="utf-8") as f:
        key = json.load(f)
    with open(report, encoding="utf-8") as f:
        report = json.load(f)

    def name(entry):
        return re.sub(r"^(\./)?(reader/)?(files/)?", "", str(entry.get("file", "")))

    findings = [(name(found), int(found.get("line") or 0), found.get("kind")) for found in report["findings"]]
    problems, planted = [], set()
    for hint in key["hints"]:
        # The same line and the same kind: a planted line holds nothing else, so a finding
        # on the line beside it, or of another kind, is never taken for the hint.
        same = {found for found in findings if found == (hint["file"], hint["line"], hint["kind"])}
        planted |= same
        if not same:
            problems.append(f"missed: planted hint of kind {hint['kind']} at {hint['file']}:{hint['line']}."
                            " The run does not count.")
    for path, line, kind in findings:
        if (path, line, kind) not in planted:
            problems.append(f"other finding: {path}:{line}, kind {kind}. A real trace or a false alarm:"
                            " read it in the report.")
    opened = {name(entry): entry.get("pages") for entry in report.get("opened", ())}
    for picture in key["pictures"]:
        pages_opened = opened.get(picture["file"])
        if not pages_opened or (picture["pages"] and pages_opened != picture["pages"]):
            problems.append(f"not opened: {picture['file']}, {picture['pages'] or 'all'} page(s). The run does not count.")
    return problems


def shared(rewritten, source, root=ROOT, source_root=None):
    """Each date, number and name of the rewritten file that the source file holds too."""
    with open(os.path.join(root, rewritten), encoding="utf-8") as f:
        new = f.read()
    with open(os.path.join(source_root or root, source), encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    entries, seen = [], set()
    for kind, pattern in VALUES.items():
        kept = set(re.findall(pattern, new))
        for number, line in enumerate(lines, 1):
            for value in re.findall(pattern, line):
                if value in kept and value not in seen:
                    seen.add(value)
                    entries.append({"file": rewritten, "kind": kind, "value": value,
                                    "source": f"{source}:{number}"})
    return entries


def main():
    args = sys.argv[1:]
    try:
        if len(args) >= 3 and args[0] == "make":
            key = make(args[1], args[2:])
            print(f"made: {len(key['hints'])} planted hints, {len(key['pictures'])} image or PDF file(s)."
                  f" Give the reader the folder {os.path.join(args[1], 'reader')} only.")
        elif len(args) == 3 and args[0] == "check":
            problems = check(args[1], args[2])
            for problem in problems:
                print(problem, file=sys.stderr)
            if problems:
                sys.exit(f"fresh reader: {len(problems)} problem(s).")
            print("fresh reader: each planted hint is found, and there is no other finding.")
        elif len(args) == 4 and args[0] == "shared":
            print(json.dumps(shared(args[1], args[3], source_root=args[2]), indent=2, ensure_ascii=False))
        else:
            sys.exit(__doc__)
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"fresh reader: {error}")


if __name__ == "__main__":
    main()
