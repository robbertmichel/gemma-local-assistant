"""Explicit test-fixture retention survives ASR failure without retaining normal clips."""

import hashlib
import io
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from web import asr_test_recordings as recordings, routes_speech
from web.app import app


class TestRecordingRetention(unittest.TestCase):
    def test_explicit_upload_survives_temporary_cleanup_and_model_failure(self):
        with tempfile.TemporaryDirectory() as temporary, \
                patch.object(recordings, "DIRECTORY", Path(temporary)/"clips"), \
                patch.dict(os.environ, {"GEMMA_STT_BACKEND": "apple"}), \
                patch.object(routes_speech, "ensure_ffmpeg", return_value=True), \
                patch.object(routes_speech, "start_check", return_value={"state": "disabled"}), \
                patch.object(routes_speech, "transcribe_file") as transcribe:
            paths = []
            def decode(path, **options):
                paths.append(path)
                return {"text": "hello"}
            transcribe.side_effect = decode
            def post(keep="0", wake="0"):
                return app.test_client().post("/api/transcribe", data={
                    "audio": (io.BytesIO(b"original audio bytes"), "clip.webm"),
                    "keep_for_tests": keep, "wake": wake})
            self.assertEqual(post().status_code, 200)
            self.assertFalse(recordings.DIRECTORY.exists())
            reply = post("1")
            self.assertEqual(reply.status_code, 200)
            receipt = reply.json["test_recording"]
            saved = recordings.DIRECTORY/receipt["file"]
            self.assertEqual(saved.read_bytes(), b"original audio bytes")
            self.assertEqual(receipt["sha256"], hashlib.sha256(saved.read_bytes()).hexdigest())
            self.assertEqual(stat.S_IMODE(saved.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(saved.parent.stat().st_mode), 0o700)
            self.assertTrue(all(not path.exists() for path in paths))
            transcribe.side_effect = routes_speech.AppleSpeechError("No assets")
            self.assertEqual(post("1").status_code, 503)
            self.assertEqual(len(list(recordings.DIRECTORY.iterdir())), 2)
            self.assertEqual(post("1", "1").status_code, 409)
            self.assertEqual(len(list(recordings.DIRECTORY.iterdir())), 2)

    def test_write_failure_removes_partial_copy_and_preserves_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root/"clip.wav"
            source.write_bytes(b"original")
            with patch.object(recordings, "DIRECTORY", root/"saved"), \
                    patch.object(recordings.shutil, "copyfileobj", side_effect=OSError("full")):
                with self.assertRaises(OSError):
                    recordings.preserve_recording(source)
            self.assertEqual(list((root/"saved").iterdir()), [])
            self.assertEqual(source.read_bytes(), b"original")
            with self.assertRaises(ValueError):
                recordings.preserve_recording(root/"wrong.txt")


if __name__ == "__main__":
    unittest.main()
