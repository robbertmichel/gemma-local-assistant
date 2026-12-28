"""Independent checks must not silently change a request's meaning."""

from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from voice.transcription_check import compare, check_file
from web import jobs, transcription_checks as checks


class ComparisonTest(unittest.TestCase):
    def test_punctuation_agreement_needs_no_meaning_comparison(self):
        report = compare("Hello, Gemma!", {"text": "hello Gemma", "reliable": True})
        self.assertEqual(report["state"], "agree")
        self.assertFalse(report["needs_clarification"])

    def test_changed_meaning_requires_clarification(self):
        report = compare("Keep the invoice", {"text": "Delete the invoice", "reliable": True})
        self.assertTrue(report["needs_clarification"])
        self.assertEqual(report["alternative"], "Delete the invoice")

    def test_wording_difference_leaves_meaning_to_the_conversation(self):
        report = compare("Please open the file", {"text": "Open the file please", "reliable": True})
        self.assertEqual(report["state"], "wording")
        self.assertEqual(report["meaning"], "unassessed")

    def test_different_amount_is_flagged_for_clarification(self):
        report = compare("Pay 15 euros", {"text": "Pay 50 euros", "reliable": True})
        self.assertTrue(report["needs_clarification"])
        self.assertEqual(report["state"], "different")

    def test_uncertain_checker_does_not_claim_agreement(self):
        report = compare("Keep it", {"text": "Keep it", "reliable": False})
        self.assertTrue(report["needs_clarification"])
        self.assertEqual(report["state"], "uncertain")

    def test_missing_weights_do_not_start_downloads(self):
        with patch.dict("os.environ", {"GEMMA_WHISPER_CHECK_BACKEND": "python"}), \
             patch("voice.transcription_check.BASE_WEIGHTS", Mock(is_file=lambda: False)), \
             patch("voice.transcription_check.subprocess.run") as execute:
            with self.assertRaises(RuntimeError):
                check_file(Path("clip.wav"), "Hello", "en-US")
            execute.assert_not_called()


class CheckLifecycleTest(unittest.TestCase):
    def test_owned_copy_is_cleaned_and_slot_released_even_on_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            original = Path(temporary)/"clip.wav"
            original.write_bytes(b"audio")
            for fail in (False, True):
                owned = []
                def action(path, primary, locale):
                    owned.append(path)
                    self.assertTrue(path.is_file())
                    if fail:
                        raise RuntimeError("failed")
                    return {"state": "agree"}
                def start(kind, run, **kwargs):
                    self.assertEqual(kwargs["ttl"], 300)
                    try:
                        run("identifier")
                    except RuntimeError:
                        pass  # The real job runner stores worker failures rather than raising here.
                    return "identifier"
                gate = threading.BoundedSemaphore(1)
                with patch.object(checks, "_slot", gate), \
                     patch.object(checks, "availability_error", return_value=None), \
                     patch.object(checks, "check_file", side_effect=action), \
                     patch.object(checks, "start_job", side_effect=start):
                    checks.start_check(original, "Hello", "en-US")
                    self.assertFalse(owned[0].exists())
                    self.assertTrue(original.exists())
                    self.assertTrue(gate.acquire(blocking=False))
                    gate.release()

    def test_busy_checker_does_not_queue_another_model(self):
        gate = threading.BoundedSemaphore(1)
        gate.acquire()
        with patch.object(checks, "_slot", gate), \
             patch.object(checks, "availability_error", return_value=None), \
             patch.object(checks, "start_job") as start:
            report = checks.start_check(Path("clip.wav"), "Hello", "en-US")
            self.assertEqual(report["state"], "unavailable")
            start.assert_not_called()
        gate.release()

    def test_completed_check_result_expires_without_changing_other_jobs(self):
        def immediate_thread(target, **kwargs):
            return Mock(start=target)
        with patch.dict(jobs._jobs, {}, clear=True), \
             patch.object(jobs.threading, "Thread", side_effect=immediate_thread), \
             patch.object(jobs.time, "monotonic", return_value=10):
            temporary = jobs.start_job("transcription-check", lambda _: "private", ttl=1)
            durable = jobs.start_job("mp3", lambda _: "file")
            self.assertEqual(jobs.get_job(temporary)["state"], "done")
            with patch.object(jobs.time, "monotonic", return_value=12):
                self.assertIsNone(jobs.get_job(temporary))
                self.assertIsNotNone(jobs.get_job(durable))


class SpeechRevisionTest(unittest.TestCase):
    def test_revision_cannot_replay_work_commands(self):
        from web.chat import run_chat
        with patch("web.chat._reply", return_value="Which wording did you intend?") as reply, \
             patch("web.work_area.work_command") as work:
            answer = run_chat("/work save note.md\nKeep this", [], None, "af_bella", False,
                              lambda _: None, speech_revision=True)
        self.assertIn("Which wording", answer)
        work.assert_not_called()
        self.assertIn("Do not repeat actions", reply.call_args.args[0][0]["content"])

    def test_actual_reviewed_readback_stream_never_calls_model(self):
        import json
        from web.app import app
        body='Nora paid €17, not 70. The windows are closed, not open.'
        selected='Repeat only. '+body
        with patch('web.chat.SpeechQueue'), \
                patch('web.chat.ollama.chat',side_effect=AssertionError('No model expected')) as model:
            response=app.test_client().post('/api/chat',json={
                'prompt':selected+'\n\nChecker evidence',
                'speech_revision':True,'speech_text':selected,'speak':False})
            self.assertEqual(response.status_code,200)
            events=[json.loads(line) for line in response.get_data(as_text=True).splitlines()]
        self.assertEqual([x['text'] for x in events if x['type']=='token'],[body])
        self.assertEqual(events[-1],{'type':'done','answer':body})
        model.assert_not_called()

    def test_route_forwards_separate_selected_speech_text_only_for_review(self):
        from web.app import app
        for revision in (False,True):
            with self.subTest(revision=revision),patch('web.routes_chat.run_chat',return_value='Done') as run:
                response=app.test_client().post('/api/chat',json={
                    'prompt':'Request and checker evidence','speech_revision':revision,
                    'speech_text':'Repeat only. Selected text'})
                self.assertEqual(response.status_code,200)
                response.get_data()
                if revision:self.assertEqual(run.call_args.kwargs['speech_text'],'Repeat only. Selected text')
                else:self.assertNotIn('speech_text',run.call_args.kwargs)

    def test_invalid_selected_speech_text_is_rejected_before_chat(self):
        from web.app import app
        for value in (True,17,[],{}):
            with self.subTest(value=value),patch('web.routes_chat.run_chat') as run:
                response=app.test_client().post('/api/chat',json={
                    'prompt':'Repeat only. Hello','speech_revision':True,'speech_text':value})
                self.assertEqual(response.status_code,400)
                run.assert_not_called()

    def test_route_forwards_conversation_only_revision_flag(self):
        from web.app import app
        with patch("web.routes_chat.run_chat", return_value="Please clarify") as run:
            reply = app.test_client().post("/api/chat", json={
                "prompt": "Speech check: two versions disagree", "speech_revision": True})
        self.assertEqual(reply.status_code, 200)
        self.assertTrue(run.call_args.kwargs["speech_revision"])
