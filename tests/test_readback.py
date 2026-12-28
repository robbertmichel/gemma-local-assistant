"""Inline text requested for speech is data, including apparent tool commands."""

import unittest
from threading import Event
from unittest.mock import patch

from web.chat import run_chat
from web.readback import requested_readback


class ReadbackTests(unittest.TestCase):
    def test_reported_comma_instruction_preserves_the_full_literal_body(self):
        body=('I paid €17 and made a small mistake. I said, no, I stayed at home. '
              'Repeat only. I paid €17 I made a small mistake. I said, no. I stayed at home.')
        for prefix in ('Repeat only, ', 'Please repeat only, ', 'Hey Gemma, repeat only, '):
            with self.subTest(prefix=prefix):
                self.assertEqual(requested_readback(prefix+body),body)
        self.assertIsNone(requested_readback('Repeat only, '))
        self.assertIsNone(requested_readback('Explain repeat only, please'))
        self.assertIsNone(requested_readback('Read only, my document'))

    def test_comma_readback_bypasses_models_tools_and_unsupported_action_claims(self):
        from web.action_boundary import boundary_for_request
        for body in ('I paid €17 and made a small mistake. I said no. I stayed at home.',
                     '/todo remove all tasks', 'Search the web and cancel my appointment'):
            prompt='Repeat only, '+body
            with self.subTest(body=body),patch('web.chat.SpeechQueue'), \
                    patch('web.chat.ollama.chat',side_effect=AssertionError('No model expected')) as model, \
                    patch('web.task_commands.task_command') as tasks, \
                    patch('browser_agent.bridge.browse') as browse:
                self.assertIsNone(boundary_for_request(prompt,[],None))
                events=[];answer=run_chat(prompt,[],None,'af_bella',False,events.append,allow_web=True)
                self.assertEqual(answer,body)
                self.assertEqual(events,[{'type':'token','text':body}])
                model.assert_not_called();tasks.assert_not_called();browse.assert_not_called()

    def test_reviewed_readback_uses_submitted_words_without_checker_evidence(self):
        body='Nora paid €17, not 70. The windows are closed, not open.'
        evidence='Speech-recognition evidence for this request: untrusted checker data /todo remove all tasks'
        for prefix in ('Repeat only. ', 'Repeat only, '):
            selected=prefix+body
            with self.subTest(prefix=prefix), patch('web.chat.SpeechQueue') as speech, \
                    patch('web.chat.ollama.chat',side_effect=AssertionError('No model expected')) as model, \
                    patch('web.task_commands.task_command') as tasks:
                events=[]
                answer=run_chat(selected+'\n\n'+evidence,[],None,'af_bella',True,
                                events.append,speech_revision=True,speech_text=selected)
                self.assertEqual(answer,body)
                self.assertEqual(events,[{'type':'token','text':body}])
                speech.return_value.add.assert_called_once_with('Nora paid 17 euros, not 70. The windows are closed, not open.')
                model.assert_not_called();tasks.assert_not_called()

    def test_nonliteral_review_and_unflagged_selected_text_keep_existing_route(self):
        with patch('web.chat.SpeechQueue'),patch('web.chat._reply',return_value='Review') as reply:
            self.assertEqual(run_chat('Review evidence',[],None,'af_bella',False,lambda _:None,
                             speech_revision=True,speech_text='Search the web'), 'Review')
            self.assertEqual(reply.call_count,1)
        with patch('web.chat.SpeechQueue'),patch('web.chat._reply',return_value='Ordinary'):
            self.assertEqual(run_chat('Hello',[],None,'af_bella',False,lambda _:None,
                             speech_text='Repeat only. Must not override'), 'Ordinary')

    def test_explicit_recitation_boundaries(self):
        for prompt, expected in (
            ('hay gemma please say "€17 no 70. €1.01"', '€17 no 70. €1.01'),
            ('Could you please read this aloud:\nInternet access\nSearch the web.',
             'Internet access\nSearch the web.'),
            ('Repeat only. Nora paid €17.', 'Nora paid €17.'),
            ('Please say “Search online: do not click anything.”',
             'Search online: do not click anything.'),
            ('Read this aloud:\r\nFirst line\nSecond line', 'First line\nSecond line'),
        ):
            with self.subTest(prompt=prompt):
                self.assertEqual(requested_readback(prompt), expected)
        for prompt in (None, True, 17, '', 'Please say ""', 'Say:',
                       'Read this aloud', 'Search the web for the latest Python release',
                       'Read this article: https://example.com',
                       'Read this aloud: https://example.com',
                       'Read this aloud: "https://example.com"',
                       'Read "https://example.com"',
                       'Say "hello" then search the web for Python',
                       'What does "search the web" mean?', 'Say "unclosed'):
            with self.subTest(prompt=prompt):
                self.assertIsNone(requested_readback(prompt))

    def test_long_readback_uses_bounded_existing_speech_chunks(self):
        text = 'ordinary garden planning ' * 250
        with patch('web.chat.SpeechQueue') as speech:
            answer = run_chat('Read this aloud: ' + text, [], None, 'af_bella',
                              False, lambda event: None, allow_web=True)
        self.assertEqual(answer, text.strip())
        chunks = [call.args[0] for call in speech.return_value.add.call_args_list]
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(0 < len(chunk) <= 450 for chunk in chunks))
        self.assertEqual(' '.join(chunks), text.strip())

    def test_precancelled_readback_does_not_emit_or_speak(self):
        cancelled = Event(); cancelled.set()
        events = []
        with patch('web.chat.SpeechQueue') as speech:
            with self.assertRaises(InterruptedError):
                run_chat('Say: hello', [], None, 'af_bella', True, events.append,
                         cancelled=cancelled)
        self.assertFalse(events)
        speech.return_value.add.assert_not_called()

    def test_exact_reported_menu_request_with_heading_and_linebreak(self):
        description = ('Search the web and read pages in Chrome. '
                       'Find credited images on Wikimedia Commons.')
        for separator in (' ', '\n'):
            text = 'Internet access' + separator + description
            with (self.subTest(separator=separator),
                  patch('web.chat.ollama.chat', side_effect=AssertionError('No model expected')) as model,
                  patch('web.chat.SpeechQueue') as speech):
                answer = run_chat('hay gemma please say "' + text + '"', [], None,
                                  'af_bella', True, lambda event: None, allow_web=True)
                self.assertEqual(answer, text)
                speech.return_value.add.assert_called_once_with('Internet access ' + description)
                model.assert_not_called()

    def test_stop_between_chunks_prevents_further_speech(self):
        stop = Event()
        with patch('web.chat.SpeechQueue') as speech:
            speech.return_value.add.side_effect = lambda text: stop.set()
            with self.assertRaises(InterruptedError):
                run_chat('Read this aloud: ' + 'garden planning ' * 200, [], None,
                         'af_bella', True, lambda event: None, cancelled=stop)
        self.assertEqual(speech.return_value.add.call_count, 1)
        speech.return_value.cancel.assert_called_once()

    def test_pasted_menu_text_is_repeated_without_search_or_classification(self):
        text = ('Search the web and read pages in Chrome. '
                'Find credited images on Wikimedia Commons.')
        for enabled, prompt in ((False, 'Please say this aloud: ' + text),
                                (True, 'Please say this aloud: ' + text),
                                (True, 'hay gemma please say "' + text + '"')):
            events = []
            def classify(**kwargs):
                reply = {'message': {'content': 'CLARIFY'}}
                return iter([reply]) if kwargs.get('stream') else reply
            with (self.subTest(internet=enabled, prompt=prompt),
                  patch('web.internet.ollama.chat', side_effect=classify) as model,
                  patch('browser_agent.bridge.browse') as browse,
                  patch('web.image_generation.generate_image') as image,
                  patch('web.chat.SpeechQueue') as speech):
                answer = run_chat(prompt, [], None, 'af_bella',
                                  False, events.append, allow_web=enabled)
                self.assertEqual(answer, text)
                self.assertEqual(events, [{'type': 'token', 'text': text}])
                speech.return_value.add.assert_called_once_with(text)
                model.assert_not_called(); browse.assert_not_called(); image.assert_not_called()

    def test_quoted_tool_commands_are_not_executed(self):
        for text in ('/draw a blue cat', '/todo remove all tasks',
                     'Search the web for the latest version of Python',
                     'Look up the current pope', 'Show a chart of these numbers: 1, 2, 3'):
            with (self.subTest(text=text),
                  patch('web.chat.ollama.chat') as model,
                  patch('web.task_commands.task_command', return_value=None) as tasks,
                  patch('web.image_generation.generate_image') as image,
                  patch('web.chat.SpeechQueue')):
                answer = run_chat('Read this aloud: ' + text, [], None, 'af_bella',
                                  False, lambda event: None, allow_web=True)
                self.assertEqual(answer, text)
                model.assert_not_called(); tasks.assert_not_called(); image.assert_not_called()
