"""An unusable jobs.json is a refusal, never an empty list: adding, changing or
removing a folder must not overwrite the jobs in it, and the status and the stale
check must say so instead of going quiet."""

import unittest

from keepsake.config import ConfigError
from tests.test_service import Base

BAD = "{this is not json"


class UnusableJobsFile(Base):
    def setUp(self):
        super().setUp()
        self.add()
        self.path = self.cfg.jobs_file
        self.good = self.path.read_text()

    def break_file(self):
        self.path.write_text(BAD)

    def test_add_refuses_and_leaves_the_file_alone(self):
        self.break_file()
        with self.assertRaises(ConfigError) as ctx:
            self.svc.add_job({"name": "docs", "root": "sources", "source": "Documents"})
        self.assertIn("jobs.json", str(ctx.exception))
        self.assertEqual(self.path.read_text(), BAD)

    def test_update_and_remove_refuse_and_leave_the_file_alone(self):
        self.break_file()
        with self.assertRaises(ConfigError):
            self.svc.update_job("photos", {"enabled": False})
        with self.assertRaises(ConfigError):
            self.svc.remove_job("photos")
        self.assertEqual(self.path.read_text(), BAD)

    def test_a_mended_file_works_again_with_its_jobs_intact(self):
        self.break_file()
        with self.assertRaises(ConfigError):
            self.add(name="docs", source="Documents")
        self.path.write_text(self.good)
        self.add(name="docs", source="Documents", dest="docs")
        self.assertEqual(sorted(j["name"] for j in self.svc.status()["jobs"]),
                         ["docs", "photos"])

    def test_status_says_so(self):
        self.break_file()
        status = self.svc.status()
        self.assertIn("jobs.json", status["jobs_error"])
        self.assertTrue(any(a["job"] == "jobs.json" for a in status["attention"]))
        self.assertGreaterEqual(status["attention_count"], 1)

    def test_status_is_clean_when_the_file_is_fine(self):
        status = self.svc.status()
        self.assertEqual(status["jobs_error"], "")
        self.assertEqual(status["attention_count"], 0)

    def test_check_stale_alerts_once_and_is_not_silent(self):
        self.break_file()
        self.svc.check_stale()
        self.svc.check_stale()
        failed = [e for e in self.rec.events if e.get("job") == "jobs.json"]
        self.assertEqual(len(failed), 1, self.rec.events)
        self.assertEqual(failed[0]["event"], "failed")
        self.assertIn("jobs.json", failed[0]["message"])


if __name__ == "__main__":
    unittest.main()
