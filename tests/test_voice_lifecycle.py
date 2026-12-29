"""Closing speech must release ownership, including interpreter-exit hooks."""

import atexit
import gc
from types import SimpleNamespace
import unittest
import weakref
from unittest.mock import Mock, patch

from voice_engine import KokoroVoice


class VoiceLifecycleTest(unittest.TestCase):
    def setUp(self):
        # These cases exercise the legacy in-process implementation explicitly.
        from pathlib import Path
        override=patch('voice_engine.ONNX_WORKER_PYTHON',Path('/missing-test-onnx-worker/python'))
        override.start();self.addCleanup(override.stop)

    def test_closed_onnx_wrapper_and_model_are_collectible(self):
        def start(voice):
            voice.engine=SimpleEngine()
        with patch.dict('os.environ', {'KOKORO_RUNTIME': 'onnx'}), \
             patch.object(KokoroVoice, '_start_onnx', start):
            voice=KokoroVoice()
            wrapper=weakref.ref(voice);model=weakref.ref(voice.engine)
            try:
                voice.close()
                del voice
                gc.collect()
                self.assertIsNone(wrapper(), 'Exit callback retained closed voice')
                self.assertIsNone(model(), 'Closed model remained retained')
            finally:
                if wrapper() is not None: atexit.unregister(wrapper().close)

    def test_onnx_close_releases_model_and_closes_archive_only_once(self):
        model=SimpleEngine()
        with patch.dict('os.environ', {'KOKORO_RUNTIME': 'onnx'}), \
             patch.object(KokoroVoice, '_start_onnx', lambda voice:setattr(voice, 'engine', model)):
            voice=KokoroVoice()
            try:
                voice.close();voice.close()
                self.assertIsNone(voice.engine)
                model.voices.close.assert_called_once()
            finally: atexit.unregister(voice.close)

    def test_failed_onnx_archive_close_still_releases_model_and_callback(self):
        model=SimpleEngine();model.voices.close.side_effect=OSError('archive error')
        with patch.dict('os.environ', {'KOKORO_RUNTIME': 'onnx'}), \
             patch.object(KokoroVoice, '_start_onnx', lambda voice:setattr(voice, 'engine', model)):
            voice=KokoroVoice();reference=weakref.ref(voice)
            try:
                with self.assertRaisesRegex(OSError, 'archive error'): voice.close()
                self.assertIsNone(voice.engine)
                del voice;gc.collect()
                self.assertIsNone(reference())
            finally:
                if reference() is not None: atexit.unregister(reference().close)


    def test_terminated_native_wrapper_is_collectible(self):
        with patch.dict('os.environ', {'KOKORO_RUNTIME': 'onnx'}), \
             patch.object(KokoroVoice, '_start_onnx', lambda voice:setattr(voice, 'engine', SimpleEngine())):
            voice=KokoroVoice();voice.onnx=False
            voice.worker=Mock();voice.worker.poll.return_value=None
            voice.worker_log=Mock();reference=weakref.ref(voice)
            try:
                voice.stop()
                voice.worker.terminate.assert_called_once()
                del voice;gc.collect()
                self.assertIsNone(reference(), 'Exit callback retained terminated voice')
            finally:
                if reference() is not None: atexit.unregister(reference().close)


class PcmComparisonTest(unittest.TestCase):
    def test_numeric_difference_and_shape_guard(self):
        from array import array
        from pathlib import Path
        import tempfile
        import wave
        from benchmarks import kokoro_fidelity
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            for filename,values in (('a.wav',[0,100,-100]),('b.wav',[1,99,-98])):
                with wave.open(str(root/filename),'wb') as wav:
                    wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(24000)
                    wav.writeframes(array('h',values).tobytes())
            first=dict(path='a.wav',wav_shape=[1,2,24000,3])
            second=dict(path='b.wav',wav_shape=[1,2,24000,3])
            with patch.object(kokoro_fidelity,'ROOT',root):
                result=kokoro_fidelity.distance(first,second)
                self.assertEqual(result['max_abs_lsb'],2)
                self.assertAlmostEqual(result['rms_lsb'],2**.5)
                second['wav_shape']=[1,2,24000,4]
                with self.assertRaisesRegex(ValueError,'shape changed'):
                    kokoro_fidelity.distance(first,second)


class SimpleEngine:
    def __init__(self):
        self.voices=SimpleNamespace(close=Mock())
