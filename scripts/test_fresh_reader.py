#!/usr/bin/env python3
"""Tests of the fresh reader: its task text, its planted hints, the check of a report
and the values that a rewritten file shares with its source.

Each test works in a new temporary folder. No test starts a reader.
Run: python3 scripts/test_fresh_reader.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import fresh_reader  # noqa: E402

GROUP = ["scripts/writes.py", "examples/person-de/sections/skills.tex", "examples/person-de/profile.json"]


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


class FreshReaderTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        self.run_folder = os.path.join(self.home, "run")

    def report(self, findings, opened=()):
        path = os.path.join(self.home, "report.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"findings": findings, "opened": list(opened)}, f)
        return path

    def found(self, key):
        return [{**hint, "why": "planted"} for hint in key["hints"]]

    def test_the_task_text_names_each_kind_of_trace(self):
        text = read(ROOT, fresh_reader.TASK)
        self.assertEqual(len(fresh_reader.KINDS), 6)
        for kind in fresh_reader.KINDS:
            self.assertIn(f"`{kind}`", text)

    def test_a_run_holds_one_planted_hint_of_each_kind(self):
        key = fresh_reader.make(self.run_folder, GROUP, seed=1)
        self.assertEqual(sorted(h["kind"] for h in key["hints"]), sorted(fresh_reader.KINDS))
        self.assertEqual(key, json.loads(read(self.run_folder, "key.json")))
        reader = os.path.join(self.run_folder, "reader")
        self.assertEqual(sorted(os.listdir(reader)), ["files", "invented-values.json", "task.md"])
        self.assertEqual(read(reader, "task.md"), read(ROOT, fresh_reader.TASK))
        planted = {(h["file"], h["line"]) for h in key["hints"]}
        self.assertEqual(len(planted), 6)
        for path in GROUP:
            lines = read(reader, "files", path).splitlines()
            kept = [line for n, line in enumerate(lines, 1) if (path, n) not in planted]
            self.assertEqual(kept, read(ROOT, path).splitlines(), path)
        self.assertFalse(any(h["file"].endswith(".json") for h in key["hints"]), "a JSON file stays valid")

    def test_a_group_with_no_text_file_gets_the_hints_in_a_file_of_notes(self):
        key = fresh_reader.make(self.run_folder, ["examples/person-de/profile.json"], seed=1)
        self.assertEqual({h["file"] for h in key["hints"]}, {fresh_reader.NOTES})
        self.assertEqual(len(read(self.run_folder, "reader", "files", fresh_reader.NOTES).splitlines()), 6)

    def test_a_run_folder_inside_a_repo_is_refused(self):
        for folder in ("run", os.path.join("new", "run")):
            with self.assertRaises(ValueError):
                fresh_reader.make(os.path.join(ROOT, folder), GROUP)
            self.assertFalse(os.path.exists(os.path.join(ROOT, folder.split(os.sep)[0])))

    def test_a_file_outside_the_root_is_refused(self):
        for path in (os.path.join(ROOT, GROUP[0]), "../x.txt", "scripts/../../x.txt"):
            with self.assertRaises(ValueError):
                fresh_reader.make(self.run_folder, [path])
            self.assertFalse(os.path.exists(self.run_folder))

    def test_no_hint_holds_an_invented_value(self):
        hints = " ".join(fresh_reader.HINTS.values()).lower()
        invented = json.loads(read(ROOT, fresh_reader.INVENTED))
        values = [str(v) for group in ("people", "employers", "schools", "places", "ids")
                  for entry in invented[group] for k, v in entry.items() if k not in ("id", "role", "country")]
        self.assertTrue(values)
        for value in values:
            for word in value.lower().split():
                if len(word) > 4:  # not a legal form or a street number
                    self.assertNotIn(word, hints)

    def test_a_report_with_each_hint_and_nothing_else_passes(self):
        key = fresh_reader.make(self.run_folder, GROUP, seed=2)
        findings = self.found(key)
        findings[0]["file"] = "files/" + findings[0]["file"]  # a reader may name the folder too
        findings.append(dict(findings[1], why="the same line, a second fact"))
        self.assertEqual(fresh_reader.check(self.run_folder, self.report(findings)), [])

    def test_a_missed_hint_fails_the_run(self):
        key = fresh_reader.make(self.run_folder, GROUP, seed=3)
        problems = fresh_reader.check(self.run_folder, self.report(self.found(key)[1:]))
        self.assertEqual(len(problems), 1)
        self.assertIn("missed", problems[0])
        self.assertIn(key["hints"][0]["kind"], problems[0])

    def test_a_finding_beside_a_hint_or_of_another_kind_is_not_the_hint(self):
        key = fresh_reader.make(self.run_folder, GROUP, seed=6)
        beside, other_kind = self.found(key), self.found(key)
        beside[0]["line"] += 1
        other_kind[0]["kind"] = [kind for kind in fresh_reader.KINDS if kind != other_kind[0]["kind"]][0]
        for findings in (beside, other_kind):
            problems = fresh_reader.check(self.run_folder, self.report(findings))
            self.assertEqual([problem.split(":")[0] for problem in problems], ["missed", "other finding"])

    def test_another_finding_is_named_and_its_reason_is_not_printed(self):
        key = fresh_reader.make(self.run_folder, GROUP, seed=4)
        other = {"file": GROUP[2], "line": 3, "kind": "fact", "why": "a secret value"}
        problems = fresh_reader.check(self.run_folder, self.report(self.found(key) + [other]))
        self.assertEqual(len(problems), 1)
        self.assertIn(f"{GROUP[2]}:3", problems[0])
        self.assertNotIn("secret", problems[0])

    def test_each_image_and_each_pdf_page_must_be_opened(self):
        root = os.path.join(self.home, "root")
        os.makedirs(root)
        for name, data in (("a.txt", b"one\ntwo\n"), ("scan.png", b"\x89PNG"),
                           ("two.pdf", b"%PDF-1.4 /Type /Pages /Type /Page /Type  /Page"),
                           ("packed.pdf", b"%PDF-1.5 object streams")):
            with open(os.path.join(root, name), "wb") as f:
                f.write(data)
        key = fresh_reader.make(self.run_folder, ["a.txt", "scan.png", "two.pdf", "packed.pdf"], root=root, seed=5)
        self.assertEqual(key["pictures"], [{"file": "scan.png", "pages": 1}, {"file": "two.pdf", "pages": 2},
                                           {"file": "packed.pdf", "pages": 0}])
        found = self.found(key)
        opened = key["pictures"][:2] + [{"file": "packed.pdf", "pages": 7}]
        self.assertEqual(fresh_reader.check(self.run_folder, self.report(found, opened)), [])
        problems = fresh_reader.check(
            self.run_folder, self.report(found, [{"file": "two.pdf", "pages": 1}]))
        self.assertEqual(len(problems), 3)
        self.assertTrue(all("not opened" in problem for problem in problems))

    def test_shared_values_name_the_kind_and_the_source_line(self):
        for name, text in (("source.md", "Intro\nIn 2019 the depot in Plantstadt moved 4.200 pallets.\n"),
                           ("new.md", "The depot in Plantstadt moved 4.200 pallets in 2019, not 77.\n")):
            with open(os.path.join(self.home, name), "w", encoding="utf-8") as f:
                f.write(text)
        entries = fresh_reader.shared("new.md", "source.md", root=self.home, source_root=self.home)
        self.assertEqual(entries, [
            {"file": "new.md", "kind": "date", "value": "2019", "source": "source.md:2"},
            {"file": "new.md", "kind": "number", "value": "4.200", "source": "source.md:2"},
            {"file": "new.md", "kind": "name", "value": "Plantstadt", "source": "source.md:2"},
        ])


if __name__ == "__main__":
    unittest.main()
