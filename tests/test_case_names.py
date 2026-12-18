"""Names that differ only by letter case. APFS and the iCloud folder treat them as
one name, so the reserved names must be matched case-insensitively and two source
names that fold together must be refused, not left to fight on every run."""

import os
import shutil
import unittest
from unittest import mock

from keepsake import engine as syncer
from keepsake.engine import Refused, RunReport, is_reserved_name, run_job, scan_source
from tests.helpers import write
from tests.test_trust import NOW, Base


class FakeEntry:
    def __init__(self, name, is_dir=False):
        self.name, self._dir = name, is_dir

    def is_symlink(self):
        return False

    def is_dir(self, follow_symlinks=True):
        return self._dir

    def is_file(self, follow_symlinks=True):
        return not self._dir

    def stat(self, follow_symlinks=True):
        return os.stat_result((0o100644, 0, 0, 1, 0, 0, 5, 0, 1, 0))


class FakeScan:
    def __init__(self, entries):
        self.entries = entries

    def __enter__(self):
        return iter(self.entries)

    def __exit__(self, *exc):
        return False


class ReservedNames(Base):
    def test_the_check_ignores_case(self):
        for name in (".deleted", ".DELETED", ".Removed", ".RESTORED", ".Keepsake-Owner"):
            self.assertTrue(is_reserved_name(name), name)
        self.assertFalse(is_reserved_name("deleted"))
        self.assertFalse(is_reserved_name(".deleted-old"))

    def test_a_source_folder_with_a_reserved_name_in_other_case_refuses_the_run(self):
        self.run_it()
        for name in (".DELETED", ".Removed", ".RESTORED", ".Keepsake-Owner"):
            write(self.src / name / "x.txt", "x")
            r = run_job(self.cfg, self.job, now=NOW)
            self.assertEqual(r.result, "failed", name)
            self.assertIn("keeps for its own use", r.error)
            shutil.rmtree(self.src / name, ignore_errors=True)

    def test_prune_leaves_a_reserved_folder_whatever_its_case(self):
        job_dir = self.tmp / "prune"
        for name in (".DELETED", ".Removed", "empty-and-ours"):
            (job_dir / name).mkdir(parents=True)
        fd = os.open(job_dir, os.O_RDONLY)
        try:
            syncer.prune_empty_dirs(fd)
        finally:
            os.close(fd)
        self.assertTrue((job_dir / ".DELETED").is_dir())
        self.assertTrue((job_dir / ".Removed").is_dir())
        self.assertFalse((job_dir / "empty-and-ours").exists())


class CaseCollisions(Base):
    def scan(self, entries):
        with mock.patch.object(syncer.os, "scandir", lambda fd: FakeScan(entries)):
            return scan_source(os.open(self.src, os.O_RDONLY), [], RunReport(self.job))

    def test_two_names_that_differ_only_by_case_are_refused_and_named(self):
        with self.assertRaises(Refused) as ctx:
            self.scan([FakeEntry("Photo.JPG"), FakeEntry("photo.jpg")])
        text = str(ctx.exception)
        self.assertIn("'Photo.JPG'", text)
        self.assertIn("'photo.jpg'", text)
        self.assertIn("letter case", text)

    def test_a_file_and_a_folder_that_fold_together_are_refused(self):
        with self.assertRaises(Refused):
            self.scan([FakeEntry("Trips", True), FakeEntry("trips")])

    def test_different_names_are_fine(self):
        out = self.scan([FakeEntry("a.jpg"), FakeEntry("b.jpg")])
        self.assertEqual(sorted(out), ["a.jpg", "b.jpg"])

    def test_a_real_collision_refuses_the_run_and_copies_nothing(self):
        write(self.src / "Case.txt", "1")
        try:
            write(self.src / "case.txt", "2")
            if len(list(self.src.glob("[Cc]ase.txt"))) < 2:
                self.skipTest("this volume ignores letter case, so it cannot hold both")
        except OSError:
            self.skipTest("this volume ignores letter case")
        r = run_job(self.cfg, self.job, now=NOW)
        self.assertEqual(r.result, "failed")
        self.assertIn("letter case", r.error)
        self.assertFalse((self.dest / "2025").exists())


if __name__ == "__main__":
    unittest.main()
