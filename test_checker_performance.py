"""Preserve checker semantics while instrumenting/refactoring its boundary."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from benchmarks.checker_comparison import measure, signature
from voice.whisper_check_worker import transcribe_file


class WorkerContractTest(unittest.TestCase):
    def test_decoding_settings_confidence_and_stage_timings(self):
        good = {"no_speech_prob": 0.1, "avg_logprob": -0.2, "compression_ratio": 1.0}
        torch, whisper = Mock(), Mock()
        with tempfile.NamedTemporaryFile() as weights, \
             patch.dict(sys.modules, {"torch": torch, "whisper": whisper}):
            for segments, reliable in (([good], True), ([], False),
                                       ([good, {**good, "no_speech_prob": 0.6}], False)):
                whisper.load_model.return_value.transcribe.return_value = {
                    "text": " Hello ", "segments": segments}
                result = transcribe_file("clip.wav", weights.name, "NL_nl")
                self.assertEqual(result["reliable"], reliable)
                self.assertEqual(result["text"], "Hello")
                self.assertEqual(result["model"], "base")
                self.assertTrue(all(value >= 0 for value in result["timings"].values()))
            torch.set_num_threads.assert_called_with(2)
            whisper.load_model.assert_called_with(weights.name, device="cpu")
            whisper.load_model.return_value.transcribe.assert_called_with(
                "clip.wav", language="nl", temperature=0.0, fp16=False,
                condition_on_previous_text=False, verbose=None)

    def test_missing_weights_fail_before_model_loading(self):
        whisper = Mock()
        with patch.dict(sys.modules, {"whisper": whisper}), \
             patch("voice.whisper_check_worker.Path.is_file", return_value=False):
            with self.assertRaises(RuntimeError):
                transcribe_file("clip.wav", "missing.pt", "en-US")
        whisper.load_model.assert_not_called()


class MeasurementTest(unittest.TestCase):
    def args(self, backend):
        return argparse.Namespace(measure=backend, audio=Path("clip.wav"),
                                  weights=Path("base.pt"), native_weights=Path("base.bin"),
                                  binary=Path("whisper-cli"), locale="en-US")

    def test_native_report_omits_text_and_cleans_output(self):
        outputs = []
        def execute(command, **kwargs):
            output = Path(command[command.index("-of")+1]).with_suffix(".json")
            outputs.append(output)
            output.write_text(json.dumps({"transcription": [{"text": "Private sentence"}]}))
            self.assertEqual(command[command.index("-t")+1], "2")
            self.assertEqual(kwargs["timeout"], 120)
            return Mock(stdout="", stderr="whisper_print_timings: load time = 1 ms")
        with patch("benchmarks.checker_comparison.subprocess.run", side_effect=execute):
            result = measure(self.args("native"))
        self.assertNotIn("Private sentence", json.dumps(result))
        self.assertEqual(result["normalized_sha256"], signature("private sentence!"))
        self.assertIsNone(result["reliable"])
        self.assertFalse(outputs[0].parent.exists())

    def test_timeout_remains_a_failed_measurement(self):
        with patch("benchmarks.checker_comparison.subprocess.run",
                   side_effect=subprocess.TimeoutExpired("worker", 120)):
            with self.assertRaises(subprocess.TimeoutExpired):
                measure(self.args("python"))
