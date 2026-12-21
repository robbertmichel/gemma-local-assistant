"""Benchmark adapters preserve permission gates, query output and clarification."""

import unittest
from unittest.mock import patch

from benchmarks.decision_baseline import route


class DecisionBoundaryTest(unittest.TestCase):
    def test_browsing_off_never_invokes_router(self):
        with patch('benchmarks.decision_baseline.browse_decision',side_effect=AssertionError('permission bypass')):
            row=route({'prompt':'Look up the weather','allow_web':False})
        self.assertTrue(row['skipped'])
        self.assertIsNone(row['query'])

    def test_followup_history_and_standalone_query_survive(self):
        history=[{'role':'assistant','content':'Look up Firefox?'}]
        with patch('benchmarks.decision_baseline.browse_decision',return_value=('WEB','Firefox release')) as call:
            row=route({'prompt':'Yes please','history':history})
        call.assert_called_once_with('Yes please',history)
        self.assertEqual(row,{'prediction':'WEB','query':'Firefox release'})

    def test_clarification_and_local_are_distinct(self):
        with patch('benchmarks.decision_baseline.browse_decision',side_effect=ValueError('Which item?')):
            self.assertEqual(route({'prompt':'Look it up'})['prediction'],'ABSTAIN')
        with patch('benchmarks.decision_baseline.browse_decision',return_value=None):
            self.assertEqual(route({'prompt':'Explain a loop'})['prediction'],'LOCAL')
