"""Finder's minimal PATH must still allow local Whisper transcription."""

import io
import os
import unittest
from unittest.mock import patch
from unittest.mock import Mock

from web import routes_speech
from web.app import app


class FfmpegLookupTest(unittest.TestCase):
    def test_homebrew_ffmpeg_is_added_to_minimal_path(self):
        with patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}), \
             patch("web.routes_speech.shutil.which", return_value=None), \
             patch("web.routes_speech.Path.is_file", return_value=True), \
             patch("web.routes_speech.os.access", return_value=True):
            self.assertTrue(routes_speech.ensure_ffmpeg())
            self.assertTrue(os.environ["PATH"].startswith("/opt/homebrew/bin:"))

    def test_missing_ffmpeg_returns_json_error(self):
        with patch("web.routes_speech.ensure_ffmpeg", return_value=False):
            reply = app.test_client().post("/api/transcribe", data={"audio": (io.BytesIO(b"audio"), "wake.wav")})
        self.assertEqual(reply.status_code, 503)
        self.assertIn("FFmpeg", reply.json["error"])

    def test_wake_recording_biases_whisper_to_wake_phrases(self):
        model = Mock()
        model.transcribe.return_value = {"text": "Hey Gemma, hello"}
        with patch("web.routes_speech.ensure_ffmpeg", return_value=True), \
             patch.object(routes_speech, "_model", model):
            reply = app.test_client().post("/api/transcribe", data={
                "audio": (io.BytesIO(b"audio"), "wake.wav"), "wake": "1"})
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json["text"], "Hey Gemma, hello")
        self.assertEqual(model.transcribe.call_args.kwargs["initial_prompt"], "Hey Gemma. Bye Gemma.")


if __name__ == "__main__":
    unittest.main()
