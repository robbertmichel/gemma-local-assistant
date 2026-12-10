"""Gemma's work notes persist and remain inside the work folder."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from web.work_area import work_command


class WorkAreaTest(unittest.TestCase):
    def test_save_append_read_and_list(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch("web.work_area.WORK", Path(temporary) / "work"):
            self.assertIn("Saved", work_command("/work save notes.md\nFirst fact"))
            self.assertIn("Saved", work_command("/work append notes.md\nSecond fact"))
            self.assertEqual(work_command("/work read notes.md"), "First fact\n\nSecond fact\n")
            self.assertIn("notes.md", work_command("/work list"))
            work_command("/work save reports/chapter.md\nResult")
            self.assertIn("reports/chapter.md", work_command("/work list"))
            self.assertEqual(work_command("/work read reports/chapter.md"), "Result\n")
            with self.assertRaises(ValueError):
                work_command("/work save ../outside.md\nNo")


if __name__ == "__main__":
    unittest.main()
