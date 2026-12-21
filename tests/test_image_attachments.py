"""Image uploads reach Gemma's existing vision input."""

import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from web.app import app
from web.chat import run_chat
from web.library import attach_file, list_files


def sample_png() -> bytes:
    with pymupdf.open() as document:
        page = document.new_page(width=8, height=8)
        page.draw_rect(page.rect, color=(0.2, 0.4, 0.6), fill=(0.2, 0.4, 0.6))
        return page.get_pixmap().tobytes("png")


class ImageAttachmentTests(unittest.TestCase):
    def test_upload_and_restore_image(self):
        with tempfile.TemporaryDirectory() as folder, patch("web.storage.UPLOADS", Path(folder)):
            client = app.test_client()
            result = client.post("/api/upload", data={"file": (io.BytesIO(sample_png()), "scene.png")})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json["name"], "scene.png")
            saved = client.get(f"/api/upload/{result.json['id']}")
            self.assertEqual(saved.json, result.json)

    def test_rejects_mislabeled_image(self):
        with tempfile.TemporaryDirectory() as folder, patch("web.storage.UPLOADS", Path(folder)):
            result = app.test_client().post(
                "/api/upload", data={"file": (io.BytesIO(b"not an image"), "scene.png")})
            self.assertEqual(result.status_code, 400)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_image_in_gemma_files_can_be_attached(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "scene.png").write_bytes(sample_png())
            with (patch("web.library.FOLDER", root),
                  patch("web.storage.UPLOADS", root / "uploads")):
                self.assertIn("scene.png", [item["name"] for item in list_files()])
                self.assertEqual(attach_file("scene.png")["name"], "scene.png")

    def test_chat_sends_image_to_vision_model(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scene.png"
            path.write_bytes(sample_png())
            captured = []

            def fake_reply(messages, _emit, _speech, _cancelled):
                captured.extend(messages)
                return "A blue square."

            with patch("web.chat._reply", side_effect=fake_reply):
                result = run_chat("What is in this image?", [], str(path),
                                  "bf_emma", False, lambda _event: None)
            self.assertEqual(result, "A blue square.")
            self.assertEqual(captured[-1]["content"], "What is in this image?")
            self.assertTrue(captured[-1]["images"][0].startswith(b"\x89PNG"))

    def test_image_without_question_gets_description_prompt(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scene.png"
            path.write_bytes(sample_png())
            with patch("web.chat._reply", return_value="A blue square.") as reply:
                run_chat("", [], str(path), "bf_emma", False, lambda _event: None)
            self.assertEqual(reply.call_args.args[0][-1]["content"], "Describe this image.")

    def test_old_image_is_not_reused_for_unrelated_chat(self):
        captured = []
        def fake_chat(prompt, history, path, voice, speak, emit, **kwargs):
            captured.append(path)
            emit({"type": "token", "text": "Hello"})
            return "Hello"

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old-image.png"
            path.write_bytes(sample_png())
            old = time.time() - 600
            os.utime(path, (old, old))
            with patch("web.routes_chat.uploaded_path", return_value=path), \
                 patch("web.routes_chat.run_chat", side_effect=fake_chat):
                response = app.test_client().post("/api/chat", json={
                    "prompt": "Tell me a joke", "history": [{"role": "user", "content": "Describe this image"}],
                    "upload_id": "a" * 32, "image_fresh": True}, buffered=True)
        self.assertIn(b'"type": "done"', response.data)
        self.assertEqual(captured, [None])

    def test_new_image_is_sent_even_with_older_chat_history(self):
        captured = []
        def fake_chat(prompt, history, path, voice, speak, emit, **kwargs):
            captured.append(path)
            emit({"type": "token", "text": "I see it"})
            return "I see it"

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "new-image.png"
            path.write_bytes(sample_png())
            with patch("web.routes_chat.uploaded_path", return_value=path), \
                 patch("web.routes_chat.run_chat", side_effect=fake_chat):
                response = app.test_client().post("/api/chat", json={
                    "prompt": "What do you think?", "history": [{"role": "user", "content": "Hello"}],
                    "upload_id": "b" * 32, "image_fresh": True}, buffered=True)
        self.assertIn(b'"type": "done"', response.data)
        self.assertEqual(captured, [str(path)])


if __name__ == "__main__":
    unittest.main()
