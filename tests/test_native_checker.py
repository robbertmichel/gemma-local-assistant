"""Native checker confidence, bounded execution and file ownership contracts."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from voice import native_checker as checker


def segment(**changes):
    return {"text": " Hello Gemma", "no_speech_prob": 0.1,
            "avg_text_logprob": -0.2, **changes}


def result(*segments):
    return {"model": "base", "segments": list(segments), "peak_rss_bytes": 1000}


class ConfidenceTest(unittest.TestCase):
    def test_confident_text_and_order_are_preserved(self):
        reply = checker.checked_result(result(segment(), segment(text=". Keep the file.")))
        self.assertEqual(reply["text"], "Hello Gemma. Keep the file.")
        self.assertTrue(reply["reliable"])

    def test_silence_labels_and_missing_confidence_cannot_claim_agreement(self):
        for data in (result(), result(segment(no_speech_prob=0.6)),
                     result(segment(text=" [BLANK_AUDIO]")), result(segment(text="[MUSIC]")),
                     result(segment(avg_text_logprob=None)), result(segment(no_speech_prob=float("nan")))):
            with self.subTest(data=data):
                reply = checker.checked_result(data)
                self.assertEqual(reply["text"], "")
                self.assertFalse(reply["reliable"])

    def test_low_confidence_or_repetition_retains_uncertain_text(self):
        for item in (segment(avg_text_logprob=-1.01), segment(text="hello "*100)):
            reply = checker.checked_result(result(item))
            self.assertFalse(reply["reliable"])
            self.assertTrue(reply["text"])

    def test_malformed_schema_is_rejected(self):
        for data in ([], {"model": "small", "segments": []}, result(None),
                     result(segment(text=1)), result(segment(no_speech_prob=2))):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    checker.checked_result(data)


class LifecycleTest(unittest.TestCase):
    def test_success_and_failure_clean_only_owned_pcm(self):
        with tempfile.TemporaryDirectory() as temporary:
            original = Path(temporary)/"clip.webm"
            original.write_bytes(b"original")
            for failure in (None, "json", "timeout", "decode"):
                paths = []
                def execute(command, **kwargs):
                    if command[0] == "ffmpeg":
                        owned = Path(command[-1])
                        paths.append(owned)
                        owned.write_bytes(bytes(8))
                        self.assertEqual(kwargs["timeout"], 30)
                        if failure == "decode":
                            raise subprocess.CalledProcessError(1, command)
                        return Mock()
                    self.assertLessEqual(kwargs["timeout"], 120)
                    self.assertEqual(command[-1], "nl")
                    if failure == "timeout":
                        raise subprocess.TimeoutExpired(command, 120)
                    return Mock(stdout="invalid" if failure == "json" else json.dumps(result(segment())))
                with patch.object(checker, "EXECUTABLE", original), \
                     patch.object(checker.shutil, "which", return_value="ffmpeg"), \
                     patch.object(checker.subprocess, "run", side_effect=execute):
                    if failure:
                        with self.assertRaises((ValueError, subprocess.SubprocessError)):
                            checker.transcribe_file(original, "nl-NL", weights=original)
                    else:
                        self.assertTrue(checker.transcribe_file(original, "nl-NL", weights=original)["reliable"])
                self.assertFalse(paths[0].parent.exists())
                self.assertEqual(original.read_bytes(), b"original")

    def test_missing_binary_stops_before_ffmpeg_or_compilation(self):
        with patch.object(checker, "EXECUTABLE", Mock(is_file=lambda: False)), \
             patch.object(checker.subprocess, "run") as execute:
            with self.assertRaises(RuntimeError):
                checker.transcribe_file(Path("clip.wav"))
            execute.assert_not_called()


class BackendTest(unittest.TestCase):
    def test_default_native_backend_needs_no_python_weights_or_model_worker(self):
        from voice.transcription_check import check_file
        with patch.dict("os.environ", {}, clear=True), \
             patch("voice.transcription_check.BASE_WEIGHTS", Mock(is_file=lambda: False)), \
             patch.object(checker, "transcribe_file", return_value={"text": "Hello", "reliable": True,
                                                                      "backend": "whisper.cpp"}), \
             patch("voice.transcription_check.subprocess.run") as execute:
            self.assertEqual(check_file(Path("clip.wav"), "Hello", "en-US")["state"], "agree")
            execute.assert_not_called()

    def test_native_failure_does_not_silently_load_python(self):
        from voice.transcription_check import check_file
        with patch.dict("os.environ", {}, clear=True), \
             patch("voice.transcription_check.BASE_WEIGHTS", Mock(is_file=lambda: True)), \
             patch.object(checker, "transcribe_file", side_effect=RuntimeError("missing")), \
             patch("voice.transcription_check.subprocess.run") as execute:
            with self.assertRaises(RuntimeError):
                check_file(Path("clip.wav"), "Hello", "en-US")
            execute.assert_not_called()

    def test_native_availability_is_independent_of_python_weights(self):
        from voice.transcription_check import availability_error
        with patch.dict("os.environ", {}, clear=True), \
             patch("voice.transcription_check.BASE_WEIGHTS", Mock(is_file=lambda: False)), \
             patch.object(checker, "available", return_value=True):
            self.assertIsNone(availability_error())

    def test_python_override_is_explicit_and_does_not_call_native(self):
        from voice.transcription_check import check_file
        with patch.dict("os.environ", {"GEMMA_WHISPER_CHECK_BACKEND": "python"}), \
             patch("voice.transcription_check.BASE_WEIGHTS", Mock(is_file=lambda: True)), \
             patch("voice.transcription_check.subprocess.run", return_value=Mock(
                 stdout=json.dumps({"text": "Hello", "reliable": True}))) as execute, \
             patch.object(checker, "transcribe_file") as native:
            self.assertEqual(check_file(Path("clip.wav"), "Hello", "en-US")["state"], "agree")
            self.assertIn("voice.whisper_check_worker", execute.call_args.args[0])
            native.assert_not_called()

    def test_missing_native_assets_do_not_schedule_a_python_fallback(self):
        from web import transcription_checks as checks
        with patch.dict("os.environ", {}, clear=True), \
             patch.object(checker, "available", return_value=False), \
             patch.object(checks, "start_job") as start:
            result = checks.start_check(Path("clip.wav"), "Hello", "en-US")
            self.assertEqual(result["state"], "unavailable")
            self.assertIn("C++", result["message"])
            start.assert_not_called()


@unittest.skipUnless(checker.EXECUTABLE.is_file() and checker.MODEL.is_file(), "Native checker not installed")
class NativeBinaryTest(unittest.TestCase):
    def test_real_binary_rejects_bad_pcm_and_handles_exact_silence(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/"input.f32"
            path.write_bytes(b"bad")
            command = [str(checker.EXECUTABLE), str(checker.MODEL), str(path), "en"]
            failure = subprocess.run(command, capture_output=True, text=True, timeout=10)
            self.assertNotEqual(failure.returncode, 0)
            self.assertNotIn("loading model", failure.stderr)
            path.write_bytes(bytes(16000*4*3))
            success = subprocess.run(command, capture_output=True, text=True, timeout=10, check=True)
            data = json.loads(success.stdout)
            self.assertEqual(data["segments"], [])
            self.assertNotIn("loading model", success.stderr)
            self.assertFalse(checker.checked_result(data)["reliable"])
