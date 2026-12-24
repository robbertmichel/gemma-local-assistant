"""Request and helper-budget validation before SDK generation."""

import copy
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

from inference_backends import litert_requests as requests
from inference_backends.litert_protocol import State, budget_request


class RequestTest(unittest.TestCase):
    def test_duplicates_nonfinite_and_nonobjects_are_rejected(self):
        for body in ('{"a":1,"a":2}', '{"x":NaN}', '{"nested":{"x":1e999}}', 'null', '[]'):
            with self.subTest(body=body), self.assertRaises(ValueError):
                requests.decode(body)

    def test_budgets_thinking_and_tools_require_exact_types(self):
        valid = {'messages':[{'role':'user','content':'hello'}], 'max_tokens':16}
        before = copy.deepcopy(valid)
        self.assertEqual(requests.chat(valid), valid)
        self.assertEqual(valid, before)
        invalid = [{'max_tokens':True}, {'max_tokens':1.5}, {'max_tokens':0},
            {'max_tokens':12289}, {'stream':1}, {'temperature':float('inf')},
            {'temperature':True}, {'chat_template_kwargs':{'enable_thinking':'false'}},
            {'tools':{}}, {'top_k':1}, {'extra':True}, {'messages':[]},
            {'tools':[{'function':{'name':'same'}},{'function':{'name':'same'}}]}]
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(ValueError):
                requests.chat(dict(valid, **change))

    def test_helper_uses_sdk_template_and_tokenizer_without_generating(self):
        lm = SimpleNamespace(ThinkingConfig=lambda **kwargs:kwargs)
        engine = MagicMock(); conversation = engine.create_conversation.return_value.__enter__.return_value
        conversation.render_message_to_string.return_value = 'POLICY\nEVIDENCE'
        state = State()
        payload = {'messages':[{'role':'system','content':'POLICY'}, {'role':'user','content':'EVIDENCE'}],
                   'chat_template_kwargs':{'enable_thinking':False}}
        self.assertEqual(budget_request(lm,engine,state,'/apply-template',payload),{'prompt':'POLICY\nEVIDENCE'})
        conversation.send_message.assert_not_called(); conversation.send_message_stream.assert_not_called()
        engine.tokenize.return_value = [17,20]
        self.assertEqual(budget_request(lm,engine,state,'/tokenize',
            {'content':'POLICY\nEVIDENCE','parse_special':True}),{'tokens':[17,20]})
        conversation.render_message_to_string.return_value = 'EVIDENCE'
        with self.assertRaisesRegex(RuntimeError,'complete helper context'):
            budget_request(lm,engine,state,'/apply-template',payload)
        self.assertTrue(state.lock.acquire(blocking=False));state.lock.release()
        for value in (False,0,1,'true'):
            with self.assertRaises(ValueError):
                budget_request(lm,engine,state,'/tokenize',{'content':'x','parse_special':value})
