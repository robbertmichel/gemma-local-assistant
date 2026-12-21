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
            self.assertEqual(files[0].read_bytes(),
                "# Chapter 1\n\nSource: book.pdf\nPDF pages: 1–2\n\n[Page 1]\nFirst\n\n[Page 2]\nSecond\n".encode())

    def test_failed_section_encoding_preserves_previous_export(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)/"book.pdf"
            source.write_bytes(b"mock PDF")
            with patch("pdf_chapter_export.FOLDER", Path(temporary)/"files"), \
                 patch("pdf_chapter_export.reviewed_page_text", return_value={}), \
                 patch("pdf_chapter_export.pdf_sections", return_value=iter([
                     PdfSection("Chapter 1", 1, 1, "Original café")])):
                target = export_chapters(str(source))[0]
            original = target.read_bytes()
            progress = []
            with patch("pdf_chapter_export.FOLDER", Path(temporary)/"files"), \
                 patch("pdf_chapter_export.reviewed_page_text", return_value={}), \
                 patch("pdf_chapter_export.pdf_sections", return_value=iter([
                     PdfSection("Chapter 1", 1, 1, "Invalid surrogate \ud800")])):
                with self.assertRaises(UnicodeEncodeError):
                    export_chapters(str(source), progress.append)
            self.assertEqual(target.read_bytes(), original)
            self.assertEqual(progress, [])

    def test_chat_command_exports_attached_pdf(self):
        with patch("pdf_chapter_export.export_chapters", return_value=[Path("/tmp/chapters/01.md")]) as export:
            answer = run_chat("Make a Markdown file for each chapter", [], "/tmp/book.pdf",
                              "bf_emma", False, lambda event: None)
        export.assert_called_once()
        self.assertIn("1 chapter Markdown files", answer)


if __name__ == "__main__":
    unittest.main()
