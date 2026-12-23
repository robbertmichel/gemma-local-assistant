"""Read-only model claims never become app-owned execution confirmations."""

import threading
import unittest
from unittest.mock import Mock, patch

from web.generated_reply import checked_reply, UNVERIFIED
from web.execution_scope import execution_scope
from web.chat import _reply


class GeneratedReplyTests(unittest.TestCase):
    def test_completion_claims_are_withheld_without_receipts(self):
        cases = (
            "I have updated Nora's payment to €13.",
            "I've moved your appointment to Monday.",
            "I have also set a reminder for the kitchen windows.",
            "We deleted that reminder.", "I just ran all the tests.",
            "I've written the workbook.", "I saved output.xlsx.",
            "Your Friday appointment has been rescheduled.",
            "The workbook was saved.", "All set.", "Done!",
            "We have made those changes.", "I successfully pushed the fix.")
        for text in cases:
            with self.subTest(text=text), execution_scope('a'*32) as execution:
                self.assertEqual(checked_reply(text), UNVERIFIED)
                self.assertEqual(execution.task_status()[0], 'error')

    def test_advice_negations_and_factual_reports_are_preserved(self):
        for text in ("Nora paid €17, not €70.", "I haven't changed your calendar.",
                     "I have not saved the workbook.", "You can save this draft.",
                     "The tests have not been run.", "I found two missing cells.",
                     "I can help you update it.", "17 + 13 = 30."):
            with self.subTest(text=text):
                self.assertEqual(checked_reply(text), text)
        for text in (None, {}, True, 17):
            with self.subTest(text=text), self.assertRaises(ValueError):
                checked_reply(text)

    def test_split_tokens_never_release_completion_claim_prefix(self):
        events, speech = [], Mock()
        chunks = [{'message': {'content': value}} for value in (
            'I have up', 'dated Nora', "'s payment.", ' Another claim.')]
        with patch('web.chat.ollama.chat', return_value=iter(chunks)):
            answer = _reply([{'role': 'user', 'content': 'Explain the note'}], events.append, speech)
        self.assertEqual(answer, UNVERIFIED)
        self.assertEqual(events, [{'type': 'token', 'text': UNVERIFIED}])
        self.assertNotIn('updated', ' '.join(call.args[0] for call in speech.add.call_args_list))

    def test_safe_stream_preserves_spacing_and_releases_before_generation_ends(self):
        events, speech = [], Mock()
        def generate(**kwargs):
            yield {'message': {'content': 'First sentence. '}}
            self.assertEqual(events[0]['text'], 'First sentence.')
            yield {'message': {'content': 'Second sentence.'}}
        with patch('web.chat.ollama.chat', side_effect=generate):
            answer = _reply([{'role': 'user', 'content': 'Explain'}], events.append, speech)
        self.assertEqual(answer, 'First sentence. Second sentence.')
        self.assertEqual(''.join(event['text'] for event in events), answer)

    def test_cancelled_tail_never_reaches_display_or_speech(self):
        stopped, events, speech = threading.Event(), [], Mock()
        def generate(**kwargs):
            yield {'message': {'content': 'Not complete'}}
            stopped.set()
        with patch('web.chat.ollama.chat', side_effect=generate):
            with self.assertRaises(InterruptedError):
                _reply([], events.append, speech, stopped)
        self.assertEqual(events, [])
        speech.add.assert_not_called()

    def test_read_only_excel_final_and_limit_replies_cannot_claim_writes(self):
        from local_gemma import _ChatResponse
        from web.excel_mcp_client import run_excel, _limit_answer
        response = _ChatResponse({'message': {'content': 'I saved the updated workbook.'}})
        with patch('web.excel_mcp_client.ollama.chat', return_value=response):
            events = []
            answer = run_excel('Read-only: explain Excel files.', [], events.append)
            self.assertEqual(answer, UNVERIFIED)
            self.assertEqual(events[-1], {'type': 'token', 'text': UNVERIFIED})
            self.assertEqual(_limit_answer([], events.append), UNVERIFIED)

    def test_excel_cancellation_reaches_model_and_withholds_finished_reply(self):
        from local_gemma import _ChatResponse
        from web.excel_mcp_client import run_excel, _limit_answer
        for operation in (lambda emit: run_excel('Read-only Excel list.', [], emit),
                          lambda emit: _limit_answer([], emit)):
            stopped, events = threading.Event(), []
            def finish(**kwargs):
                self.assertIs(kwargs['cancelled'], stopped)
                stopped.set()
                return _ChatResponse({'message': {'content': 'Old reply'}})
            with patch('web.excel_mcp_client.ollama.chat', side_effect=finish):
                with self.assertRaises(InterruptedError):
                    with execution_scope('b'*32, stopped) as execution:
                        operation(events.append)
            self.assertEqual(events, [])
            self.assertEqual(execution.task_status()[0], 'stopped')

    def test_explicit_negative_write_requests_offer_no_mutating_tools(self):
        from types import SimpleNamespace
        from web.excel_mcp_client import allowed_tools
        tools = [SimpleNamespace(name=name) for name in (
            'read_range', 'preview_write_cells', 'write_cells', 'create_workbook')]
        for verb in ('create', 'build', 'edit', 'change', 'update', 'write', 'fill', 'add', 'correct', 'fix'):
            for negative in ("don't", 'do not', 'never', 'don’t'):
                with self.subTest(verb=verb, negative=negative):
                    result = allowed_tools(f'{negative} {verb} this Excel workbook; explain only', tools)
                    self.assertEqual([tool.name for tool in result], ['read_range'])

    def test_rejected_second_sentence_has_a_visible_separator(self):
        chunks = [{'message': {'content': value}} for value in ('A useful fact. ', 'I saved it.')]
        events = []
        with patch('web.chat.ollama.chat', return_value=iter(chunks)):
            answer = _reply([], events.append, Mock())
        self.assertEqual(answer, 'A useful fact.\n\n'+UNVERIFIED)
