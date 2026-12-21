"""PCM/WAV byte compatibility, ownership and native boundary failures."""

import io
from pathlib import Path
import unittest
from unittest.mock import patch
import warnings
import wave

import numpy as np
from voice import audio_pcm as pcm


class AudioPcmTest(unittest.TestCase):
    def test_native_bytes_match_edges_random_and_input_is_unchanged(self):
        rng = np.random.default_rng(42)
        audio = np.concatenate([np.array([np.nan, np.inf, -np.inf, -1, 0, 1], dtype=np.float32),
                                rng.uniform(-2, 2, 100000).astype(np.float32)])
        saved = audio.copy()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            expected = pcm.pcm16(audio, "numpy").tobytes()
        for backend in ("c", "rust"):
            path = pcm.ROOT/".native-runtime/audio-pcm"/f"libgemma_pcm_{backend}.dylib"
            if not path.is_file():
                continue  # Test missing builds separately; no compilation in tests.
            with self.subTest(backend=backend):
                actual = pcm.pcm16(audio, backend)
                self.assertEqual(actual.tobytes(), expected)
                self.assertFalse(np.shares_memory(audio, actual))
                np.testing.assert_array_equal(audio, saved)

    def test_other_dtypes_and_strides_preserve_numpy_semantics(self):
        for audio in (np.linspace(-2, 2, 20, dtype=np.float64),
                      np.linspace(-2, 2, 20, dtype=np.float32)[::2],
                      np.empty(0, dtype=np.float32)):
            expected = pcm.pcm16(audio, "numpy")
            for backend in ("c", "rust"):
                np.testing.assert_array_equal(pcm.pcm16(audio, backend), expected)

    def test_wav_format_chunk_order_and_empty(self):
        chunks = [np.array([1, 0], dtype=np.float32), np.array([-1], dtype=np.float32)]
        data = pcm.wav_audio(chunks, 24000, "numpy")
        with wave.open(io.BytesIO(data), "rb") as stream:
            self.assertEqual((stream.getnchannels(), stream.getsampwidth(), stream.getframerate()), (1, 2, 24000))
            self.assertEqual(stream.readframes(3), b'\xff\x7f\x00\x00\x01\x80')
        self.assertEqual(pcm.wav_audio([], 24000), b"")

    def test_missing_native_library_fails_without_compiling(self):
        pcm.converter.cache_clear()
        with patch.object(pcm.ctypes, "CDLL", side_effect=OSError("missing")):
            with self.assertRaisesRegex(RuntimeError, "rerun installation"):
                pcm.pcm16(np.zeros(4, dtype=np.float32), "c")

    def test_unknown_backend_is_rejected(self):
        with self.assertRaises(ValueError):
            pcm.pcm16(np.zeros(4, dtype=np.float32), "unknown")

    def test_both_speech_callers_preserve_wav_bytes(self):
        import ast
        from voice_engine import KokoroVoice
        if not (pcm.ROOT/".native-runtime/audio-pcm/libgemma_pcm_c.dylib").is_file():
            self.skipTest("Install the native PCM helper to qualify speech callers")
        audio = np.linspace(-1.5, 1.5, 1000, dtype=np.float32)
        expected = pcm.wav_audio([audio], 24000, "numpy")
        engine = KokoroVoice.__new__(KokoroVoice)
        self.assertEqual(engine._onnx_wav(audio, 24000), expected)
        # Exercise the actual worker adapter without importing MLX/loading Kokoro.
        tree = ast.parse((pcm.ROOT/"voice/mlx_worker.py").read_text())
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == "wav_audio")
        namespace = {"np": np}
        exec(compile(ast.Module(body=[function], type_ignores=[]), "mlx_adapter", "exec"), namespace)
        self.assertEqual(namespace["wav_audio"]([audio], 24000), expected)
