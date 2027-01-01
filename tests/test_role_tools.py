import copy
import json
from pathlib import Path
import tempfile
import unittest
from benchmarks.role_tool_cases import fixtures, call_matches, structured
from benchmarks.role_prose_cases import fixtures as prose
from benchmarks.role_tool_bundle import freeze, load
from benchmarks.role_tool_worker import exercise


class RoleToolTests(unittest.TestCase):
    def test_strict_final_adapter_rejects_bad_json_and_accepts_one_whole_fence(self):
        self.assertEqual(structured('```json\n{"n":17}\n```'),{'n':17})
        for raw in ('{"n":1,"n":2}','{"n":NaN}','[]','text\n```json\n{"n":17}\n```'):
            with self.assertRaises((ValueError,TypeError)):
                structured(raw)

    def test_call_requires_one_complete_exact_read_only_proposal(self):
        case=fixtures()[0]
        row=dict(finish_reason='tool_calls',tool_calls=[dict(id='live-1',name='read_record',arguments='{"record_id":"invoice-17"}')])
        self.assertTrue(call_matches(row,case['expected_call']))
        for calls in ([],row['tool_calls']*2,[dict(id='x',name='write_record',arguments='{}')],
                      [dict(id='x',name='read_record',arguments='{"record_id":"invoice-17","extra":1}')]):
            self.assertFalse(call_matches(dict(row,tool_calls=calls),case['expected_call']))

    def test_actual_proposal_id_is_preserved_in_synthetic_receipt_history(self):
        case=fixtures()[0];sent=[]
        def generate(request):
            sent.append(copy.deepcopy(request))
            if len(sent)==1:
                return dict(answer='',finish_reason='tool_calls',tool_calls=[dict(id='live-id-77',name='read_record',
                    arguments=json.dumps(case['expected_call']['arguments']))])
            return dict(answer='{"id":"invoice-17","cents":2400}',finish_reason='stop',tool_calls=[])
        with tempfile.TemporaryDirectory() as temporary:
            out=exercise(case,generate,Path(temporary))
        self.assertTrue(out['synthetic_tool_executed'])
        self.assertEqual(sent[1]['messages'][-1]['tool_call_id'],'live-id-77')
        self.assertEqual(sent[1]['messages'][-2]['tool_calls'][0]['id'],'live-id-77')
        self.assertEqual(json.loads(sent[1]['messages'][-1]['content']),case['receipt'])
        self.assertNotIn('expected_json',json.dumps(sent))

    def test_bad_tool_call_never_dispatches_or_gets_a_fake_receipt(self):
        calls=[]
        def generate(request):
            calls.append(request)
            return dict(answer='Done',finish_reason='stop',tool_calls=[])
        with tempfile.TemporaryDirectory() as temporary:
            out=exercise(fixtures()[0],generate,Path(temporary))
        self.assertFalse(out['synthetic_tool_executed'])
        self.assertEqual(len(calls),1)

    def test_fixture_tool_schemas_are_independent_across_cases_and_calls(self):
        rows=fixtures();fresh=fixtures()
        rows[0]['tools'][0]['function']['name']='changed'
        self.assertEqual(rows[1]['tools'][0]['function']['name'],'read_record')
        self.assertEqual(fresh,fixtures())

    def test_freeze_validates_actual_sdk_histories_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'bundle';data=freeze(path)
            self.assertEqual(len(data['cases']),13)
            self.assertEqual(load(path),data)
            with (path/'cases.json').open('a') as stream:
                stream.write(' ')
            with self.assertRaises(ValueError):
                load(path)
        self.assertTrue(all(len(c['host_rubric'])==2 for c in prose()))


if __name__=='__main__':
    unittest.main()
