import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from benchmarks.role_code_worker import solve, format_for
from benchmarks.role_code_bundle import cases
from benchmarks.role_sdk_payload import payload


class RoleCodeWorkerTests(unittest.TestCase):
    def test_repairs_only_public_failures_with_three_proposal_ceiling(self):
        task=cases()[0];sent=[]
        def generate(case,**budgets):
            sent.append(json.loads(json.dumps(case)))
            return dict(answer='def parse_eur(text):\n    return 17',finish_reason='stop',
                        tool_calls=[],reasoning_characters=0,wall_seconds=1)
        with tempfile.TemporaryDirectory() as temporary, patch('benchmarks.role_code_worker.check',
                return_value=dict(passed=False,status='complete',checks=[dict(id='public-only',passed=False)])) as check:
            record=solve(task,generate,Path(temporary)/'task')
        self.assertEqual(len(record['attempts']),3)
        self.assertFalse(record['public_pass'])
        self.assertEqual(record['hidden'],dict(status='unscored'))
        self.assertEqual(len(sent),3)
        self.assertEqual(len(sent[-1]['messages']),5)
        for args in check.call_args_list:
            self.assertEqual(len(args.args),2)
        self.assertNotIn('90071992547409.93',json.dumps(sent))

    def test_incomplete_answer_not_executed_or_retried(self):
        def generate(*args,**kwargs):
            return dict(answer='partial',finish_reason='length',tool_calls=[],wall_seconds=1)
        with tempfile.TemporaryDirectory() as temporary, patch('benchmarks.role_code_worker.check') as check:
            record=solve(cases()[0],generate,Path(temporary)/'task')
        check.assert_not_called()
        self.assertEqual(len(record['attempts']),1)
        self.assertEqual(record['stop_reason'],'incomplete_response')

    def test_repository_schema_contains_source_strings_not_answers_and_sdk_accepts_it(self):
        task=cases()[-1];fmt=format_for(task)
        body=payload(dict(messages=[dict(role='user',content='Return files')],**fmt),
                     'configured-model','none',2048)
        raw=json.dumps(fmt)
        self.assertNotIn('const',raw)
        self.assertNotIn('def normalize_rows',raw)
        self.assertIn('response_format',json.loads(body))
        self.assertEqual(format_for(cases()[0]),{})


if __name__=='__main__':
    unittest.main()
