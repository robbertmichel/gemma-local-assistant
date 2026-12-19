"""Expiry removes completed temporary results while retaining other job states."""

import unittest
from unittest.mock import Mock, patch

from web import jobs


class JobExpiryTest(unittest.TestCase):
    def test_exact_deadline_multiple_expirations_and_status_copy(self):
        registry = {
            "past": {"state":"done", "expires_at":9},
            "due": {"state":"error", "expires_at":10},
            "future": {"state":"done", "expires_at":11},
            "durable": {"kind":"mp3", "state":"done", "result":"file"},
            "running": {"state":"running"},
        }
        with patch.object(jobs, "_jobs", registry), \
             patch.object(jobs.time, "monotonic", return_value=10) as clock:
            copied = jobs.get_job("durable")
            clock.assert_called_once_with()
            self.assertEqual(set(registry), {"future", "durable", "running"})
            copied["state"] = "changed by caller"
            self.assertEqual(jobs.get_job("durable")["state"], "done")
            self.assertIsNone(jobs.get_job("missing"))
            self.assertEqual(jobs.get_job("running")["state"], "running")

    def test_error_result_expires_after_completion(self):
        def action(_identifier):
            raise RuntimeError("failed fixture")
        def immediate_thread(target, **_kwargs):
            return Mock(start=target)
        with patch.object(jobs, "_jobs", {}), \
             patch.object(jobs.threading, "Thread", side_effect=immediate_thread), \
             patch.object(jobs.time, "monotonic", return_value=10):
            identifier = jobs.start_job("transcription-check", action, ttl=2)
            self.assertEqual(jobs.get_job(identifier)["error"], "failed fixture")
            with patch.object(jobs.time, "monotonic", return_value=12):
                self.assertIsNone(jobs.get_job(identifier))


if __name__ == "__main__":
    unittest.main()
