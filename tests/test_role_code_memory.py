from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from benchmarks import role_code_memory_worker as worker
from benchmarks.role_capacity_bundle import tasks
from benchmarks.coding_bundle_v2 import digest


class RoleCodeMemoryTests(unittest.TestCase):
    def test_request_matches_prior_first_proposal_without_hidden_answers(self):
        for task in tasks():
            request=worker.first_request(task)
            self.assertEqual(request,dict(id=task['id'],messages=[dict(role='user',content=
                task['contract']+'\nPublic tests:\n'+json.dumps(task['public'],ensure_ascii=False))]))
            self.assertNotIn(task['reference'],request['messages'][0]['content'])
            self.assertNotIn('hidden',request)

    def test_both_answers_are_frozen_and_runtime_closed_before_any_check(self):
        state={'alive':False};calls=[]
        @contextmanager
        def runtime(*_):
            state['alive']=True
            try:yield dict(load_seconds=.1,context=8192,effort='low',pid=123,base='local',model='test',key='',settle=lambda:None)
            finally:state['alive']=False
        def probe(base,case,*args,**kwargs):
            calls.append((case['id'],kwargs))
            return dict(answer='READY' if case['id']=='ready' else 'proposal',finish_reason='stop',tool_calls=[],wall_seconds=.1)
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);output=root/'output';config=root/'config.json'
            config.write_text(json.dumps(dict(variant='mistral',bundle='unused',additional_sources={n:digest(Path(n)) for n in
                ('benchmarks/role_memory_worker.py','benchmarks/role_code_memory_worker.py')})))
            def check(*args):
                self.assertFalse(state['alive'])
                self.assertEqual(len(list(output.glob('proposal-*.json'))),2)
                return dict(passed=True,status='complete')
            bundle=dict(tasks=tasks(),manifest=dict(sources={'test':'hash'},files={'test':'hash'}))
            with patch.object(worker,'load',return_value=bundle),patch.object(worker,'running',runtime), \
                    patch.object(worker.role_probe,'probe',side_effect=probe),patch.object(worker,'cpu_tree',return_value={'cpu_seconds':0}), \
                    patch.object(worker,'check',side_effect=check):
                worker.run(config,output)
            result=json.loads((output/'result.json').read_text())
        self.assertEqual(len(calls),3)
        self.assertEqual(calls[0][1]['tokens'],256)
        self.assertTrue(all(c[1]['tokens']==4096 and c[1]['seconds']==600 for c in calls[1:]))
        self.assertEqual(result['attempt_limit'],1)
        self.assertFalse(result['feedback'])
        self.assertTrue(all(c['correct'] for c in result['cases']))


if __name__=='__main__':unittest.main()
