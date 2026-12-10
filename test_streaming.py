"""Regression check for pause based microphone capture."""

import unittest
from unittest.mock import patch

import numpy as np

from ears_engine import EarsEngine
from voice.wake_word import command_after_wake, command_in_window


class FakeInputStream:
    def __init__(self, blocks, **kwargs):
        self.blocks = iter(blocks)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, count):
        return next(self.blocks), False


class FakeModel:
    def __init__(self):
        self.audio = None

    def transcribe(self, audio, **kwargs):
        self.audio = audio
        return {"text": "long utterance"}


class ListeningTest(unittest.TestCase):
    def test_wake_phrase_only_accepts_prefix(self):
        self.assertEqual(command_after_wake("Hey, Gemma! Tell me a joke"), "Tell me a joke")
        self.assertEqual(command_after_wake("hey gemma"), "")
        self.assertIsNone(command_after_wake("The video mentioned Hey Gemma"))

    def test_follow_up_window_expires(self):
        self.assertEqual(command_in_window("And tomorrow?", 119, 120), "And tomorrow?")
        self.assertIsNone(command_in_window("And tomorrow?", 121, 120))
        self.assertEqual(command_in_window("Hey Gemma, hello", 121, 120), "hello")

    def test_speech_longer_than_five_seconds_ends_after_pause(self):
        engine = EarsEngine.__new__(EarsEngine)
        engine.fs = 16000
        engine.model = FakeModel()
        quiet = np.zeros((1600, 1), dtype=np.float32)
        speech = np.full((1600, 1), 0.05, dtype=np.float32)
        blocks = [quiet] * 5 + [speech] * 65 + [quiet] * 12
        with patch("ears_engine.sd.InputStream", side_effect=lambda **kw: FakeInputStream(blocks, **kw)):
            transcript = engine.listen(max_duration=20)
        self.assertEqual(transcript, "long utterance")
        self.assertGreater(len(engine.model.audio) / engine.fs, 5)


if __name__ == "__main__":
    unittest.main()
