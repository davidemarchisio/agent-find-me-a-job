#!/usr/bin/env python3
"""The documents to attach: the certificates and the references of the user, and the list of what each file is.

    documents.py add FILE --kind KIND --label LABEL   write or replace the entry of one file
    documents.py remove FILE                          take the entry of one file from the list; the file stays
    documents.py list                                 print each entry, and each file that has no entry
    documents.py approve                              record that the user approved each entry as it is now
    documents.py small                                make a small version of each PDF of the list
    documents.py pick FILE... [--max-kb NUMBER]       print the path of each named file, to attach it

The files are in the documents folder of the personal folder. The user puts them there: the system
makes none of them. The list is one file in that folder. FILE is the name of a file in that folder.
KIND is certificate (a degree, a training, a licence), reference (a letter of an employer) or other.
LABEL says in the words of the user what the file is.

A wrong label sends the wrong file to an employer. So the user reads the output of `list` and says
yes, and only then `approve` runs. `pick` gives a file only when its entry is approved, and when the
kind, the label and the content of the file are the same as at the approval.

A small version is for a form with a size limit. It is a copy with pictures of fewer points, in the
folder small of the documents folder. It is kept only when it is smaller than the file. It needs
the program Ghostscript (computer.tools.gs, or gs). With --max-kb, `pick` gives the small version of a
file that is larger than the limit. The limit is in kilobytes of 1000 bytes.

Exit 0: good. Exit 1: `pick` gives no file, and the output is empty: one file or more cannot be attached.
Exit 2: the call is wrong, or a file cannot be read. The script sends and uploads nothing.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import settings  # noqa: E402

KINDS = ("certificate", "reference", "other")
SMALL = "small"  # the folder of the small versions, in the documents folder


class Problem(Exception):
    """The call is wrong, or a file is not as it must be."""


def _hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _file(name):
    """The path of a file of the documents folder, by its name."""
    path = os.path.join(settings.path("documents"), name)
    if os.path.basename(name) != name or name in (os.path.basename(settings.path("document-list")), SMALL) \
            or not os.path.isfile(path) or os.path.islink(path):
        raise Problem(f"not a file in the documents folder of the personal folder: {name}")
    return path


def _mark(entry):
    """The value that stands for one entry and the content of its file. The approval records it."""
    text = json.dumps([entry["file"], entry["kind"], entry["label"], _hash(_file(entry["file"]))])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load():
    """The entries of the list. With no list file: no entries."""
    path = settings.path("document-list")
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        entries = data["files"]
        good = data["format"] == settings.FORMAT and isinstance(entries, list) and all(
            isinstance(e["file"], str) and e["kind"] in KINDS and isinstance(e["label"], str) for e in entries)
    except (OSError, ValueError, KeyError, TypeError):
        good = False
    if not good:
        raise Problem("the list of the documents cannot be read")
    return entries


def save(entries):
    path = settings.path("document-list")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            json.dump({"format": settings.FORMAT, "files": entries}, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def approved(entry):
    """True when the user approved this entry, and the entry and its file are the same as then."""
    try:
        return entry.get("approved") == _mark(entry)
    except Problem:
        return False


def small_of(entry):
    """The path of the small version of the file as it is now, or None. A small version that changed is none."""
    path = os.path.join(settings.path("documents"), SMALL, entry["file"])
    try:
        good = os.path.isfile(path) and not os.path.islink(path) \
            and entry.get("small") == [_hash(_file(entry["file"])), _hash(path)]
    except (Problem, OSError):
        good = False
    return path if good else None


def add(name, kind, label):
    entries = load()
    label = " ".join(label.split())
    if not label:
        raise Problem("the label needs a value")
    _file(name)
    entry = {"file": name, "kind": kind, "label": label}  # a new entry has no approval
    save([e for e in entries if e["file"] != name] + [entry])


def remove(name):
    entries = load()
    if name not in [e["file"] for e in entries]:
        raise Problem(f"not in the list: {name}")
    save([e for e in entries if e["file"] != name])


def approve():
    entries = load()
    for entry in entries:
        entry["approved"] = _mark(entry)  # a missing file stops the approval of each entry
    save(entries)
    return len(entries)


def _size(path):
    return f"{-(-os.path.getsize(path) // 1000)} kB"


def lines():
    """The lines of `list`: each entry with its state, then each file of the folder that has no entry."""
    entries, folder = load(), settings.path("documents")
    out = []
    for entry in entries:
        path = os.path.join(folder, entry["file"])
        state = "approved" if approved(entry) else "not approved"
        size = _size(path) if os.path.isfile(path) else "the file is missing"
        small = small_of(entry)
        size += f", small version {_size(small)}" if small else ""
        out.append(f"{entry['file']} | {entry['kind']} | {entry['label']} | {size} | {state}")
    out.append(f"{len(entries)} entries")
    named = {e["file"] for e in entries} | {os.path.basename(settings.path("document-list"))}
    present = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    out += [f"no entry: {name}" for name in present if name not in named and os.path.isfile(os.path.join(folder, name))]
    return out


def small():
    """Make the small version of each PDF of the list. Returns one line for each entry."""
    entries = load()
    try:
        tool = settings.get("computer.tools.gs")
    except settings.SettingsError:
        tool = "gs"
    if not shutil.which(tool):
        raise Problem("the program is not installed, or computer.tools names a wrong place: gs")
    folder, out = os.path.join(settings.path("documents"), SMALL), []
    os.makedirs(folder, exist_ok=True)
    for entry in entries:
        name, source = entry["file"], _file(entry["file"])
        target = os.path.join(folder, name)
        if small_of(entry):
            out.append(f"{name}: the small version is there, {_size(target)}")
            continue
        entry.pop("small", None)
        if os.path.exists(target):
            os.unlink(target)  # the small version of an older file of this name
        with open(source, "rb") as f:
            is_pdf = f.read(5) == b"%PDF-"
        if not is_pdf:
            out.append(f"{name}: no small version, the file is not a PDF")
            continue
        handle, temporary = tempfile.mkstemp(dir=folder, suffix=".tmp")
        os.close(handle)
        try:
            # The setting ebook gives each picture 150 points for one inch: a person can still read a scanned page.
            done = subprocess.run([tool, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pdfwrite",
                                   "-dPDFSETTINGS=/ebook", "-o", temporary, source],
                                  capture_output=True, stdin=subprocess.DEVNULL)
            if done.returncode == 0 and 0 < os.path.getsize(temporary) < os.path.getsize(source):
                os.replace(temporary, target)
                entry["small"] = [_hash(source), _hash(target)]
                out.append(f"{name}: small version made, {_size(source)} to {_size(target)}")
            else:
                out.append(f"{name}: no small version, " + ("the program gave no smaller file" if done.returncode == 0
                                                             else "the program cannot read the file"))
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
            save(entries)  # each small version that is made is recorded at once
    return out


def pick(names, max_kb=None):
    """The path of each named file. Returns (paths, problems): with one problem, no path is given."""
    entries = {e["file"]: e for e in load()}
    paths, problems = [], []
    for name in names:
        entry = entries.get(name)
        if entry is None:
            problems.append(f"not in the list: {name}")
        elif not os.path.isfile(os.path.join(settings.path("documents"), name)):
            problems.append(f"the file is missing: {name}")
        elif not approved(entry):
            problems.append(f"not approved, or changed after the approval: {name}")
        else:
            fits = [p for p in (_file(name), small_of(entry))
                    if p and (max_kb is None or os.path.getsize(p) <= max_kb * 1000)]
            if fits:
                paths.append(fits[0])
            else:
                problems.append(f"too large for the limit, and no small version fits: {name}")
    return ([], problems) if problems else (paths, [])


def main(args):
    parser = argparse.ArgumentParser(prog="documents.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    adder = commands.add_parser("add")
    adder.add_argument("file")
    adder.add_argument("--kind", required=True, choices=KINDS)
    adder.add_argument("--label", required=True)
    commands.add_parser("remove").add_argument("file")
    for name in ("list", "approve", "small"):
        commands.add_parser(name)
    picker = commands.add_parser("pick")
    picker.add_argument("files", nargs="+")
    picker.add_argument("--max-kb", type=int)
    try:
        given = parser.parse_args(args)
    except SystemExit as stop:
        return 2 if stop.code else 0
    try:
        if given.command == "add":
            add(given.file, given.kind, given.label)
            print("saved: one entry, not approved")
        elif given.command == "remove":
            remove(given.file)
            print("removed: one entry")
        elif given.command == "list":
            print("\n".join(lines()))
        elif given.command == "approve":
            print(f"approved: {approve()} entries")
        elif given.command == "small":
            print("\n".join(small()))
        else:
            if given.max_kb is not None and given.max_kb < 1:
                raise Problem("the limit is not a number above 0")
            paths, problems = pick(given.files, given.max_kb)
            for problem in problems:
                print(f"documents: {problem}", file=sys.stderr)
            if problems:
                return 1
            print("\n".join(paths))
        return 0
    except (Problem, settings.SettingsError) as problem:
        print(f"documents: {problem}", file=sys.stderr)
        return 2
    except OSError as error:  # the text of the error holds a path: only its kind is printed
        print(f"documents: a file cannot be read or written ({type(error).__name__})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
