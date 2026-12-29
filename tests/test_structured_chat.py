"""Explicit JSON requests reach the wire without starting hardware in tests."""

from contextlib import nullcontext
import copy
import io
import json
from unittest import TestCase
from unittest.mock import patch

import local_gemma as gemma


class StructuredChatTest(TestCase):
    def test_json_and_schema_options_reach_both_stream_and_plain_requests(self):
        definition={'type':'object','properties':{'total':{'type':'integer'}},
                    'required':['total'],'additionalProperties':False}
        before=copy.deepcopy(definition)
        for value in ('json',definition):
            for streaming in (False,True):
                raw=(b'data: {"choices":[{"delta":{"content":"{}"},"finish_reason":"stop"}]}\n\n'
                     if streaming else b'{"choices":[{"message":{"content":"{}"},"finish_reason":"stop"}]}')
                with patch.object(gemma,'ensure_server'), \
                     patch.object(gemma,'exclusive_model_runtime',lambda **_:nullcontext()), \
                     patch.object(gemma,'_request',return_value=io.BytesIO(raw)) as request:
                    response=gemma.chat('test',[{'role':'user','content':'extract'}],stream=streaming,format=value)
                    if streaming:list(response)
                    payload=request.call_args.args[1]
                    self.assertIn('response_format',payload)
                    self.assertEqual(payload['response_format']['type'],'json_object' if value=='json' else 'json_schema')
        self.assertEqual(definition,before)

    def test_bad_or_conflicting_formats_fail_before_model_start(self):
        for kw in ({'format':True},{'format':'yaml'},
                   {'format':'json','response_format':{'type':'json_object'}},
                   {'response_format':{'type':'unsupported'}}):
            with patch.object(gemma,'ensure_server') as start,self.assertRaises(ValueError):
                gemma._chat('test',[{'role':'user','content':'x'}],**kw)
            start.assert_not_called()

    def test_explicit_wire_format_survives_the_public_wrapper(self):
        value={'type':'json_object'};before=copy.deepcopy(value)
        with patch.object(gemma,'ensure_server'), \
             patch.object(gemma,'exclusive_model_runtime',lambda **_:nullcontext()), \
             patch.object(gemma,'_request',return_value=io.BytesIO(
                 b'{"choices":[{"message":{"content":"{}"},"finish_reason":"stop"}]}')) as request:
            gemma.chat('test',[{'role':'user','content':'extract'}],response_format=value)
            self.assertEqual(request.call_args.args[1]['response_format'],value)
        self.assertEqual(value,before)
