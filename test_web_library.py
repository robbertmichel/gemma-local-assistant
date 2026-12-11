"""Gemma Files lists and attaches only supported direct files."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from web.library import attach_file, folder_reply, list_files, mentioned_file
from web.chat import run_chat


class LibraryTest(unittest.TestCase):
    def test_lists_and_attaches_local_document(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "Gemma Files"
            folder.mkdir()
            (folder / "notes.txt").write_text("hello Gemma")
            (folder / "DAMA-DMBOK2R.pdf").write_bytes(b"mock pdf")
            chapters = folder / "DAMA chapters"
            chapters.mkdir()
            (chapters / "01 - Opening.md").write_text("# Opening")
            (folder / "photo.gif").write_bytes(b"not supported")
            (folder / "outside.txt").symlink_to(root / "outside.txt")
            with patch("web.library.FOLDER", folder), patch("web.storage.UPLOADS", root / "uploads"):
                self.assertEqual([item["name"] for item in list_files()],
                                 ["DAMA chapters/01 - Opening.md", "DAMA-DMBOK2R.pdf", "notes.txt"])
                self.assertEqual(mentioned_file("Analyse the DAMA book"), folder / "DAMA-DMBOK2R.pdf")
                item = attach_file("notes.txt")
                self.assertEqual(item["name"], "notes.txt")
                self.assertTrue(item["id"])
                self.assertEqual(attach_file("DAMA chapters/01 - Opening.md")["name"], "01_-_Opening.md")
                with self.assertRaises(ValueError):
                    attach_file("../outside.txt")
                with self.assertRaises(ValueError):
                    attach_file("outside.txt")

    def test_chat_uses_named_folder_pdf_without_manual_attachment(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "DAMA-book.pdf").write_bytes(b"mock pdf")
            events = []
            with patch("web.library.FOLDER", folder), \
                 patch("pdf_reference_lists.extract_reference_lists", return_value="Chapter lists") as extract:
                result = run_chat("List abbreviations and regulations in DAMA", [], None,
                                  "bf_emma", False, events.append)
            self.assertEqual(result, "Chapter lists")
            self.assertEqual(extract.call_args.args[0], str(folder / "DAMA-book.pdf"))
            self.assertIn("Using DAMA-book.pdf", events[0]["text"])

    def test_chat_knows_its_folder_without_scanning_the_pdf(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "DAMA-book.pdf").write_bytes(b"mock pdf")
            (folder / "notes.md").write_text("hello")
            with patch("web.library.FOLDER", folder), \
                 patch("document_chat.discuss_pdf") as discuss:
                answer = run_chat("Can you see the DAMA file in your folder?", [], None,
                                  "bf_emma", False, lambda event: None)
                listing = folder_reply("What files are in your folder?")
            self.assertIn("DAMA-book.pdf", answer)
            self.assertIn("notes.md", listing)
            discuss.assert_not_called()

    def test_saying_gemma_does_not_attach_avatar(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "gemma-avatar.png").write_bytes(b"mock image")
            with patch("web.library.FOLDER", folder):
                self.assertIsNone(mentioned_file("Gemma seems very slow"))
                self.assertEqual(mentioned_file("Describe the avatar"), folder / "gemma-avatar.png")
                events = []
                with patch("web.chat.ollama.chat", return_value=[{"message": {"content": "Hello."}}]):
                    run_chat("Hello Gemma", [], None, "bf_emma", False, events.append)
                self.assertFalse(any("Using gemma-avatar.png" in item.get("text", "") for item in events))


if __name__ == "__main__":
    unittest.main()
