#!/usr/bin/env python3
"""Tests of the tracked lists: invented values, public names, shared values, approved files.

Run: python3 scripts/test_lists.py
"""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INVENTED = "examples/invented-values.json"
PUBLIC = "scripts/public-names.json"
SHARED = "scripts/shared-values.json"
APPROVED = "scripts/approved-files.txt"
PART = "optional/restricted-sources/"  # the one folder that a user can delete

KINDS = {"job source", "ATS host", "tool", "licence address", "upstream address", "reference"}
# Numbers that the Bundesnetzagentur keeps free for media productions, as digits.
FREE_PHONES = re.compile(r"49(3023125\d{3}|176040690\d{2})")


def load(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return json.load(f)


def strings(node):
    """Each string value of a JSON tree."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from strings(value)


def approved():
    with open(os.path.join(ROOT, APPROVED), encoding="utf-8") as f:
        lines = [line.rstrip("\n") for line in f if line.strip() and not line.startswith("#")]
    return [line.split("\t") for line in lines]


class ListsTest(unittest.TestCase):
    def test_approved_list_names_a_kind_and_a_file_that_exists(self):
        for entry in approved():
            self.assertEqual(len(entry), 2, entry)
            kind, path = entry
            self.assertIn(kind, ("new", "rewritten", "copied"), path)
            if path.startswith(PART) and not os.path.isdir(os.path.join(ROOT, PART)):
                continue  # the optional part can be deleted as a whole: its lines stay on the list
            self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)

    def test_the_lists_are_on_the_approved_list(self):
        paths = [path for _, path in approved()]
        self.assertEqual(paths, sorted(set(paths)), "sorted, each path one time")
        for path in (INVENTED, PUBLIC, SHARED, APPROVED):
            self.assertIn(path, paths)

    def test_each_public_name_has_a_link(self):
        names = load(PUBLIC)["names"]
        self.assertTrue(names)
        for entry in names:
            self.assertTrue(entry["name"])
            self.assertIn(entry["kind"], KINDS, entry["name"])
            self.assertTrue(entry["values"], entry["name"])
            self.assertRegex(entry["link"], r"^https://[^/\s]+\.[a-z]+/", entry["name"])
        seen = [entry["name"].lower() for entry in names]
        self.assertEqual(len(seen), len(set(seen)), "each name one time")

    def test_invented_emails_and_domains_are_reserved(self):
        data = load(INVENTED)
        for key in ("people", "employers", "schools", "places", "ids"):
            self.assertIn(key, data)
        for text in strings({k: v for k, v in data.items() if k not in ("about", "rules")}):
            if "@" in text or re.fullmatch(r"[\w.-]+\.[a-z]{2,}", text):
                self.assertTrue(text.endswith(".example"), text)

    def test_invented_phones_belong_to_nobody(self):
        phones = [p["phone"] for p in load(INVENTED)["people"] if "phone" in p]
        self.assertTrue(phones)
        for phone in phones:
            self.assertIsNotNone(FREE_PHONES.fullmatch(re.sub(r"\D", "", phone)), phone)
        self.assertEqual(len(phones), len(set(phones)))

    def test_shared_values_start_empty_or_complete(self):
        for entry in load(SHARED)["values"]:
            if str(entry.get("file", "")).startswith(PART) and not os.path.isdir(os.path.join(ROOT, PART)):
                continue  # the optional part can be deleted as a whole: its entries stay on the list
            self.assertEqual(sorted(entry), ["file", "kind", "source", "value"])
            self.assertIn(entry["kind"], ("number", "date", "place", "name"))
            self.assertTrue(entry["value"])
            self.assertRegex(entry["source"], r".:\d+$")  # the source file and its line
            self.assertTrue(os.path.isfile(os.path.join(ROOT, entry["file"])), entry["file"])


if __name__ == "__main__":
    unittest.main()
