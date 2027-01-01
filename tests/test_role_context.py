import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,MagicMock,patch
from benchmarks.role_context_bundle import freeze,load
from benchmarks.role_context_worker import tokens,stop_once
from benchmarks.role_context_cases import cases


class RoleContextTests(unittest.TestCase):
    def test_long_private_fixture_is_frozen_and_not_trimmed_to_tool_argument_cap(self):
        rows=cases();sizes=[len(c['messages'][-1]['content']) for c in rows]
        self.assertEqual(sizes,sorted(sizes))
        self.assertGreater(sizes[-1],50000)
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'bundle';data=freeze(path)
            self.assertEqual(data,load(path))
            with (path/'cases.json').open('a') as stream:stream.write(' ')
            with self.assertRaises(ValueError):load(path)

    def test_tokenizer_requires_exact_integer_ids_and_retains_full_source(self):
        response=MagicMock();response.__enter__.return_value=response
        runtime=dict(base='http://127.0.0.1:12345',key='')
        with patch('benchmarks.role_context_worker.urlopen',return_value=response) as opener:
            response.read.return_value=b'{"tokens":[1,2,3]}'
            self.assertEqual(tokens(runtime,cases()[-1]),3)
            body=json.loads(opener.call_args.args[0].data)
            self.assertIn(cases()[-1]['messages'][-1]['content'],body['content'])
            response.read.return_value=b'{"tokens":[1,true]}'
            with self.assertRaises(ValueError):tokens(runtime,cases()[0])

    def test_delayed_stop_is_retained_as_failure_even_if_recovery_succeeds(self):
        runtime=dict(base='http://127.0.0.1:12345',model='synthetic',key='',effort='none',context=4096,
            busy=Mock(side_effect=[True,False,False]),settle=Mock(side_effect=[RuntimeError('15-second settlement failed'),None]))
        def probe(base,case,model,effort,**kwargs):
            if case['id'].startswith('stop-'):
                self.assertTrue(kwargs['cancel'].wait(2))
                return dict(answer='',finish_reason=None,error_type='InterruptedError',wall_seconds=.4)
            return dict(answer='READY',finish_reason='stop',tool_calls=[],wall_seconds=.1)
        with tempfile.TemporaryDirectory() as name,patch('benchmarks.role_context_worker.role_probe.probe',side_effect=probe):
            result=stop_once(runtime,0,Path(name))
            self.assertTrue((Path(name)/'stop-0-response.json').exists())
            self.assertTrue((Path(name)/'stop-0.json').exists())
        self.assertFalse(result['passed'])
        self.assertFalse(result['settled_within_15_seconds'])
        self.assertEqual(result['recovery']['answer'],'READY')


if __name__=='__main__':unittest.main()
