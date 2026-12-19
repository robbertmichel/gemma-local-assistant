"""Known-reference scoring and transcript-free comparison report contracts."""

import argparse
import contextlib
import io
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import Mock, patch
import wave

from benchmarks.asr_accuracy import assess, edit_counts, tokens
from benchmarks.asr_live_sample import compare


class AccuracyTest(unittest.TestCase):
    def test_future_language_probe_requires_explicit_selection(self):
        from benchmarks import multilingual_speech
        with patch.object(sys, "argv", ["multilingual_speech"]), \
             patch.object(multilingual_speech, "probe") as probe, \
             contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exited:
            multilingual_speech.main()
        self.assertEqual(exited.exception.code, 2)
        probe.assert_not_called()

    def test_robustness_variants_are_reproducible_and_preserve_original(self):
        import array
        import math
        from benchmarks.asr_robustness import transform
        original = array.array("h", (int(1000*math.sin(i/10)) for i in range(16000)))
        before = original.tobytes()
        self.assertEqual(transform(original, "control").tobytes(), before)
        self.assertLessEqual(max(abs(x) for x in transform(original, "quiet")), 250)
        noisy = transform(original, "noise")
        self.assertEqual(noisy.tobytes(), transform(original, "noise").tobytes())
        snr = 10*math.log10(sum(x*x for x in original)/sum((a-b)**2 for a, b in zip(original, noisy)))
        self.assertAlmostEqual(snr, 20, delta=0.5)
        self.assertEqual(original.tobytes(), before)
        with self.assertRaises(ValueError):
            transform(array.array("h"), "control")

    def test_edit_counts_and_empty_hypothesis(self):
        result = edit_counts(tokens("a b c d"), tokens("a wrong c extra d"))
        self.assertEqual((result["substitutions"], result["insertions"], result["deletions"]), (1, 1, 0))
        self.assertEqual(result["wer"], 0.5)
        self.assertEqual(edit_counts(["word"], [])["deletions"], 1)
        self.assertEqual(edit_counts(["word"], ["x", "y", "z"])["wer"], 3)
        with self.assertRaises(ValueError):
            edit_counts([], ["word"])

    def test_formatting_does_not_hide_wrong_percentage_or_shopping(self):
        reference = "nine fifteen seventeen euros and fifty cents thirty percent shopping list"
        correct = "9:15 €17.50 30% shopping list"
        score = assess(reference, correct, script_formats=True)
        self.assertEqual(score["script_format_normalized"]["wer"], 0)
        digits = "9.15 17 euros and 50 cents 30% shopping list"
        self.assertEqual(assess(reference, digits, script_formats=True)["script_format_normalized"]["wer"], 0)
        wrong_currency = digits.replace("17 euros and 50 cents", "€17 and $50")
        self.assertEqual(assess(reference, wrong_currency, script_formats=True)["script_format_normalized"]["substitutions"], 1)
        self.assertGreater(score["literal"]["wer"], 0)
        wrong = assess(reference, correct.replace("30%", "40%").replace("shopping", "shipping"), script_formats=True)
        self.assertEqual(wrong["script_format_normalized"]["substitutions"], 2)
        self.assertEqual(tokens("I’d DON'T"), ["i'd", "don't"])

    def test_report_contains_scores_without_prompting_models_or_saving_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            audio, reference, output = (root/name for name in ("clip.wav", "reference.txt", "results.json"))
            with wave.open(str(audio), "wb") as clip:
                clip.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                clip.writeframes(bytes(320))
            reference.write_text("private test sentence")
            original = audio.read_bytes()
            args = argparse.Namespace(audio=audio, reference=reference, output=output,
                runs=3, locale="en-US", apple_locale=None, apple_engine="auto",
                script_formats=False, source="Owner recording", position=None,
                backends=("apple", "python", "cpp"),
                capture_description="Explicit microphone recording")
            result = {"text": "private test sentence", "process_peak_rss_mib": 10,
                      "largest_child_peak_rss_mib": 20}
            with patch("benchmarks.asr_live_sample.subprocess.run", return_value=Mock(
                    returncode=0, stdout=json.dumps(result))) as child, \
                    patch("benchmarks.asr_live_sample.platform.platform", return_value="test-host"), \
                    contextlib.redirect_stdout(io.StringIO()):
                compare(args)
            report = json.loads(output.read_text())
            self.assertEqual(len(report["runs"]), 9)
            self.assertEqual(report["runs"][0]["accuracy"]["literal"]["wer"], 0)
            self.assertNotIn("private test sentence", output.read_text())
            for call in child.call_args_list:
                self.assertNotIn(str(reference), call.args[0])
                self.assertNotIn("--reference", call.args[0])
            self.assertEqual(audio.read_bytes(), original)
            self.assertEqual([row["backend_test"] for row in report["runs"]][::3], ["apple", "python", "cpp"])
            del args.backends
            args.runs = 1
            with patch("benchmarks.asr_live_sample.subprocess.run", return_value=Mock(
                    returncode=0, stdout=json.dumps(result))), \
                    patch("benchmarks.asr_live_sample.platform.platform", return_value="test-host"), \
                    contextlib.redirect_stdout(io.StringIO()):
                compare(args)
            default_report = json.loads(output.read_text())
            self.assertEqual([row["backend_test"] for row in default_report["runs"]], ["apple", "cpp"])


if __name__ == "__main__":
    unittest.main()
