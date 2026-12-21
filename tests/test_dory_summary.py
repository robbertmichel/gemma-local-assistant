"""Partial trials and strict failures survive privacy-preserving summaries."""

import json
import unittest
from benchmarks.dory_summary import summarize


class DorySummaryTest(unittest.TestCase):
    def test_partial_guard_is_preserved_without_raw_answers_or_reasoning(self):
        resource={'peak_server_rss_bytes':100,'peak_server_charged_bytes':50,
            'host_swap_before':10,'host_swap_peak':30,'guard_stop_reason':'swap guard'}
        row={'id':'fixture','passed':False,'fenced_content_passed':True,'wall_ms':10,
            'native_cpu_seconds':.02,'answer':'PRIVATE_ANSWER','hidden_reasoning':'PRIVATE_THOUGHT',
            'native':{'timings':{'predicted_n':3}}}
        data={'status':'failed','groups':[{'build':'dory','loops':2,'cache_mode':'last_loop',
            'status':'failed','error':'guard fired','rows':[row],'resources':resource},
            {'build':'dory','loops':4,'cache_mode':'per_loop','status':'failed',
             'error':'startup failed','rows':[]}]}
        result=summarize(data);first,second=result['settings']
        self.assertEqual(first['groups_complete'],0)
        self.assertEqual(first['strict_passes'],0)
        self.assertEqual(first['fenced_content_passes'],1)
        self.assertEqual(first['guards'],['swap guard'])
        self.assertEqual(first['max_swap_growth_bytes'],20)
        self.assertIsNone(second['peak_rss_bytes'])
        self.assertEqual(second['failures'],['startup failed'])
        self.assertNotIn('PRIVATE_',json.dumps(result))
        # Older raw runs could mark a group complete just before a late guard.
        data['groups'][0]['status']='complete';del data['groups'][0]['error']
        guarded=summarize(data)['settings'][0]
        self.assertEqual(guarded['groups_complete'],0)
        self.assertEqual(guarded['failures'],['swap guard'])
