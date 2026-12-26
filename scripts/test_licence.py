#!/usr/bin/env python3
"""Tests of the licence file, of the third-party notices and of the README permissions.

Run: python3 scripts/test_licence.py
"""
import hashlib
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The text at creativecommons.org/licenses/by-nc-sa/4.0/legalcode.txt, read on 2026-12-25.
CC_SHA256 = "e66c269d4819aaab34b49ef5220c4ddab6756f21bb5180761a4eb8561f2b7bbd"
LICENCES = {"scripts/LICENSE-ai-job-search"}  # a notice file needs no notice line
# A copy of a file of the owner of this repo is no third-party code. This one names an editor extension only.
OWN = {".vscode/extensions.json"}


def read(path, mode="r"):
    kind = {} if "b" in mode else {"encoding": "utf-8"}
    with open(os.path.join(ROOT, path), mode, **kind) as f:
        return f.read()


def copied():
    lines = read("scripts/approved-files.txt").splitlines()
    return [path for path in (line.split("\t", 1)[1] for line in lines if line.startswith("copied\t")) if path not in OWN]


class Licence(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(os.path.join(ROOT, "LICENSE")), "LICENSE is not in the repo yet")
    def test_licence_is_the_text_of_the_source(self):
        self.assertEqual(hashlib.sha256(read("LICENSE", "rb")).hexdigest(), CC_SHA256)

    def test_third_party_file_names_each_copied_file(self):
        text = read("THIRD-PARTY.md")
        files = copied()
        self.assertTrue(files)
        for path in files:
            self.assertIn(f"`{path}`", text, path)

    def test_each_copied_file_has_its_notice_line(self):
        for path in copied():
            if path in LICENCES:
                continue
            head = "\n".join(read(path).splitlines()[:3])
            self.assertIn("MIT", head, path)
            self.assertRegex(head, r"THIRD-PARTY|LICENSE-", path)

    def test_third_party_file_holds_the_full_notice(self):
        notice = read("scripts/LICENSE-ai-job-search").strip()
        self.assertIn(notice, read("THIRD-PARTY.md"))

    def test_readme_holds_the_two_permissions(self):
        text = read("README.md")
        for words in ("CC BY-NC-SA 4.0", "7(b)", "They restrict nothing.",
                      "**Your own job search is non-commercial use.**",
                      "You owe no credit for it, and it is not under the licence of this repo."):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
