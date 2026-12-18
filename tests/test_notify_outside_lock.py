"""Alerts are sent after the service lock is released, so a slow or hanging
channel cannot freeze the status page and every other action behind it."""

import unittest
from datetime import timedelta

from keepsake.config import Job, JobStore
from tests.helpers import write
from tests.test_service import T0, Base


class LockProbe:
    """A notifier that records whether the service lock was held while it ran."""

    def __init__(self, svc):
        self.svc = svc
        self.held = []
        self.events = []

    def send(self, event):
        # The lock is re-entrant, so ask whether THIS thread holds it.
        self.held.append(self.svc.lock._is_owned())
        self.events.append(event["event"])


class NotifyOutsideLock(Base):
    def setUp(self):
        super().setUp()
        self.probe = LockProbe(self.svc)
        self.svc.notifiers = [self.probe]
        JobStore(self.cfg).save([Job(name="photos", root="sources", source="Photos",
                                     dest="photos")])

    def test_failed_and_recovered_alerts_are_sent_without_the_lock(self):
        self.svc.run_next()
        for p in (self.tmp / "sources/Photos").rglob("*.jpg"):
            p.unlink()
        self.clock.now = T0 + timedelta(hours=25)
        self.svc.run_next()
        write(self.tmp / "sources/Photos/2025/new.jpg", "n")
        self.clock.now = T0 + timedelta(hours=28)
        self.svc.sync_now("photos", True)
        self.svc.run_next()
        self.assertEqual(self.probe.events, ["failed", "recovered"])
        self.assertEqual(self.probe.held, [False, False],
                         "an alert was sent while the service lock was held")


if __name__ == "__main__":
    unittest.main()
