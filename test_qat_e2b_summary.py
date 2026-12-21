"""Partial memory failures and content diagnostics must stay distinct from passes."""

import unittest

from benchmarks.qat_e2b_summary import summarize


class E2bSummaryTest(unittest.TestCase):
    def test_guard_before_load_and_fenced_json_remain_visible(self):
        resource={'peak_server_rss_bytes':100,'peak_server_charged_bytes':50,
                  'host_swap_before':0,'host_swap_peak':0,'guard_stop_reason':None}
        row={'id':'arithmetic','answer':'```json\n{"total":391}\n```',
             'finish_reason':'stop','hidden_reasoning':'','tool_calls':[],
             'passed':False,'wall_ms':1000,'first_content_or_tool_ms':200,
             'native_cpu_seconds':.5,'native':{'timings':{'predicted_n':12}}}
        groups=[{'build':'installed','trial':0,'status':'complete','rows':[row],'resources':resource},
                {'build':'qat','trial':0,'status':'failed','rows':[],
                 'resources':dict(resource,host_swap_peak=300*1024**2,guard_stop_reason='swap guard'),
                 'error':{'type':'RuntimeError','message':'swap guard'}}]
        result=summarize({'status':'failed','groups':groups})
        self.assertEqual(result['status'],'failed')
        baseline=result['stacks']['installed']
        self.assertEqual(baseline['strict_passes'],0)
        self.assertEqual(baseline['fenced_content_passes'],1)
        self.assertEqual(baseline['cases']['arithmetic']['median_native_cpu_seconds'],.5)
        candidate=result['stacks']['qat']
        self.assertEqual(candidate['groups_complete'],0)
        self.assertIsNone(candidate['median_load_ms'])
        self.assertEqual(candidate['guards'],['swap guard'])
        self.assertEqual(candidate['max_host_swap_growth_bytes'],300*1024**2)
