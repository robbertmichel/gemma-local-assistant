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

    def test_that_followup_keeps_the_previous_answer_in_context(self):
        history = [{"role": "assistant", "content": "DAMA explains data governance."}]
        with patch("web.chat._reply", return_value="Data governance") as reply:
            run_chat("summarize that", history, None, "bf_emma", False, lambda _event: None)
        messages = reply.call_args.args[0]
        self.assertIn("'that' refers to your immediately previous answer", messages[0]["content"])
        self.assertEqual(messages[-2], history[-1])

    def test_short_assent_keeps_the_previous_proposal_in_context(self):
        history = [{"role": "assistant", "content": "Shall I summarize the DAMA chapter?"}]
        for prompt in ("let's do that", "Let’s do that!", "do it", "ok", "confirmed", "approved"):
            with self.subTest(prompt=prompt), patch("web.chat._reply", return_value="Summary") as reply:
                run_chat(prompt, history, None, "bf_emma", False, lambda _event: None)
                messages = reply.call_args.args[0]
                self.assertEqual(messages[-2], history[-1])
                self.assertIn("Short replies", messages[0]["content"])

    def test_comic_followup_uses_chat_history_without_showing_draw_command(self):
        history = [{"role": "assistant", "content": "The scarecrow was outstanding in his field!"}]
        messages = [*history, {"role": "user", "content": "make a comic of that"}]
        self.assertEqual(_with_clock(messages), messages)
        events = []
        with patch("web.image_generation.generate_image", return_value="Comic created") as generate:
            result = run_chat("make a comic of that", history, None, "bf_emma",
                              False, events.append, allow_web=True)
        self.assertEqual(result, "Comic created")
        self.assertEqual(generate.call_args.args[:2], ("a comic of that", history))
        self.assertEqual(events, [])

    def test_architecture_diagram_renders_without_image_generation(self):
        events = []
        with patch("web.image_generation.generate_image") as flux:
            run_chat("Show me a diagram of the models used by Gemma", [], None,
                     "bf_emma", False, events.append, allow_web=False)
        flux.assert_not_called()
        spec = next(event["spec"] for event in events if event["type"] == "visualization")
        self.assertIn("Apple speech + Whisper base check", spec["rows"][1])
        self.assertIn([1, 5], spec["edges"])
        from web.visualizations import validate_spec
        validate_spec('flow', spec)
        labels = [label for row in spec['rows'] for label in row]
        dory = next(i for i, label in enumerate(labels) if label.startswith('Dory 2.0'))
        checks = next(i for i, label in enumerate(labels) if label.startswith('Host checks'))
        self.assertIn('Explicit worker', labels[dory])
        self.assertIn([dory, checks], spec['edges'])

    def test_show_it_replays_saved_diagram(self):
        spec = {"kind": "flow", "title": "Voice", "rows": [["Whisper"], ["Gemma"], ["Kokoro"]],
                "edges": [[0, 1], [1, 2]]}
        history = [{"role": "assistant", "content": "I made the Voice visualization.",
                    "images": [{"type": "visualization", "spec": spec}]}]
        events = []
        with patch("web.chat._reply") as reply:
            run_chat("show it", history, None, "bf_emma", False, events.append)
        reply.assert_not_called()
        self.assertEqual(events[0], {"type": "visualization", "spec": spec})

    def test_bar_chart_preserves_categories_and_values(self):
        events = []
        reply = {"message": {"content": (
            '{"title":"Sales","x_label":"Month","y_label":"Sales",'
            '"points":[{"x":"January","y":12},{"x":"February","y":-9}]}'
        )}}
        with patch("web.visualizations.local_gemma.chat", return_value=reply):
            run_chat("Make a bar chart of sales: January 12, February -9", [], None,
                     "bf_emma", False, events.append)
        spec = next(event["spec"] for event in events if event["type"] == "visualization")
        self.assertEqual(spec["points"], [{"x": "January", "y": 12}, {"x": "February", "y": -9}])

    def test_venn_keeps_explicit_region_counts(self):
        events = []
        reply = {"message": {"content": (
            '{"title":"Drinks","sets":["Tea","Coffee"],'
            '"regions":{"1":"Tea only","2":"Coffee only","3":"Both"}}'
        )}}
        with patch("web.visualizations.local_gemma.chat", return_value=reply):
            run_chat("Draw a Venn diagram: tea only 4, coffee only 7, both 3.",
                     [], None, "bf_emma", False, events.append)
        spec = next(event["spec"] for event in events if event["type"] == "visualization")
        self.assertEqual(spec["regions"], {"1": "4", "2": "7", "3": "3"})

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

    def test_stop_during_synthesis_does_not_emit_completed_stale_audio(self):
        from threading import Event
        cancelled, audio = Event(), []
        def finish_after_stop(*args, **kwargs):
            cancelled.set()
            return "stale audio"
        with patch("voice_engine.KokoroVoice") as engine:
            engine.return_value.speak.side_effect = finish_after_stop
            speech = SpeechQueue("af_bella", True, cancelled=cancelled, on_audio=audio.append)
            speech.add("Stop before this reaches playback.")
            speech.close()
        self.assertEqual(audio, [])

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
