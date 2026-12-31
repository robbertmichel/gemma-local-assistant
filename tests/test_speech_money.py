"""Currency speech must preserve exact amounts and displayed answers."""

from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

import assistant
from voice.speech_text import prepare_for_speech
from web.chat import SpeechQueue, _reply


class SpeechMoneyTests(unittest.TestCase):
    def test_iso_euro_prefix_is_spoken_as_currency(self):
        cases = {
            'Total: EUR 41.00': 'Total: 41 euros',
            'EUR 1.01': '1 euro and 1 cent',
            'EUR 0,50': '0 euros and 50 cents',
            'EUR\u00a017.50': '17 euros and 50 cents',
            '-EUR 17': 'minus 17 euros',
            'EUR -17.5': 'minus 17 euros and 50 cents',
            '(EUR 35.00).': '(35 euros).',
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(prepare_for_speech(source), expected)
        for source in ('EUR 1,234.56', 'EUR 17kg', 'EUR 17.501',
                       'EUR 17 - EUR 20', 'EUR 17–€20', '€17–EUR 20',
                       '-EUR -17', 'NEUR 17', 'EUR/USD 17', 'EUR １７'):
            with self.subTest(source=source):
                self.assertEqual(prepare_for_speech(source), source)

    def test_explicit_euro_amounts_in_english_speech_order(self):
        cases = {
            'Nora paid €17, not €70.': 'Nora paid 17 euros, not 70 euros.',
            '€1 and €0': '1 euro and 0 euros',
            '€1000': '1000 euros',
            '€17.50': '17 euros and 50 cents',
            '€17,50': '17 euros and 50 cents',
            '€1.01': '1 euro and 1 cent',
            '€0.01': '0 euros and 1 cent',
            '€17.5': '17 euros and 50 cents',
            '€17.00': '17 euros',
            '-€17': 'minus 17 euros',
            '€-17.50': 'minus 17 euros and 50 cents',
            '−€0.01': 'minus 0 euros and 1 cent',
            '+€17': 'plus 17 euros',
            '€\u00a017,50': '17 euros and 50 cents',
            '(€17).': '(17 euros).',
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(prepare_for_speech(source), expected)

    def test_ambiguous_or_non_euro_notation_is_not_guessed(self):
        for source in ('€1,234.56', '€1.234,56', '€1,234', '€1.234',
                       '$17', '£17', '17 EUR', '€17m', '€17kg', '€17.501',
                       '€17–€20', '€17 - €20', '-€-17', '€１７'):
            with self.subTest(source=source):
                self.assertEqual(prepare_for_speech(source), source)

    def test_cli_changes_speech_only(self):
        displayed = 'Nora paid €17, not €70.'
        chunks = iter([{'message': {'content': displayed}}])
        with (patch('assistant.ollama.chat', return_value=chunks),
              patch('voice.speaker.acquire_voice') as factory,
              redirect_stdout(StringIO())):
            answer = assistant.stream_reply([{'role': 'user', 'content': 'Repeat the amount'}])
        self.assertEqual(answer, displayed)
        factory.return_value.speak.assert_called_once_with('Nora paid 17 euros, not 70 euros.')

    def test_browser_queue_changes_speech_only(self):
        displayed = 'Nora paid €17.50, not €70.'
        events = []
        chunks = iter([{'message': {'content': displayed}}])
        with (patch('web.chat.ollama.chat', return_value=chunks),
              patch('voice.retention.acquire_voice') as factory):
            speech = SpeechQueue('af_bella', True, 1.1)
            try:
                answer = _reply([{'role': 'user', 'content': 'Repeat the amount'}],
                                events.append, speech)
            finally:
                speech.close()
        self.assertEqual(answer, displayed)
        self.assertEqual(''.join(event['text'] for event in events), displayed)
        factory.return_value.speak.assert_called_once_with('Nora paid 17 euros and 50 cents, not 70 euros.')

    def test_streamed_iso_currency_changes_speech_not_answer(self):
        displayed = 'Reference: CEDAR-24. Total: EUR 41.00.'
        events = []
        chunks = iter({'message': {'content': value}}
                      for value in ('Reference: CEDAR-24. Total: E', 'UR ', '41.', '00.'))
        with (patch('web.chat.ollama.chat', return_value=chunks),
              patch('voice.retention.acquire_voice') as factory):
            speech = SpeechQueue('af_bella', True, 1.1)
            try:
                answer = _reply([{'role': 'user', 'content': 'Give the total'}],
                                events.append, speech)
            finally:
                speech.close()
        self.assertEqual(answer, displayed)
        self.assertEqual(''.join(event['text'] for event in events), displayed)
        spoken = ' '.join(call.args[0] for call in factory.return_value.speak.call_args_list)
        self.assertEqual(spoken, 'Reference: CEDAR-24. Total: 41 euros.')
