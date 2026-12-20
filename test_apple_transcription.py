"""Apple speech failures must stay local, bounded and actionable."""

import io
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock, patch

from voice import apple_transcription as apple
from web import routes_speech
from web.app import app


class SpeechBackendSelectionTest(unittest.TestCase):
    @patch("voice.apple_transcription.setting", return_value="auto")
    def test_platform_defaults(self, _setting):
        for system, version, expected in (("Darwin", "26.0", "apple"),
                                          ("Darwin", "27.2", "apple"),
                                          ("Darwin", "15.7", "whisper"),
                                          ("Linux", "", "whisper")):
            with self.subTest(system=system, version=version), \
                 patch.dict(os.environ, {}, clear=True), \
                 patch.object(apple.platform, "system", return_value=system), \
                 patch.object(apple.platform, "mac_ver", return_value=(version, (), "")):
                self.assertEqual(apple.configured_backend(), expected)

    def test_explicit_whisper_override_on_modern_mac(self):
        with patch.dict(os.environ, {"GEMMA_STT_BACKEND": "whisper"}), \
             patch.object(apple.platform, "system", return_value="Darwin"), \
             patch.object(apple.platform, "mac_ver", return_value=("27.2", (), "")):
            self.assertEqual(apple.configured_backend(), "whisper")


class AppleHelperTest(unittest.TestCase):
    def call(self, reply):
        with patch.object(apple.platform, "system", return_value="Darwin"), \
             patch.object(apple.platform, "mac_ver", return_value=("27.2", (), "")), \
             patch.object(apple, "EXECUTABLE", Mock(is_file=lambda: True)), \
             patch.object(apple.subprocess, "run", return_value=reply) as execute:
            result = apple.run_helper(["status"], timeout=3)
            self.assertEqual(execute.call_args.kwargs["timeout"], 3)
            return result

    def test_native_json_success(self):
        self.assertTrue(self.call(subprocess.CompletedProcess([], 0, '{"ok":true}'))["ok"])

    def test_native_errors_are_not_successful_transcripts(self):
        for code, payload in ((1, '{"ok":false,"error":"Assets missing"}'),
                              (0, "not JSON"), (0, "[]"), (1, '{"ok":true}')):
            with self.subTest(payload=payload), self.assertRaises(apple.AppleSpeechError):
                self.call(subprocess.CompletedProcess([], code, payload))

    def test_older_mac_does_not_launch_helper(self):
        with patch.object(apple.platform, "system", return_value="Darwin"), \
             patch.object(apple.platform, "mac_ver", return_value=("15.7", (), "")), \
             patch.object(apple.subprocess, "run") as execute:
            with self.assertRaisesRegex(apple.AppleSpeechError, "macOS 26"):
                apple.run_helper(["status"])
            execute.assert_not_called()

    def test_audio_temp_files_are_removed_on_helper_failure(self):
        paths = []
        def native(arguments):
            paths.append(Path(arguments[1]))
            self.assertTrue(paths[-1].parent.exists())
            raise apple.AppleSpeechError("No assets")
        with patch.object(apple.shutil, "which", return_value="/bin/ffmpeg"), \
             patch.object(apple.subprocess, "run") as convert, \
             patch.object(apple, "run_helper", side_effect=native):
            with self.assertRaisesRegex(apple.AppleSpeechError, "No assets"):
                apple.transcribe_file(Path("/tmp/a recording.webm"))
            self.assertIn("/tmp/a recording.webm", convert.call_args.args[0])
            self.assertEqual(convert.call_args.kwargs["timeout"], 60)
        self.assertFalse(paths[0].parent.exists())

    def test_invalid_engine_does_not_decode_audio(self):
        with patch.object(apple.subprocess, "run") as execute:
            with self.assertRaises(apple.AppleSpeechError):
                apple.transcribe_file(Path("clip.wav"), engine="cloud")
            execute.assert_not_called()


class AppleRetentionTest(unittest.TestCase):
    def test_retention_reaches_native_helper_and_cleanup_completes(self):
        native_reply = {"ok": True, "text": "Hello", "engine": "transcriber"}
        with patch.object(apple.shutil, "which", return_value="/bin/ffmpeg"), \
             patch.object(apple.subprocess, "run"), \
             patch.object(apple, "run_helper", return_value=native_reply) as native:
            reply = apple.transcribe_file(Path("clip.webm"), retention="lingering")
            args = native.call_args.args[0]
            self.assertEqual(args[2:], ["en-US", "auto", "lingering"])
            self.assertFalse(Path(args[1]).parent.exists())
            self.assertEqual(reply["retention"], "lingering")

    def test_unknown_retention_does_not_run_a_decoder(self):
        with patch.object(apple.subprocess, "run") as execute:
            with self.assertRaises(apple.AppleSpeechError):
                apple.transcribe_file(Path("clip.wav"), retention="unlimited")
            execute.assert_not_called()

    def test_helper_timeout_has_actionable_error(self):
        with patch.object(apple.platform, "system", return_value="Darwin"), \
             patch.object(apple.platform, "mac_ver", return_value=("27.2", (), "")), \
             patch.object(apple, "EXECUTABLE", Mock(is_file=lambda: True)), \
             patch.object(apple.subprocess, "run", side_effect=subprocess.TimeoutExpired("helper", 2)):
            with self.assertRaisesRegex(apple.AppleSpeechError, "timed out"):
                apple.run_helper(["status"], timeout=2)


class AppleRouteTest(unittest.TestCase):
    def setUp(self):
        checker = patch.object(routes_speech, "start_check", return_value={"state": "disabled"})
        checker.start()
        self.addCleanup(checker.stop)

    def post(self, wake="0"):
        return app.test_client().post("/api/transcribe", data={
            "audio": (io.BytesIO(b"audio"), "recording.webm"), "wake": wake})

    def test_explicit_apple_backend_does_not_load_whisper(self):
        expected = {"text": "Hello", "backend": "apple-transcriber", "timings": {}}
        paths = []
        def native(path, **options):
            paths.append(path)
            self.assertTrue(path.is_file())
            self.assertEqual(options, {"locale": "en-GB", "engine": "auto", "retention": "lingering"})
            return expected
        with patch.dict(os.environ, {"GEMMA_STT_BACKEND": "apple", "GEMMA_APPLE_LOCALE": "en-GB", "GEMMA_APPLE_SPEECH_ENGINE": "auto", "GEMMA_APPLE_RETENTION": "lingering"}), \
             patch.object(routes_speech, "ensure_ffmpeg", return_value=True), \
             patch.object(routes_speech, "transcribe_file", side_effect=native), \
             patch.object(routes_speech, "_model", None):
            reply = self.post()
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json, {**expected, "check": {"state": "disabled"}})
            self.assertIsNone(routes_speech._model)
        self.assertFalse(paths[0].exists())

    def test_no_silent_fallback_or_wake_activation(self):
        with patch.dict(os.environ, {"GEMMA_STT_BACKEND": "apple"}), \
             patch.object(routes_speech, "ensure_ffmpeg", return_value=True), \
             patch.object(routes_speech, "transcribe_file", side_effect=apple.AppleSpeechError("Assets missing")) as native:
            reply = self.post()
            self.assertEqual(reply.status_code, 503)
            self.assertIn("Assets missing", reply.json["error"])
            native.reset_mock()
            self.assertEqual(self.post("1").status_code, 409)
            native.assert_not_called()

    def test_invalid_backend_is_actionable(self):
        with patch.dict(os.environ, {"GEMMA_STT_BACKEND": "typo"}), \
             patch.object(routes_speech, "ensure_ffmpeg", return_value=True):
            self.assertEqual(self.post().status_code, 503)

    def test_status_never_prepares_or_captures(self):
        with patch.dict(os.environ, {"GEMMA_STT_BACKEND": "apple"}), \
             patch.object(routes_speech, "run_helper", return_value={"ok": True}) as native:
            reply = app.test_client().get("/api/speech/status")
            self.assertEqual(reply.status_code, 200)
            native.assert_called_once_with(["status"], timeout=15)


    def test_exact_locale_readiness_is_read_only(self):
        with patch.dict(os.environ, {"GEMMA_STT_BACKEND": "apple"}), \
             patch.object(routes_speech, "run_helper", return_value={"ok": True, "installed": False}) as native:
            reply = app.test_client().get("/api/speech/status?locale=en-GB&engine=transcriber")
            self.assertFalse(reply.json["apple"]["installed"])
            native.assert_called_once_with(["status", "en-GB", "transcriber"], timeout=15)

    def test_invalid_locale_or_engine_never_starts_helper(self):
        with patch.dict(os.environ, {"GEMMA_STT_BACKEND": "apple"}), \
             patch.object(routes_speech, "run_helper") as native:
            for query in ("locale=../../etc", "locale=en-US&engine=other"):
                reply = app.test_client().get("/api/speech/status?"+query)
                self.assertEqual(reply.status_code, 400)
            native.assert_not_called()


if __name__ == "__main__":
    unittest.main()
