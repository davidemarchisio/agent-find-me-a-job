#!/usr/bin/env python3
"""Tests of the licence file, of the third-party notices and of the README permissions.

Run: python3 scripts/test_licence.py
"""
import hashlib
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The official text of the PolyForm Noncommercial License 1.0.0, read on 2026-12-30.
TEXT_SHA256 = "c0ea4a896d2c8c394b29f9427589996db826cd501c512279ff0ed3ef48fabbe5"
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
    def test_licence_is_the_notice_of_the_owner_and_the_text_of_the_source(self):
        notice, _, text = read("LICENSE", "rb").partition(b"\n\n")
        self.assertRegex(notice.decode(), r"\ARequired Notice: Copyright \d{4} [^\n]+\Z")
        self.assertEqual(hashlib.sha256(text).hexdigest(), TEXT_SHA256)

    def test_the_licence_is_the_only_file_excused_from_the_private_list(self):
        rules = json.loads(read("scripts/scan-exceptions.json"))["exceptions"]
        self.assertEqual([entry["path"] for entry in rules if "search list" in entry["checks"]], ["LICENSE"])

    def test_a_change_of_another_person_gives_the_owner_the_rights(self):
        text = read("CONTRIBUTING.md")
        for words in ("By sending a pull request you give the owner the right to use and re-license your change.",
                      "in a commit that you push", "share and sell your change", "under any other terms", "irrevocable",
                      "as a service for other people over a network", "put it on the internet", "§ 31a UrhG"):
            self.assertIn(words, text)
        self.assertIn("`CONTRIBUTING.md`", read(".github/pull_request_template.md"))
        self.assertIn("`CONTRIBUTING.md`", read("README.md"))

    def test_third_party_file_names_each_copied_file(self):
        text = read("THIRD-PARTY.md")
        files = copied()
        self.assertTrue(files)
        for path in files:
            self.assertIn(f"`{path}`", text, path)

    def test_third_party_file_names_the_two_board_files_of_the_owner(self):
        part = read("THIRD-PARTY.md").split("## Not third-party", 1)[1]
        for path in ("scripts/board.js", "scripts/board.html"):
            self.assertIn(f"`{path}`", part)
            self.assertIn("THIRD-PARTY.md", "\n".join(read(path).splitlines()[:3]))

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
        for words in ("PolyForm Noncommercial License 1.0.0", "They restrict nothing.",
                      "**Your own job search is non-commercial use.**",
                      "You owe no credit for it, and it is not under the licence of this repo."):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
