#!/usr/bin/env python3
"""Tests of the backup of the personal folder: what is in the file, what stays out, what is deleted, and that
a failure is one line and stops nothing.

The personal folder of the tests is a copy of an example person in a temporary place, and the backup folder is
beside it. No test reads or writes another folder.
Run: python3 scripts/test_backup.py
"""
import contextlib
import datetime as dt
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.dont_write_bytecode = True
import backup  # noqa: E402
import scratch_copy  # noqa: E402
import settings  # noqa: E402

NOW = dt.datetime(2030, 6, 3, 10, 0, 0)


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base)
        self.my, self.copies = os.path.join(self.base, "my"), os.path.join(self.base, "copies")
        shutil.copytree(os.path.join(ROOT, "examples", "person-de"), self.my)
        os.mkdir(self.copies)
        patch = mock.patch.dict(os.environ, {settings.VARIABLE: self.my})
        patch.start()
        self.addCleanup(patch.stop)
        settings.set("computer.backup_folder", self.copies)

    def put(self, path, text="x", folder=None):
        path = os.path.join(folder or self.my, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def held(self, path):
        with zipfile.ZipFile(path) as z:
            return set(z.namelist())

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = backup.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_the_file_holds_the_personal_folder_and_only_the_user_can_read_it(self):
        path = backup.make(NOW)
        self.assertEqual(os.path.dirname(path), self.copies)
        self.assertRegex(os.path.basename(path), r"^job-search-backup-[0-9a-f]{8}-20300603-100000\.zip$")
        self.assertEqual(os.listdir(self.copies), [os.path.basename(path)])  # no temporary file is left
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        target = os.path.join(self.base, "back")
        with zipfile.ZipFile(path) as z:
            z.extractall(target)
        for folder, _, names in os.walk(self.my):  # each file of the example person comes back as it was
            for name in names:
                file = os.path.join(folder, name)
                with open(file, "rb") as f, open(os.path.join(target, os.path.relpath(file, self.my)), "rb") as g:
                    self.assertEqual(f.read(), g.read(), name)

    def test_the_database_is_copied_in_a_whole_state_while_a_search_writes(self):
        os.makedirs(os.path.dirname(settings.path("database")), exist_ok=True)
        con = sqlite3.connect(settings.path("database"))
        self.addCleanup(con.close)
        con.execute("pragma journal_mode=wal")  # the last rows are in a second file beside the database
        con.execute("create table t (n integer)")
        con.execute("insert into t values (7)")
        con.commit()
        con.execute("insert into t values (8)")  # not committed: no part of a whole state
        path = backup.make(NOW)
        self.assertFalse([name for name in self.held(path) if name.endswith(("-wal", "-shm", "-journal"))])
        with zipfile.ZipFile(path) as z:
            z.extract("search/job-search.db", self.base)
        copy = sqlite3.connect(os.path.join(self.base, "search", "job-search.db"))
        self.addCleanup(copy.close)
        self.assertEqual(copy.execute("select n from t").fetchall(), [(7,)])

    def test_files_that_can_be_made_again_stay_out(self):
        settings.set("computer.profiles.form_browser", os.path.join(self.my, "own-profile"))
        for path in ("browser-profiles/a/Cookies", "own-profile/Cookies", "search/backups/job-search-1.db",
                     "logs/setup-region-de-page-1.md", "logs/setup-sources-de-page-1.json", "logs/install.log"):
            self.put(path)
        kept = ("logs/model-calls.jsonl", "search/ads/an-ad.md", "search/runs/2030-06-03-daily/pass.json", ".git/HEAD",
                "applications/a-page-1/cv.tex")
        for path in kept:
            self.put(path)
        held = self.held(backup.make(NOW))
        self.assertLessEqual(set(kept), held)
        self.assertEqual([name for name in held if name.startswith(("browser-profiles/a", "own-profile/", "search/backups/"))
                          or name.startswith("logs/") and name not in kept and not name.endswith("/")], [])

    def test_a_link_is_followed_with_no_circle_and_a_dead_link_stops_nothing(self):
        self.put("certificate.pdf", folder=os.path.join(self.base, "other"))
        os.symlink(os.path.join(self.base, "other"), os.path.join(self.my, "documents", "linked"))
        os.symlink(os.path.join(self.my, "sections"), os.path.join(self.my, "a-link"))
        os.symlink(self.my, os.path.join(self.my, "circle"))
        os.symlink(os.path.join(self.my, "steps"), os.path.join(self.my, "region", "to-steps"))  # two links that lead to each other
        os.symlink(os.path.join(self.my, "region"), os.path.join(self.my, "steps", "to-region"))
        os.symlink(self.copies, os.path.join(self.my, "copies"))  # the backups are no part of a backup
        self.put("old.txt", folder=self.copies)
        os.symlink(os.path.join(self.base, "nothing"), os.path.join(self.my, "dead"))
        held = self.held(backup.make(NOW))
        self.assertLessEqual({"documents/linked/certificate.pdf", "a-link/skills.tex", "sections/skills.tex",
                              "steps/apply.md", "region/de/region.json"}, held)  # a folder keeps its own place too
        self.assertFalse([name for name in held if name.startswith(("circle/", "copies/", "dead"))])

    def test_it_keeps_the_newest_seven_and_deletes_no_other_file(self):
        first = backup.make(NOW)
        other = [self.put(name, folder=self.copies) for name in (
            "job-search-backup-00000000-20200101-100000.zip",  # the backup of another personal folder
            "my-photos.zip", os.path.basename(first) + ".txt", "a-" + os.path.basename(first))]
        os.mkdir(os.path.join(self.copies, os.path.basename(first).replace("20300603", "20200101")))  # a folder is no backup
        made = [first] + [backup.make(NOW + dt.timedelta(days=day)) for day in range(1, 10)]
        self.assertEqual([path for path in made if os.path.exists(path)], made[-7:])
        self.assertTrue(all(os.path.isfile(path) for path in other))
        self.assertEqual(len(os.listdir(self.copies)), 7 + len(other) + 1)
        older = backup.make(NOW - dt.timedelta(days=900))  # the clock of the computer was wrong: the new file stays
        self.assertTrue(os.path.exists(older))

    def test_the_rest_of_a_stopped_backup_is_deleted_after_a_day(self):
        name = os.path.basename(backup.make(NOW))
        old, new, other = (self.put(file, folder=self.copies) for file in (
            name.replace("0603", "0601") + ".part", name.replace("0603", "0602") + ".part", "a-letter.part"))
        for file in (old, other):
            os.utime(file, (0, 0))
        backup.make(NOW + dt.timedelta(days=1))
        self.assertEqual([os.path.exists(file) for file in (old, new, other)], [False, True, True])

    def test_a_backup_that_fails_leaves_no_file_and_deletes_none(self):
        made = [backup.make(NOW + dt.timedelta(days=day)) for day in range(7)]
        before = sorted(os.listdir(self.copies))
        later = NOW + dt.timedelta(days=8)
        with mock.patch.object(backup.zipfile.ZipFile, "testzip", lambda self: "profile.json"):  # the read shows an error
            with self.assertRaises(backup.Refused):
                backup.make(later)
        with mock.patch.object(backup.zipfile.ZipFile, "write", side_effect=OSError(28, "no space")):
            line = backup.daily(later)
        self.assertTrue(line.startswith("Backup failed: "), line)
        self.assertNotIn("\n", line)
        self.assertEqual(sorted(os.listdir(self.copies)), before)
        self.assertEqual(len(made), 7)

    @unittest.skipIf(os.getuid() == 0, "the administrator can read each file")
    def test_a_file_or_a_folder_that_cannot_be_read_fails_the_backup_and_is_named(self):
        os.mkdir(os.path.join(self.my, "documents", "closed"))
        self.put("documents/closed.pdf")
        for name in ("closed", "closed.pdf"):
            place = os.path.join(self.my, "documents", name)
            os.chmod(place, 0)
            try:
                with self.assertRaisesRegex(backup.Refused, f"documents/{name}$"):
                    backup.make(NOW)
            finally:
                os.chmod(place, 0o700)
        self.assertEqual(os.listdir(self.copies), [])

    def test_a_backup_folder_that_is_gone_or_inside_is_refused_and_not_made(self):
        os.rmdir(self.copies)
        self.assertIn("Backup failed: ", backup.daily(NOW))
        self.assertFalse(os.path.exists(self.copies))
        code, out, err = self.run_main()
        self.assertEqual((code, out), (1, ""))
        self.assertIn(self.copies, err)
        for folder in (self.my, os.path.join(self.my, "documents"), os.path.join(ROOT, "docs")):
            settings.set("computer.backup_folder", folder)
            with self.assertRaises(backup.Refused):
                backup.make(NOW)

    def test_one_backup_a_day_and_none_with_no_folder(self):
        line = backup.daily(NOW)
        self.assertIn(os.listdir(self.copies)[0], line)
        self.assertIsNone(backup.daily(NOW + dt.timedelta(hours=5)))
        self.assertEqual(len(os.listdir(self.copies)), 1)
        self.assertIsNotNone(backup.daily(NOW + dt.timedelta(days=1)))
        for change in (lambda: settings.set("computer.backup_folder", "none"), lambda: settings.clear("computer.backup_folder")):
            change()
            self.assertIsNone(backup.daily(NOW + dt.timedelta(days=5)))
            code, out, _ = self.run_main()
            self.assertEqual(code, 0)
            self.assertIn("no backup", out)
        self.assertEqual(len(os.listdir(self.copies)), 2)

    def test_a_scratch_copy_makes_no_backup(self):
        self.put(scratch_copy.MARK)
        self.assertIsNone(backup.daily(NOW))
        self.assertIn("scratch copy", self.run_main()[1])
        self.assertEqual(os.listdir(self.copies), [])

    def test_the_command_prints_the_full_path_and_the_list_shows_each_backup(self):
        self.assertIn("no backup", self.run_main("list")[1])
        code, out, _ = self.run_main()
        path = os.path.join(self.copies, os.listdir(self.copies)[0])
        self.assertEqual((code, out.count(path)), (0, 1))
        other = self.put("job-search-backup-00000000-20200101-100000.zip", folder=self.copies)
        self.put("my-photos.zip", folder=self.copies)
        lines = self.run_main("list")[1].splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(other in lines[0] and "another personal folder" in lines[0] and "2020-01-01 10:00" in lines[0], lines)
        self.assertTrue(path in lines[1] and "another" not in lines[1], lines)
        self.assertEqual(self.run_main("restore")[0], 2)


if __name__ == "__main__":
    unittest.main()
