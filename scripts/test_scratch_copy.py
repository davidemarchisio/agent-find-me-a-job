#!/usr/bin/env python3
"""Tests of the scratch copy of the personal folder: make, list, remove, and each refusal of remove.

Each folder is in a temporary place. The personal folder of the tests holds one invented file.
Run: python3 scripts/test_scratch_copy.py
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import scratch_copy  # noqa: E402
import settings  # noqa: E402


class ScratchCopyTest(unittest.TestCase):
    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base)
        self.my = os.path.join(self.base, "person")
        os.makedirs(os.path.join(self.my, "sections"))
        with open(os.path.join(self.my, "sections", "experience.tex"), "w", encoding="utf-8") as f:
            f.write("an invented line\n")
        self.temp = os.path.join(self.base, "temp")
        os.mkdir(self.temp)
        for patch in (mock.patch.dict(os.environ, {settings.VARIABLE: self.my}),
                      mock.patch.object(tempfile, "tempdir", self.temp)):
            patch.start()
            self.addCleanup(patch.stop)
        self.root = settings.path("scratch")

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = scratch_copy.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def make(self):
        code, out, _ = self.run_main("make")
        self.assertEqual(code, 0)
        return out.splitlines()[0]

    def refused(self, path, word):
        code, out, err = self.run_main("remove", path)
        self.assertEqual((code, out), (1, ""), err)
        self.assertIn(word, err)
        self.assertTrue(os.path.isfile(os.path.join(self.my, "sections", "experience.tex")))

    def test_scratch_root_is_below_the_temporary_folder(self):
        self.assertEqual(os.path.dirname(self.root), self.temp)

    def test_make_prints_the_full_path_and_the_line_for_the_tools(self):
        code, out, _ = self.run_main("make")
        copy, line = out.splitlines()[:2]
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isabs(copy))
        self.assertEqual(os.path.dirname(copy), self.root)
        self.assertEqual(line, f"export {settings.VARIABLE}={copy}")
        self.assertTrue(os.path.isfile(os.path.join(copy, scratch_copy.MARK)))
        with open(os.path.join(copy, "sections", "experience.tex"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "an invented line\n")
        self.assertEqual(os.stat(self.root).st_mode & 0o777, 0o700)

    def test_a_link_of_the_personal_folder_becomes_a_file_of_the_copy(self):
        """A change in the copy never reaches the real folder through a link."""
        os.symlink(os.path.join(self.my, "sections"), os.path.join(self.my, "link"))
        os.symlink(os.path.join(self.my, "nothing"), os.path.join(self.my, "dead"))  # a link to nothing is left out
        copy = self.make()
        self.assertFalse(os.path.islink(os.path.join(copy, "link")))
        self.assertFalse(os.path.lexists(os.path.join(copy, "dead")))
        with open(os.path.join(copy, "link", "experience.tex"), "w", encoding="utf-8") as f:
            f.write("changed\n")
        with open(os.path.join(self.my, "sections", "experience.tex"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "an invented line\n")

    def test_a_copy_that_failed_leaves_no_part_of_the_data(self):
        def fails(source, copy, **options):
            os.mkdir(os.path.join(copy, "sections"))
            self.assertTrue(os.path.isfile(os.path.join(copy, scratch_copy.MARK)))  # the mark is there first
            raise OSError("no space")
        with mock.patch.object(scratch_copy.shutil, "copytree", fails):
            code, out, err = self.run_main("make")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("cannot be read or written", err)
        self.assertEqual(os.listdir(self.root), [])
        self.assertTrue(os.path.isfile(os.path.join(self.my, "sections", "experience.tex")))

    def test_make_refuses_a_scratch_root_that_is_a_link(self):
        """Another user of the computer can make the name of the scratch root first, as a link to a folder of that user."""
        other = os.path.join(self.base, "other")
        os.mkdir(other, 0o755)
        os.symlink(other, self.root)
        code, out, err = self.run_main("make")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("scratch root", err)
        self.assertEqual((os.listdir(other), os.stat(other).st_mode & 0o777), ([], 0o755))

    def test_two_copies_get_two_folders(self):
        self.assertNotEqual(self.make(), self.make())

    def test_make_with_no_personal_folder_fails(self):
        with mock.patch.dict(os.environ, {settings.VARIABLE: os.path.join(self.base, "nothing")}):
            code, out, err = self.run_main("make")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no personal folder", err)

    def test_list_shows_each_copy_with_its_date(self):
        self.assertEqual(self.run_main("list"), (0, "no scratch copy\n", ""))
        copies = sorted([self.make(), self.make()])
        os.mkdir(os.path.join(self.root, "other"))  # a folder with no mark is no copy
        code, out, _ = self.run_main("list")
        lines = out.splitlines()
        self.assertEqual(code, 0)
        self.assertEqual(sorted(line.split("  ", 1)[1] for line in lines), copies)
        for line in lines:
            self.assertRegex(line, r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}  /")

    def test_remove_deletes_a_copy_and_nothing_else(self):
        keep, copy = self.make(), self.make()
        code, out, _ = self.run_main("remove", copy)
        self.assertEqual((code, out), (0, f"removed: {copy}\n"))
        self.assertFalse(os.path.exists(copy))
        self.assertTrue(os.path.isdir(keep))
        self.assertTrue(os.path.isfile(os.path.join(self.my, "sections", "experience.tex")))

    def test_remove_refuses_a_relative_path(self):
        copy = self.make()
        with contextlib.chdir(self.root):
            self.refused(os.path.basename(copy), "full path")
        self.assertTrue(os.path.isdir(copy))

    def test_remove_refuses_the_personal_folder_and_a_part_of_it(self):
        self.refused(self.my, "personal folder")
        self.refused(os.path.join(self.my, "sections"), "personal folder")
        self.refused(self.base, "personal folder")  # a folder that holds the personal folder

    def test_remove_refuses_the_personal_folder_with_a_mark_in_the_scratch_root(self):
        copy = self.make()
        with mock.patch.dict(os.environ, {settings.VARIABLE: copy}):
            code, _, err = self.run_main("remove", copy)
        self.assertEqual(code, 1)
        self.assertIn("personal folder", err)
        self.assertTrue(os.path.isdir(copy))

    def test_remove_refuses_the_default_personal_folder(self):
        self.refused(os.path.join(settings.ROOT, "my"), "personal folder")

    def test_remove_refuses_a_link_to_the_personal_folder(self):
        os.makedirs(self.root)
        link = os.path.join(self.root, "link")
        os.symlink(self.my, link)
        self.refused(link, "personal folder")
        with open(os.path.join(self.my, scratch_copy.MARK), "w", encoding="utf-8"):
            pass  # also with a mark in the folder that the link names
        self.refused(link, "personal folder")

    def test_remove_refuses_a_link_to_a_copy(self):
        copy = self.make()
        link = os.path.join(self.root, "link")
        os.symlink(copy, link)
        self.refused(link, "link")
        self.assertTrue(os.path.isdir(copy))

    def test_remove_refuses_a_path_outside_the_scratch_root(self):
        other = os.path.join(self.base, "other")
        os.mkdir(other)
        with open(os.path.join(other, scratch_copy.MARK), "w", encoding="utf-8"):
            pass
        self.refused(other, "scratch root")
        self.refused(os.path.join(self.make(), "sections"), "scratch root")  # a part of a copy
        self.refused(self.root, "scratch root")
        self.assertTrue(os.path.isdir(other))

    def test_remove_refuses_a_path_with_two_dots(self):
        copy = self.make()
        self.refused(os.path.join(copy, "..", os.path.basename(copy)), "scratch root")
        self.assertTrue(os.path.isdir(copy))

    def test_remove_refuses_a_folder_with_no_mark(self):
        os.makedirs(os.path.join(self.root, "other"))
        self.refused(os.path.join(self.root, "other"), "no mark")
        self.refused(os.path.join(self.root, "nothing"), "no mark")
        self.assertTrue(os.path.isdir(os.path.join(self.root, "other")))

    def test_wrong_arguments_give_the_usage(self):
        for args in ((), ("remove",), ("make", "x"), ("delete", "x")):
            code, out, err = self.run_main(*args)
            self.assertEqual((code, out), (2, ""), args)
            self.assertIn("scratch_copy.py make", err)


if __name__ == "__main__":
    unittest.main()
