"""CPU speech isolation preserves the old installation and owns only its worker."""

import atexit
import base64
import io
import json
from threading import Event
import unittest
from unittest.mock import Mock, patch

import voice_engine as voices


class OnnxIntegrationTest(unittest.TestCase):
    def test_isolated_worker_selection_passes_cancellation_without_loading_in_parent(self):
        cancelled=Event()
        def start(voice,*args):voice.worker=Mock();voice.worker.poll.return_value=0;voice.worker_log=io.StringIO()
        with (patch.dict('os.environ',KOKORO_RUNTIME='onnx'),
              patch.object(voices,'ONNX_WORKER_PYTHON',Mock()),
              patch.object(voices.KokoroVoice,'_start_worker',autospec=True,side_effect=start) as worker,
              patch.object(voices.KokoroVoice,'_start_onnx') as direct):
            voice=voices.KokoroVoice(cancelled=cancelled)
            try:
                worker.assert_called_once_with(voice,voices.ONNX_WORKER_PYTHON,'voice.onnx_worker',cancelled)
                direct.assert_not_called()
            finally:voice.close()

    def test_failed_worker_start_never_replays_in_legacy_engine(self):
        with (patch.dict('os.environ',KOKORO_RUNTIME='onnx'),
              patch.object(voices,'ONNX_WORKER_PYTHON',Mock()),
              patch.object(voices.KokoroVoice,'_start_worker',side_effect=RuntimeError('worker failed')),
              patch.object(voices.KokoroVoice,'_start_onnx') as direct):
            with self.assertRaisesRegex(RuntimeError,'worker failed'):voices.KokoroVoice()
            direct.assert_not_called()

    def remote(self):
        voice=voices.KokoroVoice.__new__(voices.KokoroVoice)
        voice.onnx=True;voice.voice='af_bella';voice.lang_code='a';voice.speed=1.1
        voice.worker=Mock();voice.worker.stdin=io.StringIO();voice.worker_log=io.StringIO()
        voice.response_reader=Mock();voice.response_reader.read.return_value={'ok':True,'audio':base64.b64encode(b'WAV').decode()}
        return voice

    def test_remote_audio_is_played_only_by_caller_when_requested(self):
        voice=self.remote()
        with patch.object(voice,'_play_wav') as play:
            self.assertIsNone(voice.speak('A test.',return_audio=False))
            play.assert_called_once_with(b'WAV')
        request=json.loads(voice.worker.stdin.getvalue())
        self.assertIs(request['return_audio'],True);self.assertEqual(request['speed'],1.1)

    def test_browser_audio_does_not_play_and_empty_text_does_not_request(self):
        voice=self.remote()
        with patch.object(voice,'_play_wav') as play:
            self.assertEqual(voice.speak('A test.',return_audio=True),base64.b64encode(b'WAV').decode())
            play.assert_not_called()
        before=voice.worker.stdin.getvalue();voice.response_reader.reset_mock()
        self.assertIsNone(voice.speak('  '));self.assertEqual(voice.worker.stdin.getvalue(),before)
        voice.response_reader.read.assert_not_called()

    def test_stop_terminates_only_owned_onnx_worker_and_releases_handles(self):
        voice=self.remote();voice.worker.poll.return_value=None
        voice.worker.stdout=io.StringIO()
        with patch.object(voices.subprocess,'Popen') as spawn:
            voice.stop()
        voice.worker.terminate.assert_called_once();voice.worker.wait.assert_called_once_with(timeout=2)
        self.assertTrue(voice.worker.stdin.closed);self.assertTrue(voice.worker.stdout.closed)
        self.assertTrue(voice.worker_log.closed);spawn.assert_not_called()
