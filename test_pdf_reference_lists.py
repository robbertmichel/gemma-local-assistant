"""Reference-list extraction reports chapter results without section summaries."""

import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from pdf_sections import PdfSection
from pdf_reference_lists import _extract, extract_reference_lists, wants_reference_lists


class ReferenceListTest(unittest.TestCase):
    def test_repairs_malformed_model_json(self):
        broken = '{"abbreviations": [{"term": "ABC" "meaning": "Example"}], "regulations": []}'
        fixed = '{"abbreviations": [{"term": "ABC", "meaning": "Example"}], "regulations": []}'
        with patch("pdf_reference_lists.ollama.chat", side_effect=[
            {"message": {"content": broken}}, {"message": {"content": fixed}}]) as model:
            result = _extract(PdfSection("Test", 1, 1, "[Page 1] ABC"), "List references", "gemma")
        self.assertEqual(model.call_count, 2)
        self.assertEqual(result["abbreviations"][0]["term"], "ABC")

    def test_resume_skips_completed_chapter(self):
        sections = [PdfSection("Chapter 1", 1, 1, "[Page 1] A"),
                    PdfSection("Chapter 2", 2, 2, "[Page 2] B")]
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "book.pdf"
            source.write_bytes(b"mock PDF")
            with patch("pdf_checkpoints.ROOT", Path(temporary) / "checkpoints"), \
                 patch("pdf_reference_lists.reviewed_page_text", return_value={}), \
                 patch("pdf_reference_lists.pdf_sections", side_effect=lambda *args: iter(sections)):
                with patch("pdf_reference_lists._extract", side_effect=[{"abbreviations": [], "regulations": []}, RuntimeError("interrupted")]):
                    with self.assertRaisesRegex(RuntimeError, "interrupted"):
                        extract_reference_lists(str(source), "List abbreviations and regulations", "gemma", lambda event: None)
                with patch("pdf_reference_lists._extract", return_value={"abbreviations": [], "regulations": []}) as model:
                    events = []
                    answer = extract_reference_lists(str(source), "List abbreviations and regulations", "gemma", events.append)
                self.assertEqual(model.call_count, 1)
                self.assertIn("## Chapter 1", answer)
                self.assertIn("## Chapter 2", answer)
                self.assertTrue(any("Resuming after Chapter 1" in item.get("text", "") for item in events))

    def test_detects_list_task(self):
        self.assertTrue(wants_reference_lists("List abbreviations and regulations by chapter"))
        self.assertFalse(wants_reference_lists("Summarise this PDF"))

    def test_deduplicates_within_chapter_and_emits_only_chapter_lists(self):
        sections = [PdfSection("Chapter 1", 1, 2, "[Page 1] GDPR"),
                    PdfSection("Chapter 1", 3, 4, "[Page 3] GDPR"),
                    PdfSection("Chapter 2", 5, 6, "[Page 5] HIPAA")]
        results = [
            {"abbreviations": [{"term": "GDPR", "meaning": "General Data Protection Regulation", "page": 1, "subchapter": "1.1"}], "regulations": [{"name": "GDPR", "meaning": "General Data Protection Regulation", "description": "EU privacy law", "page": 1, "subchapter": "1.1"}]},
            {"abbreviations": [{"term": "GDPR", "meaning": "", "page": 3, "subchapter": "1.2"}], "regulations": [{"name": "GDPR", "meaning": "General Data Protection Regulation", "description": "", "page": 3, "subchapter": "1.2"}]},
            {"abbreviations": [], "regulations": [{"name": "HIPAA", "meaning": "", "description": "US health privacy law", "page": 5, "subchapter": "2.1"}]},
        ]
        events = []
        checkpoint = {"chapters": [], "complete": False}
        with patch("pdf_reference_lists.open_checkpoint", return_value=(Path("/tmp/test-checkpoint.json"), checkpoint)), \
             patch("pdf_reference_lists.save_checkpoint"), \
             patch("pdf_reference_lists.reviewed_page_text", return_value={}), \
             patch("pdf_reference_lists.pdf_sections", return_value=iter(sections)), \
             patch("pdf_reference_lists._extract", side_effect=results):
            answer = extract_reference_lists("book.pdf", "List abbreviations and regulations", "gemma", events.append)
        self.assertEqual(answer.count("**GDPR** —"), 2)
        self.assertIn("EU privacy law; PDF page 1, PDF page 3", answer)
        self.assertIn("PDF page 1, PDF page 3", answer)
        self.assertIn("## Chapter 2", answer)
        self.assertNotIn("summary", answer.lower())
        self.assertEqual([event["type"] for event in events].count("token"), 2)
        self.assertTrue(any("Finished Chapter 1" in event.get("text", "") for event in events))


if __name__ == "__main__":
    unittest.main()
