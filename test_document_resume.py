"""A stopped PDF discussion restarts after its last completed chapter."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from document_chat import discuss_pdf
from pdf_sections import PdfSection
from web.chat import run_chat


class DocumentResumeTest(unittest.TestCase):
    def test_chat_resume_routes_to_saved_question(self):
        checkpoint = {"source": "/tmp/saved-book.pdf", "question": "Extract facts"}
        events = []
        with patch("pdf_checkpoints.latest_checkpoint", return_value=checkpoint), \
             patch("web.chat.discuss_pdf", return_value="Done") as discuss:
            answer = run_chat("resume", [], None, "bf_emma", False, events.append)
        self.assertEqual(answer, "Done")
        self.assertEqual(discuss.call_args.args[:2],
                         (checkpoint["source"], checkpoint["question"]))
        self.assertTrue(any("Resuming saved-book.pdf" in event.get("text", "") for event in events))

    def test_completed_chapter_is_reused_after_interruption(self):
        sections = [PdfSection("Chapter 1", 1, 1, "First chapter"),
                    PdfSection("Chapter 2", 2, 2, "Second chapter")]
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "book.pdf"
            source.write_bytes(b"mock PDF")
            with patch("pdf_checkpoints.ROOT", Path(temporary) / "checkpoints"), \
                 patch("document_chat.reviewed_page_text", return_value={}), \
                 patch("document_chat.FigureDescriptions"), \
                 patch("document_chat.pdf_sections", side_effect=lambda *args: iter(sections)):
                first = [{"message": {"content": "Chapter 1 fact"}}, RuntimeError("interrupted")]
                with patch("document_chat.ollama.chat", side_effect=first):
                    with self.assertRaisesRegex(RuntimeError, "interrupted"):
                        discuss_pdf(str(source), "Extract facts", "gemma", lambda messages: "unused")

                replayed = []
                final_messages = []
                def final_answer(messages):
                    final_messages.extend(messages)
                    return "Final answer"

                with patch("document_chat.ollama.chat", return_value={"message": {"content": "Chapter 2 fact"}}) as model:
                    result = discuss_pdf(str(source), "Extract facts", "gemma", final_answer,
                                         replay=replayed.append)
                self.assertEqual(model.call_count, 1)
                self.assertEqual(result, "Final answer")
                self.assertIn("Chapter 1 fact", final_messages[-1]["content"])
                self.assertIn("Chapter 2 fact", final_messages[-1]["content"])


if __name__ == "__main__":
    unittest.main()
