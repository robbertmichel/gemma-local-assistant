"""Verify long speech text stays complete and bounded for Kokoro."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mp3_export import source_text, speech_chunks


class Mp3ExportTests(unittest.TestCase):
    def test_long_text_keeps_every_word_in_bounded_chunks(self) -> None:
        text = "A sentence with detail. " * 100
        chunks = list(speech_chunks(text, limit=120))
        self.assertTrue(chunks)
        self.assertTrue(all(len(chunk) <= 120 for chunk in chunks))
        self.assertEqual(text.split(), " ".join(chunks).split())

    def test_pdf_source_omits_page_markers_and_repeated_titles(self) -> None:
        sections = [SimpleNamespace(title="Chapter One", text="[Page 1]\nFirst page."),
                    SimpleNamespace(title="Chapter One", text="[Page 2]\nSecond page.")]
        with patch("mp3_export.pdf_sections", return_value=iter(sections)), \
             patch("mp3_export.reviewed_page_text", return_value={}), \
             patch("mp3_export.FigureDescriptions"):
            blocks = list(source_text("book.pdf", ""))
        self.assertEqual(["Chapter One.", "First page.", "Second page."], blocks)
        self.assertEqual(".pdf", Path("book.pdf").suffix)


if __name__ == "__main__":
    unittest.main()
