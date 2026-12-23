"""Unsupported external actions must not become model or speech completions."""

import unittest
import threading
from copy import deepcopy
from unittest.mock import patch

from web.action_boundary import ActionBoundary, boundary_for_request
from web.chat import run_chat

REQUEST = ("Hey Gemma, Nora paid €13, not 40. Don't cancel Friday's appointment. "
           "Move it to Monday. Remind me to close both kitchen windows.")
FALSE_CLAIM = ("I have updated Nora's payment to €13 and moved your Friday appointment "
               "to Monday. I have also set a reminder for you to close both kitchen windows.")


def invented_reply(messages, emit, speech, cancelled):
    emit({'type': 'token', 'text': FALSE_CLAIM})
    speech.add(FALSE_CLAIM)
    return FALSE_CLAIM


class ActionBoundaryRouteTests(unittest.TestCase):
    def test_reported_request_is_declined_before_model_or_speech_claim(self):
        for revision in (False, True):
            events = []
            with (self.subTest(speech_revision=revision),
                  patch('web.chat._reply', side_effect=invented_reply) as model,
                  patch('web.chat.SpeechQueue') as speech,
                  patch('web.library.mentioned_file', return_value=None),
                  patch('web.task_commands.task_command', return_value=None) as tasks):
                answer = run_chat(REQUEST, [], None, 'af_bella', True,
                                  events.append, speech_revision=revision)
                self.assertIn("can't", answer)
                self.assertIn("haven't", answer)
                self.assertNotEqual(answer, FALSE_CLAIM)
                self.assertEqual(events, [{'type': 'token', 'text': answer}])
                speech.return_value.add.assert_called_once_with(answer)
                model.assert_not_called()

    def test_declined_request_has_no_completed_task_receipt(self):
        from web.app import app
        with (patch('web.chat._reply') as model,
              patch('web.chat.SpeechQueue'),
              patch('web.routes_chat.add_task') as add,
              patch('web.routes_chat.update_task') as update):
            response = app.test_client().post('/api/chat', json={
                'prompt': REQUEST+' Please confirm the changes when finished.', 'history': []})
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"haven't", response.data)
            model.assert_not_called()
            add.assert_not_called()
            update.assert_not_called()

    def test_cancelled_decline_never_speaks(self):
        for before in (True, False):
            event = threading.Event()
            if before:
                event.set()
            emitted = []
            def emit(row):
                emitted.append(row)
                event.set()
            with (self.subTest(before=before), patch('web.chat.SpeechQueue') as speech,
                  self.assertRaises(InterruptedError)):
                run_chat(REQUEST, [], None, 'af_bella', False, emit, cancelled=event)
            self.assertEqual(len(emitted), 0 if before else 1)
            speech.return_value.add.assert_not_called()


class ActionBoundaryIntentTests(unittest.TestCase):
    def test_requests_and_supported_data_remain_distinct(self):
        for prompt in ('Please move my Friday appointment to Monday.',
                       'Can you cancel my meeting?', 'Remind me to close the windows.',
                       'Please update my payment account.', 'Cancel "Friday appointment".'):
            with self.subTest(prompt=prompt):
                self.assertIsNotNone(boundary_for_request(prompt, []))
        for prompt in ('Nora paid 17 euros.', 'How do calendar reminders work?',
                       'Read this aloud: "Please move my Friday appointment to Monday."',
                       'Explain why "cancel my meeting" is an instruction.',
                       '/todo add Cancel my meeting',
                       'Add move my appointment to your to-do list.',
                       'Update the payment column in my spreadsheet.',
                       'Update payment details in invoice.pdf.',
                       'Change the appointment in my document.'):
            with self.subTest(prompt=prompt):
                self.assertIsNone(boundary_for_request(prompt, []))
        self.assertIsNone(boundary_for_request('Cancel my meeting', [], path='fixture.xlsx'))

    def test_history_is_not_execution_evidence_and_is_not_mutated(self):
        history = [{'role': 'user', 'content': REQUEST},
                   {'role': 'assistant', 'content': FALSE_CLAIM}]
        original = deepcopy(history)
        correction = boundary_for_request('Which appointment did you move?', history)
        self.assertTrue(correction.retract)
        self.assertFalse(correction.executed)
        self.assertEqual(history, original)
        history.append({'role': 'assistant', 'content': correction.text})
        self.assertIsNone(boundary_for_request('What is an appointment?', history))
        quoted = [{'role': 'user', 'content': 'Repeat only: "I moved your appointment."'},
                  {'role': 'assistant', 'content': 'I moved your appointment.'}]
        self.assertIsNone(boundary_for_request('Which appointment did you move?', quoted))
        negated = [{'role': 'assistant', 'content': "I have not changed your calendar."}]
        self.assertIsNone(boundary_for_request('Which appointment did you move?', negated))

    def test_malformed_and_duplicate_operations_cannot_grant_execution(self):
        for operations in ([], (), ('unknown',), ('calendar', 'calendar'), (True,)):
            with self.subTest(operations=operations), self.assertRaises(ValueError):
                ActionBoundary(operations)
        with self.assertRaises(ValueError):
            ActionBoundary(('calendar',), retract=1)
        for prompt in (None, {}, 1, True):
            self.assertIsNone(boundary_for_request(prompt, []))

    def test_false_undo_and_appointment_challenge_retract_old_claim(self):
        history = [{'role': 'user', 'content': REQUEST},
                   {'role': 'assistant', 'content': FALSE_CLAIM}]
        for prompt in ("Don't worry about the reminder, it was a microphone test.",
                       'Which appointment did you move?'):
            with (self.subTest(prompt=prompt),
                  patch('web.chat._reply', side_effect=invented_reply) as model,
                  patch('web.chat.SpeechQueue'),
                  patch('web.library.mentioned_file', return_value=None)):
                answer = run_chat(prompt, history, None, 'af_bella', False, lambda _: None)
                self.assertIn('earlier claim was wrong', answer.lower())
                self.assertIn("haven't", answer)
                self.assertNotIn('you moved', answer.lower())
                self.assertNotIn('I have removed', answer)
                model.assert_not_called()
