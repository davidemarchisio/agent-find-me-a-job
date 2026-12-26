#!/usr/bin/env python3
"""The test for fixed computer values: no shared file is bound to one computer.

A shared file is each file that git tracks or would add. The test fails on a fixed
path, a user name, a port, a device ID or a browser name in one of them. The place
of such a value is the computer file of the personal folder, so the computer file
of an example person is not read. Allowed are a value of the default block of
scripts/settings.py and a name of scripts/public-names.json. One file is excused for
two kinds: scripts/system.py finds the browsers, so it names them and their standard places.

A value that the test must refuse is joined from parts at run time, and each
pattern is written so that it does not match its own text: this file passes too.
Run: python3 scripts/test_fixed_values.py
"""
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402

PUBLIC = "scripts/public-names.json"
# The computer file of an example person stands for the one of the personal folder.
PLACE = re.compile(r"examples/[^/]+/" + re.escape(settings.FILES["computer"]))
# The third-party files stay unchanged, and their text uses one browser name as the word
# for the frame of a page. Only this kind is excused, and only in these files.
THIRD_PARTY_WORD = {("scripts/posting_guard.py", "browser name"), ("scripts/test_posting_guard.py", "browser name")}
# The system module finds the browsers: it alone names them and the standard places of their programs.
SYSTEM_MODULE = {("scripts/system.py", "browser name"), ("scripts/system.py", "fixed path")}
# The first line of a script may name the two standard places of an interpreter.
FIRST_LINE = re.compile(r"\A#!/(usr/bin/env [\w.-]+|bin/sh)\n")

# Each pattern: the kind, the expression, and the group that holds the value.
PATTERNS = [(kind, re.compile(expression), group) for kind, expression, group in (
    # A path from the root with two parts or more, a path from the home folder, a Windows drive.
    # Not a path: an address, a path after a variable, and a line of an ignore file that starts with "!".
    ("fixed path", r"(?m)(?<![\w/.:~$}<>*\\])(?<!^!)/(?!/)[A-Za-z.][\w.-]*/[\w.-]+(?:/[\w.-]+)*", 0),
    ("fixed path", r"(?m)(?<![\w/.:~$}<>*\\])(?<!^!)/(?:tmp|opt|home|etc|var|usr|mnt|srv|root|Users)\b", 0),
    ("fixed path", r"(?<![\w$}])~[\w.-]*[/\\]\w[\w./\\-]*", 0),
    ("fixed path", r"\b[A-Za-z]:[/\\]+\w[\w./\\-]*", 0),
    ("user name", r"(?:/(?:home|Users)/|\\Users\\+)([\w.-]+)", 1),
    ("user name", r"(?mi)^[ \t]*(?:export[ \t]+)?(?:user|group|username|logname)=([\w.-]+)", 1),
    ("user name", r"(?i)\buser(?:[ _-]?name)?[\"']?[ \t]*[:=][ \t]*[\"']([\w.-]+)[\"']", 1),
    ("port", r"(?i)(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]):(\d{2,5})\b", 1),
    ("port", r"(?i)\bport(?:s\b|(?![a-z]))[\w-]*?[\"']?[ \t]*[:=]?[ \t]*[\"']?(\d{2,5})\b", 1),
    ("device ID", r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", 0),
    # After the field name: a value in quotes, or a value with a digit (a bare word is a variable).
    ("device ID", r"(?i)\bdevice[ _-]?id[\"']?[ \t]*[:=][ \t]*[\"']([\w-]{4,})[\"']", 1),
    ("device ID", r"(?i)\bdevice[ _-]?id[\"']?[ \t]*[:=][ \t]*((?=[\w-]*\d)[\w-]{4,})", 1),
    # Names that are also common words count only with a capital letter or as a program name.
    ("browser name", r"(?i)\b(chrom(?:e|ium)|fire[f]ox|ms[e]dge|microsoft[ -][e]dge|viv[a]ldi)\b", 1),
    ("browser name", r"(?i)\b([b]rave)(?:[ -]browser|\.exe)\b", 1),
    ("browser name", r"\b([B]rave|[S]afari|[O]pera)\b", 1),
)]


def allowed():
    """The values that a shared file may hold, in small letters."""
    with open(os.path.join(ROOT, PUBLIC), encoding="utf-8") as f:
        names = json.load(f)["names"]
    values = [str(value) for value in settings.DEFAULTS.values()]
    for entry in names:
        values += [entry["name"], *entry["values"]]
    return {value.lower() for value in values}


def shared_files():
    """Each shared file as (path, text)."""
    listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"],
                            cwd=ROOT, capture_output=True)
    if listed.returncode:
        raise RuntimeError("git cannot list the shared files")
    for path in sorted(filter(None, listed.stdout.decode().split("\0"))):
        full = os.path.join(ROOT, path)
        if os.path.isfile(full):  # a deleted file is still in the index
            with open(full, encoding="utf-8", errors="replace") as f:
                yield path, f.read()


def found(files, permitted):
    """Each fixed computer value as "path:line: kind". The value itself is not given."""
    hits = set()
    for path, text in files:
        if PLACE.fullmatch(path):
            continue
        first = FIRST_LINE.match(text)
        if first:  # keep the line count
            text = " " * (first.end() - 1) + text[first.end() - 1:]
        for kind, pattern, group in PATTERNS:
            for match in pattern.finditer(text):
                if match.group(group).lower() not in permitted and (path, kind) not in THIRD_PARTY_WORD | SYSTEM_MODULE:
                    hits.add((path, text.count("\n", 0, match.start()) + 1, kind))
    return [f"{path}:{line}: {kind}" for path, line, kind in sorted(hits)]


class FixedValuesTest(unittest.TestCase):
    def test_no_shared_file_holds_a_fixed_computer_value(self):
        files = list(shared_files())
        self.assertIn("scripts/settings.py", [path for path, _ in files])
        permitted = allowed()
        self.assertEqual(found(files, permitted), [])

        home = "/" + "home"
        number = "9" + "333"
        planted = {
            "fixed path": ("cd /" + "opt/tool/bin\n", "cd ~" + "/tools\n", "C" + ":\\tools\\run\n",
                           "C" + ":/tools/run\n", "cd ~" + "someone/tools\n", "cd /" + "tmp\n"),
            "user name": (f"{home}/someone\n", "User" + "=someone\n", "export US" + "ER=someone\n",
                          "user" + 'name: "someone"\n'),
            "port": (f"http://local" f"host:{number}/\n", f"--remote-debugging-p" f"ort={number}\n",
                     f'"p' f'ort": {number}\n', f"p" f"ort{number}\n"),
            "device ID": ("id 0a1b2c3d-" + "0a1b-4c2d-8e3f-0a1b2c3d4e5f\n", "device" + "_id: abc123\n",
                          "device" + '_id = "abcdef"\n'),
            "browser name": ("open Chrom" + "ium\n", "start bra" + "ve-browser\n", "Saf" + "ari\n"),
        }
        for kind, texts in planted.items():
            for text in texts:
                with self.subTest(kind=kind, text=text):
                    # Planted on line 2 of a new file, beside all shared files.
                    hits = found([*files, ("scripts/planted.txt", "\n" + text)], permitted)
                    self.assertIn(f"scripts/planted.txt:2: {kind}", hits)

        # Only the computer file of an example person may hold such values.
        text = f'{{"ports": {{"p' f'ort": {number}}}}}\n'
        self.assertEqual(found([("examples/person-xx/computer.json", text)], permitted), [])
        self.assertTrue(found([("examples/person-xx/profile.json", text)], permitted))
        self.assertTrue(found([("examples/person-xx/deep/computer.json", text)], permitted))
        # A default value and a public name are allowed, and nothing else is.
        self.assertEqual(found([("a.md", text)], {number}), [])
        self.assertEqual(found([("a.md", "open Chrom" + "ium\n")], {"chrom" + "ium"}), [])
        self.assertTrue(set(map(str.lower, map(str, settings.DEFAULTS.values()))) <= permitted)
        self.assertIn("github.com", permitted)
        self.assertEqual(found([("a.md", "a p" + "ortable tool, 8080 pieces\n")], permitted), [])
        # The first line of a script: the standard place is allowed, another place is not.
        self.assertEqual(found([("a.py", "#!/" + "usr/bin/env python3\nx = 1\n")], permitted), [])
        self.assertEqual(found([("a.py", f"#!{home}/someone/bin/python3\n")], permitted),
                         ["a.py:1: fixed path", "a.py:1: user name"])


if __name__ == "__main__":
    unittest.main()
