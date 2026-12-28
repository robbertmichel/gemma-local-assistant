"""Finder's minimal PATH must still allow local Whisper transcription."""

import io
import os
import unittest
from unittest.mock import patch
from unittest.mock import Mock

from web import routes_speech
from web.app import app


class FfmpegLookupTest(unittest.TestCase):
    def setUp(self):
        backend = patch.dict(os.environ, {"GEMMA_STT_BACKEND": "whisper"})
        backend.start()
        self.addCleanup(backend.stop)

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
        model.transcribe.return_value = {"text": "Hey Gemma, hello", "segments": [
            {"text": "Hey Gemma, hello", "no_speech_prob": 0.1,
             "avg_logprob": -0.3, "compression_ratio": 1.1}]}
        with patch("web.routes_speech.ensure_ffmpeg", return_value=True), \
             patch.object(routes_speech, "_model", model):
            reply = app.test_client().post("/api/transcribe", data={
                "audio": (io.BytesIO(b"audio"), "wake.wav"), "wake": "1"})
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json["text"], "Hey Gemma, hello")
        self.assertEqual(model.transcribe.call_args.kwargs["initial_prompt"], "Hey Gemma. Bye Gemma.")
        self.assertEqual(model.transcribe.call_args.kwargs["temperature"], 0.0)
        self.assertFalse(reply.json["timings"]["cold_model"])
        self.assertGreaterEqual(reply.json["timings"]["total_ms"], 0)

    def test_noise_is_rejected_only_in_wake_mode_and_file_removed(self):
        model = Mock()
        model.transcribe.return_value = {"text": "okay", "segments": [
            {"text": "okay", "no_speech_prob": 0.9,
             "avg_logprob": -0.2, "compression_ratio": 1.0}]}
        with patch("web.routes_speech.ensure_ffmpeg", return_value=True), \
             patch.object(routes_speech, "_model", model):
            for wake, expected in (("1", ""), ("0", "okay")):
                reply = app.test_client().post("/api/transcribe", data={
                    "audio": (io.BytesIO(b"audio"), "wake.wav"), "wake": wake})
                self.assertEqual(reply.json["text"], expected)
                self.assertFalse(routes_speech.Path(model.transcribe.call_args.args[0]).exists())

    def test_uncertain_negation_rejects_wake_but_preserves_reviewed_dictation(self):
        text='Hey Gemma, do not delete the invoice.'
        model=Mock()
        model.transcribe.return_value={'text':text,'segments':[
            {'text':part,'no_speech_prob':.1,'avg_logprob':confidence,'compression_ratio':1.0}
            for part,confidence in [('Hey Gemma,',-.2),('do not',-1.1),('delete the invoice.',-.2)]]}
        with patch('web.routes_speech.ensure_ffmpeg',return_value=True), \
             patch.object(routes_speech,'_model',model):
            for wake,expected in [('1',''),('0',text)]:
                reply=app.test_client().post('/api/transcribe',data={
                    'audio':(io.BytesIO(b'audio'),'wake.wav'),'wake':wake})
                self.assertEqual(reply.status_code,200)
                self.assertEqual(reply.json['text'],expected)
                self.assertFalse(routes_speech.Path(model.transcribe.call_args.args[0]).exists())


if __name__ == "__main__":
    unittest.main()
