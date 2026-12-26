#!/usr/bin/env python3
"""The write test: run a command under an empty home folder and name each file that it writes.

Python: run(command, my) gives (exit code, writes); outside(writes) gives the writes
that are not in a named place. The named places are scripts/write-places.json.

Four folders are watched: the personal folder, the home folder, the temporary folder
and this folder. The home folder and the temporary folder are new and empty, and the
command gets them through its variables. A write is a file that is new, changed or
gone after the command. An empty folder and a change of the rights of a file are not
seen. A write to another place of the computer is not seen either: such
a place is a fixed path, and scripts/test_fixed_values.py finds it in the file.
"""
import json
import os
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLACES = os.path.join(ROOT, "scripts", "write-places.json")
VARIABLE = "AFMAJ_MY"
# Variables that can lead a tool back to the real home folder.
HOME_VARIABLES = ("USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA")


def places():
    """The named places as (root, path)."""
    with open(PLACES, encoding="utf-8") as f:
        listed = json.load(f)["places"]
    return [(entry["root"], entry["path"]) for entry in listed if entry["path"]]


def _files(folder):
    """Each file and link under a folder, with its size, time and number."""
    found = {}
    for base, folders, names in os.walk(folder):
        links = [name for name in folders if os.path.islink(os.path.join(base, name))]
        for name in names + links:
            full = os.path.join(base, name)
            try:
                state = os.lstat(full)
            except OSError:
                continue
            found[full] = (state.st_size, state.st_mtime_ns, state.st_ino)
    return found


def run(command, my, env=None, repo=ROOT):
    """Run the command under an empty home folder. The writes are (root, path under the root), sorted.

    The command runs in the folder repo. The default is this folder; a test of a clone gives the clone.
    """
    my = os.path.realpath(my)
    repo = os.path.realpath(repo)
    with tempfile.TemporaryDirectory() as base:
        base = os.path.realpath(base)
        # The first root that holds a file names it: the personal folder can be inside this folder.
        roots = [("my", my), ("home", os.path.join(base, "home")), ("tmp", os.path.join(base, "tmp")),
                 ("repo", repo)]
        os.mkdir(roots[1][1])
        os.mkdir(roots[2][1])
        variables = {key: value for key, value in {**os.environ, **(env or {})}.items()
                     if not key.startswith("XDG_") and key not in HOME_VARIABLES}
        variables.update({VARIABLE: my, "HOME": roots[1][1],
                          "TMPDIR": roots[2][1], "TEMP": roots[2][1], "TMP": roots[2][1]})
        before = {}
        for _, folder in roots:
            before.update(_files(folder))
        done = subprocess.run(command, cwd=repo, env=variables, stdin=subprocess.DEVNULL,
                              capture_output=True)
        after = {}
        for _, folder in roots:
            after.update(_files(folder))
    writes = []
    for full in before.keys() | after.keys():
        if before.get(full) != after.get(full):
            name, folder = next((n, f) for n, f in roots if full.startswith(f + os.sep))
            writes.append((name, os.path.relpath(full, folder).replace(os.sep, "/")))
    return done.returncode, sorted(writes)


def outside(writes, named=None):
    """The writes that are in no named place."""
    named = places() if named is None else named

    def inside(root, path):
        return any(root == place_root and (("/" + path).startswith("/" + place.lstrip("/"))
                                           if place.endswith("/") else path == place)
                   for place_root, place in named)
    return [(root, path) for root, path in writes if not inside(root, path)]
