"""Wake mode must fail closed on unreliable Whisper segment metadata."""

import unittest
from voice.transcription import wake_text


class WakeQualityTest(unittest.TestCase):
    def test_confident_speech_is_preserved(self):
        self.assertEqual(wake_text({"segments": [self.segment()]}), "Hey Gemma")

    @staticmethod
    def segment(**changes):
        return {"text": "Hey Gemma", "no_speech_prob": 0.1,
                "avg_logprob": -0.2, "compression_ratio": 1.0, **changes}

    def test_uncertain_or_missing_metadata_cannot_activate(self):
        for change in ({"no_speech_prob": 0.6}, {"avg_logprob": -1.01},
                       {"compression_ratio": 2.41}, {"avg_logprob": float("nan")},
                       {"no_speech_prob": None}):
            with self.subTest(change=change):
                self.assertEqual(wake_text({"segments": [self.segment(**change)]}), "")
        self.assertEqual(wake_text({"text": "Hey Gemma"}), "")

    def test_segment_order_and_input_are_preserved(self):
        first = self.segment(text="Hey Gemma,")
        second = self.segment(text="tell me the time")
        self.assertEqual(wake_text({"segments": [first, second]}),
                         "Hey Gemma, tell me the time")
        self.assertEqual(first["text"], "Hey Gemma,")
