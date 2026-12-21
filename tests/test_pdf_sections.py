"""Checks that large PDFs are processed completely and in chapter order."""

import tempfile
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from document_chat import discuss_pdf
from attachments import SECTION_CHARS
from pdf_sections import PdfSection, pdf_sections


class Page:
    def __init__(self, text: str) -> None:
        self.text = text

    def extract_text(self) -> str:
        return self.text


class PdfSectionTests(unittest.TestCase):
    def test_bookmarks_and_long_chapter_keep_all_text(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "book.pdf"
            path.write_bytes(b"%PDF-1.4")
            outline = [SimpleNamespace(title="Chapter One", page=0),
                       SimpleNamespace(title="Chapter Two", page=2)]
            reader = SimpleNamespace(
                pages=[Page("A" * 16_000), Page("B" * 500), Page("C" * 500)],
                outline=outline,
                get_destination_page_number=lambda item: item.page,
            )
            with patch("pdf_sections.PdfReader", return_value=reader):
                sections = list(pdf_sections(str(path)))
        self.assertEqual("A" * 16_000 + "B" * 500 + "C" * 500,
                         "".join(re.sub(r"\[Page \d+\]\n", "", section.text).replace("\n", "")
                                 for section in sections))
        self.assertEqual("Chapter One", sections[0].title)
        self.assertEqual("Chapter Two", sections[-1].title)
        self.assertTrue(all(len(section.text) <= SECTION_CHARS for section in sections))

    def test_discussion_processes_each_section_then_synthesises(self) -> None:
        sections = [PdfSection("Chapter One", 1, 2, "first"),
                    PdfSection("Chapter Two", 3, 4, "second")]
        calls = []

        def respond(messages: list[dict[str, str]]) -> str:
            calls.append(messages[-1]["content"])
            return f"Answer {len(calls)}"

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "book.pdf"
            path.write_bytes(b"mock PDF")
            with patch("pdf_checkpoints.ROOT", Path(directory) / "checkpoints"), \
                 patch("document_chat.pdf_sections", return_value=iter(sections)), \
                 patch("document_chat.reviewed_page_text", return_value={}), \
                 patch("document_chat.FigureDescriptions"):
                result = discuss_pdf(str(path), "Summarise what happens", "gemma", respond)
        self.assertEqual("Answer 3", result)
        self.assertIn("first", calls[0])
        self.assertIn("second", calls[1])
        self.assertIn("Chapter One", calls[2])
        self.assertIn("Chapter Two", calls[2])


if __name__ == "__main__":
    unittest.main()
