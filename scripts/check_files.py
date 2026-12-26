#!/usr/bin/env python3
"""The file check of the hooks. It reads git objects, never the working folder.

With no argument it checks the git index (before a commit). With one argument it
checks the tree of that commit (before a push). It refuses each file of the
personal folder, each symlink, each nested repo entry, each file that is not on
the approved list, each file type that is not named below and each binary file.
"""
import os
import re
import subprocess
import sys

APPROVED = "scripts/approved-files.txt"
TYPES = {".csv", ".html", ".js", ".json", ".jsonl", ".md", ".py", ".sh", ".sty", ".tex", ".txt"}
NAMES = {".gitignore", "LICENSE", "scripts/LICENSE-ai-job-search", "scripts/Containerfile", ".githooks/commit-msg", ".githooks/pre-commit", ".githooks/pre-push"}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True)


def approved(tree):
    text = git("show", f"{tree}:{APPROVED}").stdout.decode(errors="replace")
    lines = [line for line in text.splitlines() if "\t" in line and not line.startswith("#")]
    return {line.split("\t", 1)[1] for line in lines}


def reason(mode, sha, path, listed):
    """Why the file is refused, or None."""
    if re.match(r"(?i)my(/|$)", path):
        return "personal folder"
    if mode == "120000":
        return "symlink"
    if mode == "160000":
        return "nested repo entry"
    if path not in listed:
        return "not on the approved list"
    if os.path.splitext(path)[1] not in TYPES and path not in NAMES:
        return "file type is not named"
    blob = git("cat-file", "blob", sha)
    if blob.returncode:
        return "cannot be read"
    data = blob.stdout
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "binary file"
    return "binary file" if b"\0" in data else None


def main():
    tree = sys.argv[1] if len(sys.argv) > 1 else git("write-tree").stdout.decode().strip()
    files = git("ls-tree", "-r", "-z", tree)
    if not tree or files.returncode:
        sys.exit("file check: cannot read the files to check, refused")
    listed = approved(tree)
    refused = 0
    for entry in filter(None, files.stdout.split(b"\0")):
        meta, path = entry.split(b"\t", 1)
        mode, _, sha = meta.decode().split()
        path = path.decode(errors="replace")
        why = reason(mode, sha, path, listed)
        if why:
            refused += 1
            print(f"refused: {path}: {why}", file=sys.stderr)
    if refused:
        sys.exit(f"file check: {refused} file(s) refused. The approved list is {APPROVED}.")


if __name__ == "__main__":
    main()
