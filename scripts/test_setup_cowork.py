#!/usr/bin/env python3
"""Tests of the optional part "cowork" of setup: the skill for Cowork and the copy hook.

Each test works on a copy of the example person in a temporary folder. The tests of the hook
run a copy of the scripts, because the hook writes the local settings of the folder of its script.

Run: python3 scripts/test_setup_cowork.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import settings  # noqa: E402
import writes  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
SCRIPT = os.path.join(ROOT, "scripts", "setup_cowork.py")
NAME = "job-application-tracker"


class CoworkTest(unittest.TestCase):
    def setUp(self):
        system = mock.patch.dict(os.environ)  # the tests give the same text on WSL and outside it
        system.start()
        self.addCleanup(system.stop)
        os.environ.pop("WSL_DISTRO_NAME", None)
        self.home = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        self.my = os.path.join(self.home, "person")
        shutil.copytree(PERSON, self.my)
        self.repo = os.path.join(self.home, "repo")  # a copy of the scripts: its local settings are in the test folder
        shutil.copytree(os.path.join(ROOT, "scripts"), os.path.join(self.repo, "scripts"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.local = os.path.join(self.repo, ".claude", "settings.local.json")
        self.target = os.path.join(self.home, "desktop")
        os.mkdir(self.target)

    def run_script(self, *args, env=None):
        return subprocess.run([sys.executable, "-B", os.path.join(self.repo, "scripts", "setup_cowork.py"), *args],
                              cwd=self.home, env={**os.environ, settings.VARIABLE: self.my, **(env or {})},
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def pdf(self, *parts, text="%PDF-1.4 one"):
        path = os.path.join(self.my, "applications", *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def copied(self):
        return sorted(os.path.relpath(os.path.join(base, name), self.target)
                      for base, _, names in os.walk(self.target) for name in names)

    def test_the_skill_for_the_example_person_is_written_in_the_personal_folder_only(self):
        code, found = writes.run([sys.executable, "-B", SCRIPT, "skill"], self.my)
        self.assertEqual(code, 0)
        self.assertEqual(found, [("my", f"cowork/{NAME}.zip"), ("my", f"cowork/{NAME}/SKILL.md")])
        self.assertEqual(writes.outside(found), [])
        with open(os.path.join(self.my, "cowork", NAME, "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        with zipfile.ZipFile(os.path.join(self.my, "cowork", NAME + ".zip")) as pack:
            self.assertEqual(pack.namelist(), [NAME + "/SKILL.md"])
            self.assertEqual(pack.read(NAME + "/SKILL.md").decode("utf-8"), text)
        self.assertTrue(text.startswith(f"---\nname: {NAME}\n"))
        self.assertIn(f"cd {ROOT} && {settings.VARIABLE}={self.my} python3 scripts/tracker.py list", text)
        self.assertIn("`prepared, not sent`", text)
        for mark in ("{RUN}", "{SHELL}", "{NOT_SENT}"):
            self.assertNotIn(mark, text)

    def test_on_wsl_the_first_route_starts_the_script_from_windows(self):
        self.assertEqual(self.run_script("skill", env={"WSL_DISTRO_NAME": "Some Linux"}).returncode, 0)
        with open(os.path.join(self.my, "cowork", NAME, "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn(f"wsl.exe -d 'Some Linux' --cd {self.repo} --exec env {settings.VARIABLE}={self.my} "
                      "python3 scripts/tracker.py list", text)
        self.assertIn(f"cd {self.repo} && {settings.VARIABLE}={self.my} python3 scripts/tracker.py add ...", text)

    def test_the_tracked_files_hold_no_archive(self):
        listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL)
        self.assertEqual(listed.returncode, 0)
        names = [name for name in listed.stdout.split("\0") if name and os.path.isfile(os.path.join(ROOT, name))]
        self.assertGreater(len(names), 100)
        self.assertEqual([name for name in names if zipfile.is_zipfile(os.path.join(ROOT, name))], [])

    def test_the_hook_is_off_until_the_user_names_a_folder(self):
        self.pdf("one", "cv.pdf")
        self.assertEqual(self.run_script("copy").returncode, 0)  # no folder: nothing to do
        self.assertEqual(self.copied(), [])
        self.assertFalse(os.path.exists(self.local))
        asked = self.run_script("hook", "on")
        self.assertEqual(asked.returncode, 1)
        self.assertIn("ask the user", asked.stderr)
        self.assertEqual(self.run_script("hook", "off").returncode, 0)
        self.assertFalse(os.path.exists(self.local))

    def test_hook_on_saves_the_folder_and_adds_one_hook_and_off_removes_it(self):
        os.makedirs(os.path.dirname(self.local))
        with open(self.local, "w", encoding="utf-8") as f:
            json.dump({"permissions": {"allow": ["Read"]}, "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "true"}]}]}}, f)
        self.run_script("hook", "on", self.target)
        with open(self.local, encoding="utf-8") as f:
            data = json.load(f)
        data["hooks"]["Stop"] = [{"hooks": data["hooks"]["Stop"][0]["hooks"] + data["hooks"]["Stop"][1]["hooks"]}]
        with open(self.local, "w", encoding="utf-8") as f:
            json.dump(data, f)  # the user joined the two hooks in one entry: the other hook stays
        for _ in range(2):  # a second run adds no second hook
            self.assertEqual(self.run_script("hook", "on", self.target).returncode, 0)
        with open(self.local, encoding="utf-8") as f:
            data = json.load(f)
        commands = [hook["command"] for entry in data["hooks"]["Stop"] for hook in entry["hooks"]]
        self.assertEqual(len(commands), 2)
        self.assertEqual(commands[0], "true")
        self.assertIn("setup_cowork.py\" copy", commands[1])
        self.assertNotIn(self.home, commands[1])
        with open(os.path.join(self.my, "computer.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["cowork"]["copy_folder"], self.target)
        self.assertEqual(self.run_script("hook", "off").returncode, 0)
        with open(self.local, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"permissions": {"allow": ["Read"]},
                                            "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "true"}]}]}})

    def test_a_folder_that_cannot_be_used_is_refused(self):
        inside = os.path.join(self.my, "applications", "copies")
        os.makedirs(inside)
        for folder in (os.path.join(self.home, "missing"), inside, os.path.join(self.my, "applications"), "", " "):
            done = self.run_script("hook", "on", folder)
            self.assertEqual(done.returncode, 1)
            self.assertNotIn(self.home, done.stderr)
        self.assertFalse(os.path.exists(self.local))
        os.makedirs(os.path.dirname(self.local))
        with open(self.local, "w", encoding="utf-8") as f:
            f.write("{ not JSON")
        self.assertEqual(self.run_script("hook", "on", self.target).returncode, 1)
        with open(self.local, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{ not JSON")
        with open(os.path.join(self.my, "computer.json"), encoding="utf-8") as f:
            self.assertNotIn("cowork", json.load(f))  # the folder is not saved when the hook cannot be added
        self.assertEqual(self.run_script("other").returncode, 2)

    def test_copy_takes_each_new_or_changed_pdf_and_no_other_file(self):
        first = self.pdf("one", "cv.pdf")
        self.pdf("one", "cv.tex", text="text")
        self.pdf("two", "letters", "cover-letter.PDF")
        self.run_script("hook", "on", self.target)
        done = self.run_script("copy")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("copied: 2", done.stdout)
        self.assertEqual(self.copied(), ["one/cv.pdf", "two/letters/cover-letter.PDF"])
        again = self.run_script("copy")
        self.assertEqual((again.returncode, again.stdout), (0, ""))
        with open(os.path.join(self.target, "kept.txt"), "w") as f:
            f.write("a file of the user")
        self.pdf("one", "cv.pdf", text="%PDF-1.4 two")
        os.utime(first, (os.path.getmtime(first) - 500,) * 2)  # the same size was copied before; an older time is a change too
        self.assertIn("copied: 1", self.run_script("copy").stdout)
        with open(os.path.join(self.target, "one", "cv.pdf"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "%PDF-1.4 two")
        self.assertIn("kept.txt", self.copied())
        shutil.rmtree(self.target)
        gone = self.run_script("copy")
        self.assertEqual(gone.returncode, 1)
        self.assertNotIn(self.home, gone.stderr)


if __name__ == "__main__":
    unittest.main()
