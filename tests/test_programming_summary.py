"""Coding reports preserve incomplete results without publishing private content."""

import json
import unittest

from benchmarks.programming_summary import summarize


class ProgrammingSummaryTest(unittest.TestCase):
    def test_incomplete_is_distinct_from_completed_wrong_and_secrets_are_dropped(self):
        rows=[{'id':'timeout','wall_ms':600000,'answer':'PRIVATE_CODE',
               'hidden_reasoning':'PRIVATE_THOUGHTS','evaluation':{'status':'response_deadline','passed':False}},
              {'id':'wrong','wall_ms':1000,'evaluation':{'status':'complete','passed':False,'checks':[False]}},
              {'id':'good','wall_ms':1000,'evaluation':{'status':'complete','passed':True,'checks':[True]}}]
        source={'status':'complete','installed_model':'synthetic.gguf',
                'coding_fixture_sha256':'synthetic','response_budgets_seconds':{'small':600,'larger':600},
                'max_output_tokens':6144,'groups':[{'variant':'bf16','context':8192,
                'cache_mode':'last_loop','thinking':True,'status':'complete','rows':rows,
                'resources':{'log':'PRIVATE_PATH','guard_stop_reason':'PRIVATE_ERROR'},
                'recovery':{'answer':'READY'}}]}
        result=summarize(source);group=result['groups'][0]
        self.assertEqual(group['passed_cases'],1);self.assertEqual(group['completed_cases'],2)
        self.assertEqual(group['rows'][0]['evaluation_status'],'response_deadline')
        self.assertTrue(group['guard_triggered']);self.assertTrue(group['recovery_ready'])
        self.assertEqual(result['max_output_tokens'],6144)
        self.assertNotIn('PRIVATE_',json.dumps(result))
