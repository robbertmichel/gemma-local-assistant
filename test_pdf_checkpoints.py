"""Chapter checkpoints persist and select the latest unfinished PDF task."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pdf_checkpoints import latest_checkpoint, open_checkpoint, save_checkpoint


class CheckpointTest(unittest.TestCase):
    def test_save_and_resume_by_pdf_content(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = root / "book.pdf"
            second = root / "copy.pdf"
            first.write_bytes(b"same PDF content")
            second.write_bytes(first.read_bytes())
            with patch("pdf_checkpoints.ROOT", root / "checkpoints"):
                location, data = open_checkpoint(str(first), "List regulations", "references")
                data["chapters"].append({"title": "Chapter 1", "block": "Results"})
                save_checkpoint(location, data)
                self.assertEqual(latest_checkpoint(str(second))["chapters"][0]["title"], "Chapter 1")
                _, restored = open_checkpoint(str(second), "List regulations", "references")
                self.assertEqual(restored["chapters"][0]["block"], "Results")
                restored["complete"] = True
                save_checkpoint(location, restored)
                self.assertIsNone(latest_checkpoint(str(second)))


if __name__ == "__main__":
    unittest.main()
