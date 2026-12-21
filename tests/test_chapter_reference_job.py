"""The chapter extraction job saves each section and resumes it."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import chapter_reference_job as job


class ChapterJobTest(unittest.TestCase):
    def test_bad_section_is_marked_for_retry_then_recovered(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            chapters = root / "chapters"
            chapters.mkdir()
            (chapters / "01 - Test.md").write_text("# Test\n\n[Page 1]\nA\n")
            checkpoint = root / "checkpoint.json"
            with patch.object(job, "CHAPTERS", chapters), \
                 patch.object(job, "OUTPUT", root / "output"), \
                 patch.object(job, "CHECKPOINT", checkpoint), \
                 patch.object(job, "update_task") as update, \
                 patch.object(job.time, "sleep"), \
                 patch.object(job, "_extract", side_effect=ValueError("bad JSON")):
                job.run("task-id")
            self.assertEqual(update.call_args.kwargs["state"], "error")
            self.assertIn("error", next(iter(json.loads(checkpoint.read_text())["sections"].values())))
            with patch.object(job, "CHAPTERS", chapters), \
                 patch.object(job, "OUTPUT", root / "output"), \
                 patch.object(job, "CHECKPOINT", checkpoint), \
                 patch.object(job, "update_task") as update, \
                 patch.object(job, "_extract", return_value={"abbreviations": [], "regulations": []}):
                job.run("task-id")
            self.assertEqual(update.call_args.kwargs["state"], "done")

    def test_completed_section_is_not_sent_to_model_twice(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            chapters = root / "chapters"
            chapters.mkdir()
            (chapters / "01 - Test.md").write_text("# Test\n\n[Page 1]\nA\n[Page 2]\nB\n")
            checkpoint = root / "checkpoint.json"
            with patch.object(job, "CHAPTERS", chapters), \
                 patch.object(job, "OUTPUT", root / "output"), \
                 patch.object(job, "CHECKPOINT", checkpoint), \
                 patch.object(job, "update_task"), \
                 patch.object(job, "_extract", return_value={"abbreviations": [], "regulations": []}) as model:
                job.run("task-id")
                job.run("task-id")
            self.assertEqual(model.call_count, 1)
            self.assertEqual(len(json.loads(checkpoint.read_text())["sections"]), 1)
            self.assertTrue((root / "output" / "01 - Test.md").is_file())


if __name__ == "__main__":
    unittest.main()
