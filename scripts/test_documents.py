#!/usr/bin/env python3
"""Tests of the documents to attach: the list, its approval, the small versions and the pick.

- For the example person: a test document gets a small version, and `pick` gives the file that the list names.
- A file is given only when the user approved its entry, and when the entry and the file did not change after that.
- With a size limit, `pick` gives the small version of a file that is too large, and no file when none fits.

Run: python3 scripts/test_documents.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import documents  # noqa: E402
import make_cv_file  # noqa: E402
import settings  # noqa: E402

PERSON = os.path.join(ROOT, "examples", "person-de")
GS = shutil.which("gs")
SIDE = 800  # the points of one side of the picture of the test document


def scan():
    """The bytes of a PDF of one page that holds one picture with many points, as a scanned certificate does."""
    state, points = 1, bytearray()
    for _ in range(SIDE * SIDE):  # the same picture in each run, and one that does not pack well
        state = (state * 1103515245 + 12345) % 2 ** 31
        points.append(state >> 16 & 255)
    picture, shown = zlib.compress(bytes(points)), b"q 144 0 0 144 0 0 cm /P Do Q"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 144 144] /Contents 5 0 R /Resources << /XObject << /P 4 0 R >> >> >>",
        b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray /BitsPerComponent 8"
        b" /Filter /FlateDecode /Length %d >>\nstream\n%s\nendstream" % (SIDE, SIDE, len(picture), picture),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(shown), shown),
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return out + (b"xref\n0 6\n0000000000 65535 f \n%strailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
                  % (table, len(out)))


def call(*args):
    """Run the command. Returns (exit code, output, error output)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = documents.main(list(args))
    return code, out.getvalue(), err.getvalue()


class DocumentsTest(unittest.TestCase):
    def setUp(self):
        self.my = os.path.join(tempfile.mkdtemp(), "person")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.my))
        shutil.copytree(PERSON, self.my)
        before = os.environ.get(settings.VARIABLE)
        os.environ[settings.VARIABLE] = self.my
        self.addCleanup(lambda: os.environ.pop(settings.VARIABLE) if before is None
                        else os.environ.__setitem__(settings.VARIABLE, before))
        self.folder = settings.path("documents")

    def write(self, name, data):
        with open(os.path.join(self.folder, name), "wb") as f:
            f.write(data)
        return os.path.join(self.folder, name)

    def add(self, name, kind="certificate", label="Staplerschein"):
        self.assertEqual(call("add", name, "--kind", kind, "--label", label)[0], 0)

    def test_the_list_of_the_example_person_starts_empty_and_names_each_file_with_no_entry(self):
        code, out, _ = call("list")
        self.assertEqual(code, 0)
        self.assertIn("0 entries", out)
        self.assertIn("no entry: cv.txt", out)

    @unittest.skipUnless(GS, "Ghostscript is not installed")
    def test_a_test_document_gets_a_small_version_and_pick_gives_the_file_that_the_list_names(self):
        path = self.write("staplerschein.pdf", scan())
        self.write("zeugnis.pdf", make_cv_file.pdf("Arbeitszeugnis"))
        self.add("staplerschein.pdf")
        self.add("zeugnis.pdf", "reference", "Arbeitszeugnis Probe Spedition KG")
        self.assertEqual(call("approve")[0], 0)
        code, out, _ = call("small")
        self.assertEqual(code, 0, out)
        small = os.path.join(self.folder, "small", "staplerschein.pdf")
        self.assertLess(os.path.getsize(small), os.path.getsize(path) // 2)
        with open(small, "rb") as f:
            self.assertTrue(f.read().startswith(b"%PDF-"))
        self.assertFalse(os.path.exists(os.path.join(self.folder, "small", "zeugnis.pdf")))  # it did not get smaller
        # With no limit: the file of the user. With a limit: the small version of the file that is too large.
        self.assertEqual(call("pick", "staplerschein.pdf"), (0, path + "\n", ""))
        limit = str(os.path.getsize(small) // 1000 + 1)
        code, out, _ = call("pick", "zeugnis.pdf", "staplerschein.pdf", "--max-kb", limit)
        self.assertEqual((code, out.splitlines()), (0, [os.path.join(self.folder, "zeugnis.pdf"), small]))
        # A small version that changed after it was made is not given.
        with open(small, "ab") as f:
            f.write(b"\n")
        self.assertEqual(call("pick", "staplerschein.pdf", "--max-kb", limit)[0], 1)
        self.assertEqual(call("small")[0], 0)
        self.assertEqual(call("pick", "staplerschein.pdf", "--max-kb", limit), (0, small + "\n", ""))
        # A new file under the same name: the small version is of the old file and is not given.
        self.write("staplerschein.pdf", scan() + b"\n")
        self.assertEqual(call("approve")[0], 0)
        code, out, err = call("pick", "staplerschein.pdf", "--max-kb", limit)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("too large", err)

    def test_pick_gives_no_file_before_the_approval_and_after_a_change(self):
        path = self.write("zeugnis.pdf", make_cv_file.pdf("Arbeitszeugnis"))
        self.add("zeugnis.pdf", "reference", "Arbeitszeugnis")
        code, out, err = call("pick", "zeugnis.pdf")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("not approved", err)
        self.assertEqual(call("approve")[0], 0)
        self.assertEqual(call("pick", "zeugnis.pdf"), (0, path + "\n", ""))
        self.assertIn("approved", call("list")[1])
        # Another label for the same file: the approval is gone.
        self.add("zeugnis.pdf", "certificate", "Abschlusszeugnis")
        self.assertEqual(call("pick", "zeugnis.pdf")[0], 1)
        self.assertEqual(call("approve")[0], 0)
        # Another file under the same name: the approval is gone.
        self.write("zeugnis.pdf", make_cv_file.pdf("another text"))
        self.assertEqual(call("pick", "zeugnis.pdf")[0], 1)
        self.assertIn("not approved", call("list")[1])

    def test_one_bad_name_gives_no_file_at_all(self):
        self.write("zeugnis.pdf", make_cv_file.pdf("Arbeitszeugnis"))
        self.add("zeugnis.pdf")
        self.assertEqual(call("approve")[0], 0)
        code, out, err = call("pick", "zeugnis.pdf", "cv.txt")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("not in the list: cv.txt", err)

    def test_a_too_large_file_with_no_small_version_is_not_given(self):
        self.write("zeugnis.pdf", make_cv_file.pdf("word " * 4000))
        self.add("zeugnis.pdf")
        self.assertEqual(call("approve")[0], 0)
        code, out, err = call("pick", "zeugnis.pdf", "--max-kb", "1")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("too large", err)

    def test_add_refuses_a_file_outside_the_folder_a_missing_file_and_a_wrong_kind(self):
        outside = os.path.join(self.my, "facts.md")
        for args in (("add", outside, "--kind", "certificate", "--label", "x"),
                     ("add", "../facts.md", "--kind", "certificate", "--label", "x"),
                     ("add", "none.pdf", "--kind", "certificate", "--label", "x"),
                     ("add", "cv.txt", "--kind", "letter", "--label", "x"),
                     ("add", "cv.txt", "--kind", "certificate", "--label", " ")):
            with self.subTest(args=args):
                self.assertEqual(call(*args)[0], 2)
        self.assertEqual(documents.load(), [])

    def test_a_link_is_no_file_of_the_folder_and_a_missing_file_stops_the_approval_and_the_pick(self):
        os.symlink(os.path.join(self.my, "facts.md"), os.path.join(self.folder, "link.pdf"))
        self.assertEqual(call("add", "link.pdf", "--kind", "other", "--label", "x")[0], 2)
        path = self.write("zeugnis.pdf", make_cv_file.pdf("Arbeitszeugnis"))
        self.add("zeugnis.pdf")
        self.assertEqual(call("approve")[0], 0)
        os.unlink(path)
        code, out, err = call("pick", "zeugnis.pdf")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("the file is missing: zeugnis.pdf", err)
        self.assertEqual(call("approve")[0], 2)
        self.assertEqual(call("pick", "cv.txt", "--max-kb", "0")[0], 2)

    def test_remove_takes_the_entry_and_keeps_the_file(self):
        path = self.write("zeugnis.pdf", make_cv_file.pdf("Arbeitszeugnis"))
        self.add("zeugnis.pdf")
        self.assertEqual(call("remove", "zeugnis.pdf")[0], 0)
        self.assertTrue(os.path.exists(path))
        self.assertIn("0 entries", call("list")[1])
        self.assertEqual(call("remove", "zeugnis.pdf")[0], 2)

    def test_a_list_that_cannot_be_read_stops_each_command(self):
        for text in ("{", '{"format": 1, "files": ""}', '{"format": 1, "files": ["x"]}'):
            with open(settings.path("document-list"), "w", encoding="utf-8") as f:
                f.write(text)
            for args in (("list",), ("approve",), ("small",), ("pick", "cv.txt"),
                         ("add", "cv.txt", "--kind", "other", "--label", "x")):
                self.assertEqual(call(*args)[0], 2, args)
            with open(settings.path("document-list"), encoding="utf-8") as f:
                self.assertEqual(f.read(), text)

    def test_the_list_file_holds_the_format_number(self):
        self.add("cv.txt", "other", "CV text")
        with open(settings.path("document-list"), encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual(saved["format"], settings.FORMAT)
        self.assertEqual(saved["files"], [{"file": "cv.txt", "kind": "other", "label": "CV text"}])


if __name__ == "__main__":
    unittest.main()
