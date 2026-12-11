"""Long chats stay connected and saved uploads can be selected again."""

import io
import json
import queue
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from web.app import app
from web.chat import run_chat, local_time_reply, SpeechQueue, _with_clock


class ChatReliabilityTest(unittest.TestCase):
    def test_direct_time_question_uses_local_clock(self):
        events = []
        with patch("web.chat.ollama.chat") as model:
            answer = run_chat("please tell the time", [], None, "bf_emma", False, events.append)
        self.assertRegex(answer, r"^It's \d{2}:\d{2}:\d{2} in Amsterdam \((?:CET|CEST)\)")
        self.assertEqual(events, [{"type": "token", "text": answer}])
        model.assert_not_called()
        self.assertIsNone(local_time_reply("How long does inference take?"))
        self.assertIn("Amsterdam", local_time_reply("I'm benchmarking, please tell the time."))
        self.assertRegex(local_time_reply("What's today's date?"), r"^Today is \w+, \d{2} \w+ \d{4}")

    def test_model_receives_current_clock_without_changing_history(self):
        messages = [{"role": "system", "content": "Gemma"},
                    {"role": "user", "content": "What time should we start tomorrow?"}]
        request = _with_clock(messages)
        self.assertEqual(messages[-1]["content"], "What time should we start tomorrow?")
        self.assertEqual(request[0], messages[0])
        self.assertIn("timezone Europe/Amsterdam", request[-1]["content"])
        self.assertIn("What time should we start tomorrow?", request[-1]["content"])

    def test_speech_failure_does_not_fail_completed_text_answer(self):
        failures = []
        with patch.object(SpeechQueue, "_speak", side_effect=RuntimeError("speaker failed")), \
             self.assertLogs("web.chat", level="ERROR"):
            speech = SpeechQueue("bf_emma", True, on_error=failures.append)
            speech.add("The answer is ready.")
            speech.close()
        self.assertEqual(failures, ["Voice playback failed: speaker failed"])

    def test_browser_speech_sends_generated_audio(self):
        audio = []
        with patch("voice_engine.KokoroVoice") as engine:
            engine.return_value.speak.return_value = "UklGRg=="
            speech = SpeechQueue("bf_emma", True, on_audio=audio.append)
            speech.add("Hello, world.")
            speech.close()
        engine.return_value.speak.assert_called_once_with("Hello, world.", return_audio=True)
        self.assertEqual(audio, ["UklGRg=="])

    def test_app_speech_streams_audio_to_browser(self):
        events = []
        with patch("web.chat.ollama.chat", return_value=[{"message": {"content": "Hello, world."}}]), \
             patch("voice_engine.KokoroVoice") as engine:
            engine.return_value.speak.return_value = "UklGRg=="
            answer = run_chat("Say hello.", [], None, "bf_emma", True, events.append)
        self.assertEqual(answer, "Hello, world.")
        engine.return_value.speak.assert_called_once_with("Hello, world.", return_audio=True)
        self.assertIn({"type": "audio", "data": "UklGRg=="}, events)
        self.assertNotIn(b"data-native-speech", app.test_client().get("/").data)


    def test_idle_stream_sends_heartbeat(self):
        with patch("web.routes_chat.run_chat", return_value="done"), \
             patch("web.routes_chat.queue.Queue.get", side_effect=[queue.Empty(), {"type": "done", "answer": "done"}]):
            reply = app.test_client().post("/api/chat", json={"prompt": "Hi", "history": []}, buffered=False)
            lines = [json.loads(chunk) for chunk in reply.response]
        self.assertEqual(lines[0]["type"], "heartbeat")
        self.assertEqual(lines[1]["type"], "done")

    def test_uploaded_file_can_be_restored_by_id(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch("web.storage.UPLOADS", Path(temporary)):
            client = app.test_client()
            upload = client.post("/api/upload", data={"file": (io.BytesIO(b"Hello"), "notes.txt")})
            self.assertEqual(upload.status_code, 200)
            saved = client.get(f"/api/upload/{upload.json['id']}")
            self.assertEqual(saved.json, upload.json)


if __name__ == "__main__":
    unittest.main()
