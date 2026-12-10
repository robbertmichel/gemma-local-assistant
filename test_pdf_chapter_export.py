"""Chapter export keeps page markers and creates one file per chapter."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pdf_chapter_export import export_chapters
from pdf_sections import PdfSection
from web.chat import run_chat


class ChapterExportTest(unittest.TestCase):
    def test_one_markdown_file_per_chapter(self):
        sections = [PdfSection("Chapter 1", 1, 1, "[Page 1]\nFirst"),
                    PdfSection("Chapter 1", 2, 2, "[Page 2]\nSecond"),
                    PdfSection("Chapter 2", 3, 3, "[Page 3]\nThird")]
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "book.pdf"
            source.write_bytes(b"mock PDF")
            with patch("pdf_chapter_export.FOLDER", Path(temporary) / "Gemma Files"), \
                 patch("pdf_chapter_export.reviewed_page_text", return_value={}), \
                 patch("pdf_chapter_export.pdf_sections", return_value=iter(sections)):
                files = export_chapters(str(source))
            self.assertEqual(len(files), 2)
            self.assertIn("[Page 1]", files[0].read_text())
            self.assertIn("[Page 2]", files[0].read_text())
            self.assertNotIn("[Page 3]", files[0].read_text())
            self.assertIn("[Page 3]", files[1].read_text())

    def test_chat_command_exports_attached_pdf(self):
        with patch("pdf_chapter_export.export_chapters", return_value=[Path("/tmp/chapters/01.md")]) as export:
            answer = run_chat("Make a Markdown file for each chapter", [], "/tmp/book.pdf",
                              "bf_emma", False, lambda event: None)
        export.assert_called_once()
        self.assertIn("1 chapter Markdown files", answer)


if __name__ == "__main__":
    unittest.main()
