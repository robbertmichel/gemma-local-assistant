"""Stopping a chat ends its stream and active speech."""

import threading
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import local_gemma

from web.app import app
from web.chat import SpeechQueue, _watch_stop
from voice_engine import KokoroVoice
from web.task_store import list_tasks


class ChatStopTest(unittest.TestCase):
    def test_stop_endpoint_signals_the_matching_request(self):
        started = threading.Event()

        def wait_for_stop(*args, **kwargs):
            started.set()
            args[5]({"type": "status", "text": "Working"})
            kwargs["cancelled"].wait(2)
            raise InterruptedError()

        identifier = "a" * 32
        with tempfile.TemporaryDirectory() as temporary, \
             patch("web.task_store.TASKS_FILE", Path(temporary) / "tasks.json"), \
             patch("web.routes_chat.run_chat", side_effect=wait_for_stop):
            reply = app.test_client().post("/api/chat", json={"request_id": identifier,
                                           "prompt": "Analyse the DAMA document", "history": []}, buffered=False)
            self.assertTrue(started.wait(1))
            stopped = app.test_client().post("/api/chat/stop", json={"request_id": identifier})
            self.assertTrue(stopped.json["stopped"])
            self.assertIn(b'"type": "stopped"', b"".join(reply.response))
            self.assertEqual(list_tasks()[0]["state"], "stopped")
            reply.close()

    def test_cancel_stops_audio_worker(self):
        cancelled = threading.Event()
        finished = threading.Event()
        speech = SpeechQueue("bf_emma", False, cancelled=cancelled)
        speech.engine = Mock()
        watcher = threading.Thread(target=_watch_stop, args=(cancelled, finished, speech))
        watcher.start()
        cancelled.set()
        watcher.join(1)
        speech.engine.stop.assert_called_once()

    def test_kokoro_stop_terminates_playback_process(self):
        voice = KokoroVoice.__new__(KokoroVoice)
        voice.onnx = False
        voice.worker = Mock()
        voice.worker.poll.return_value = None
        voice.worker_log = Mock(closed=False)
        voice.stop()
        voice.worker.terminate.assert_called_once()
        voice.worker.wait.assert_called_once()
        voice.worker_log.close.assert_called_once()

    def test_gemma_network_error_is_identified_as_local(self):
        with patch("web.routes_chat.run_chat", side_effect=local_gemma.ResponseError("network error", 500)):
            reply = app.test_client().post("/api/chat", json={"prompt": "Hello", "history": []})
        self.assertIn(b"Local Gemma request failed: network error", reply.data)


if __name__ == "__main__":
    unittest.main()
