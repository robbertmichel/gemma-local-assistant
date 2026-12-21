"""Image search routing and browser-safe image metadata."""

import io
import json
import unittest
from unittest.mock import patch

from web.image_search import find_images, image_query
from web.chat import _reply, _safe_chunks, run_chat


class ImageSearchTest(unittest.TestCase):
    def test_control_markers_are_hidden_across_stream_chunks(self):
        first, tail = _safe_chunks("Hello <|chan")
        second, tail = _safe_chunks(tail + "nel|>there <channel|>!")
        self.assertEqual(first + second, "Hello there !")
        self.assertEqual(tail, "")

    def test_model_reply_filters_control_markers(self):
        chunks = [{"message": {"content": part}} for part in
                  ["Hello ", "<|chan", "nel|>", "world."]]
        events = []
        class NoSpeech:
            enabled = False
            def prime(self):
                pass
            def add(self, text):
                pass
        with patch("web.chat.ollama.chat", return_value=chunks):
            answer = _reply([], events.append, NoSpeech())
        self.assertEqual(answer, "Hello world.")
        self.assertEqual("".join(item["text"] for item in events), answer)

    def test_query_detection(self):
        self.assertEqual(image_query("show me photos of Apple II"), "Apple II")
        self.assertEqual(image_query("/image platypus"), "platypus")
        self.assertIsNone(image_query("Can you display images?"))

    def test_filters_untrusted_image_hosts(self):
        pages = {"query": {"pages": {
            "1": {"index": 1, "title": "File:Good.jpg", "imageinfo": [{
                "thumburl": "https://thumb.wikimedia.org/example.jpg",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Good.jpg",
                "extmetadata": {"Artist": {"value": "<a>Jane</a>"},
                                "LicenseShortName": {"value": "CC BY"}}}]},
            "2": {"index": 2, "title": "File:Bad.jpg", "imageinfo": [{
                "thumburl": "https://example.com/image.jpg",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Bad.jpg"}]}}}}
        with patch("web.image_search.urlopen", return_value=io.BytesIO(json.dumps(pages).encode())):
            found = find_images("test")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["artist"], "Jane")

    def test_chat_switch_controls_image_lookup(self):
        events = []
        with self.assertRaisesRegex(ValueError, "Enable Internet access"):
            run_chat("/image apple", [], None, "bf_emma", False, events.append, False)
        with patch("web.image_search.find_images", return_value=[{"title": "Apple", "url": "https://thumb.wikimedia.org/a.jpg", "source": "https://commons.wikimedia.org/a", "artist": "Jane", "license": "CC BY"}]):
            answer = run_chat("/image apple", [], None, "bf_emma", False, events.append, True)
        self.assertIn("Wikimedia Commons", answer)
        self.assertEqual([event["type"] for event in events], ["status", "image", "token"])

    def test_short_pdf_followups_do_not_restart_whole_book(self):
        for prompt in ("resume", "here is the book."):
            events = []
            with patch("pdf_reference_lists.extract_reference_lists") as extract, \
                 patch("document_chat.discuss_pdf") as discuss:
                answer = run_chat(prompt, [], "/tmp/DAMA-book.pdf", "bf_emma",
                                  False, events.append)
            self.assertTrue(answer)
            extract.assert_not_called()
            discuss.assert_not_called()


if __name__ == "__main__":
    unittest.main()
