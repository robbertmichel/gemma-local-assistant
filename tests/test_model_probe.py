"""Qualification probes reject truncation/hidden channels and preserve tool strings."""

import io
import json
import unittest
import threading
from unittest.mock import patch

from benchmarks.model_probe import FIXTURE, assess, messages, probe

CASES={case['id']:case for case in json.loads(FIXTURE.read_text())['cases']}


class ModelProbeTest(unittest.TestCase):
    def test_fragmented_tool_call_preserves_quotes_and_id(self):
        expected=CASES['tool-arguments']['expected_tool']
        arguments=json.dumps(expected['arguments'])
        events=[{'choices':[{'delta':{'tool_calls':[{'index':0,'id':'call_fixture',
            'function':{'name':'record_','arguments':arguments[:20]}}]}}]},
            {'choices':[{'delta':{'tool_calls':[{'index':0,'function':{
                'name':'amount','arguments':arguments[20:]}}]},'finish_reason':'tool_calls'}]}]
        stream=io.BytesIO(b''.join(b'data: '+json.dumps(event).encode()+b'\n' for event in events)+b'data: [DONE]\n')
        with patch('benchmarks.model_probe.urlopen',return_value=stream):
            row=probe('http://127.0.0.1:1',CASES['tool-arguments'])
        self.assertTrue(assess(CASES['tool-arguments'],row))
        self.assertEqual(row['tool_calls'][0]['id'],'call_fixture')

    def test_partial_or_hidden_answers_never_pass(self):
        case=CASES['arithmetic']
        row=dict(answer='{"total":391}',tool_calls=[],hidden_reasoning='',finish_reason='stop')
        self.assertTrue(assess(case,row))
        self.assertFalse(assess(case,{**row,'finish_reason':'length'}))
        self.assertFalse(assess(case,{**row,'hidden_reasoning':'internal thought'}))
        self.assertFalse(assess(case,{**row,'answer':'```json\n{"total":391}\n```'}))

    def test_malformed_tool_arguments_fail_without_execution(self):
        row=dict(answer='',tool_calls=[dict(id='call_fixture',name='record_amount',arguments='not JSON')],
                 hidden_reasoning='',finish_reason='tool_calls')
        self.assertFalse(assess(CASES['tool-arguments'],row))

    def test_vision_order_is_explicit_and_fixture_is_not_mutated(self):
        case=CASES['vision-ocr'];before=json.dumps(case)
        self.assertEqual(messages(case)[0]['content'][0]['type'],'text')
        self.assertEqual(messages(case,image_first=True)[0]['content'][0]['type'],'image_url')
        self.assertEqual(json.dumps(case),before)

    def test_expired_deadline_never_starts_an_http_request(self):
        cancelled=threading.Event();cancelled.set()
        with patch('benchmarks.model_probe.urlopen') as ordinary:
            with self.assertRaises(InterruptedError):
                probe('http://127.0.0.1:1',CASES['arithmetic'],cancelled=cancelled)
            ordinary.assert_not_called()
