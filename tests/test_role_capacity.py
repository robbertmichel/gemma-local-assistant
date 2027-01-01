import os
from pathlib import Path
import tempfile
import unittest
from benchmarks.role_capacity_cases import cases,hidden
from benchmarks.role_capacity_bundle import freeze,load,check
from benchmarks.role_capacity_worker import capacity_probe


class RoleCapacityTests(unittest.TestCase):
    def test_explicit_capacity_preserves_readiness_and_logs_actual_request_budget(self):
        sent=[]
        def probe(*args,**kwargs):
            sent.append(kwargs);return {'answer':'proposal'}
        wrapped=capacity_probe(probe,4096)
        row=wrapped('base',{'id':'fresh'},'model','none',tokens=2048,seconds=600)
        self.assertEqual(sent[-1]['tokens'],4096)
        self.assertEqual(row['declared_output_budget'],4096)
        wrapped('base',{'id':'ready'},'model','none',tokens=256)
        self.assertEqual(sent[-1]['tokens'],256)
        for bad in (True,4096.0,0,8192):
            with self.assertRaises(ValueError):capacity_probe(probe,bad)
        with self.assertRaises(ValueError):wrapped('base',{'id':'fresh'},'model','none',tokens=True)

    def test_fresh_task_ids_and_independent_ordered_vectors(self):
        tasks=cases()
        self.assertEqual([r['id'] for r in tasks],['capacity-intervals-v1','capacity-projection-v1'])
        a=hidden(tasks[1]['id']);b=hidden(tasks[1]['id'])
        a[0]['expected'][0][0][0]='changed'
        self.assertEqual(b,hidden(tasks[1]['id']))
        with self.assertRaises(ValueError):hidden('old-parser-task')

    @unittest.skipUnless(os.environ.get('GEMMA_RUN_CODING_SANDBOX_CHECKS')=='1',
                         'Optional real macOS sandbox check')
    def test_actual_reference_freeze_and_field_order_failure_controls(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'bundle';data=freeze(path)
            self.assertEqual(data,load(path))
            task=data['tasks'][1]
            wrong=task['reference'].replace('result.append([[f, clone(row[f])] for f in fields])',
                'result.append([[f, clone(row[f])] for f in sorted(fields)])')
            result=check(task,wrong,'hidden')
            self.assertFalse(result['passed'])
            self.assertIn('field-and-row-order',[r['id'] for r in result['checks'] if not r['passed']])
            with (path/'cases.json').open('a') as stream:stream.write(' ')
            with self.assertRaises(ValueError):load(path)


if __name__=='__main__':unittest.main()
