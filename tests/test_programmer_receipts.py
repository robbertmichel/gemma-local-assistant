"""Corrupt receipts cannot expose model output as a successfully restored job."""

import copy
import unittest
from programmer_config import pinned
from programmer_receipts import receipt


def example(identifier='a'*32):
    return dict(job_id=identifier, status='unverified_proposal', cleanup_confirmed=True,
        original_state_restored=True, validation_required=True, private_settings_preserved=True,
        elapsed_seconds=17.5, original_backend='litert', load_seconds=5.4,
        model=pinned()['weights']['repository']+':UD-Q4_K_M', backend='splash', proposal='code',
        generation_seconds=6.1, input_tokens=143, context=16384, metal_budget_bytes=9*1024**3,
        thinking=False, code_applied=False, tests_executed=False, trust='Validate with host tests.',
        resources=dict(peak_tree_rss_bytes=100, peak_tree_charged_bytes=200,
            sampled_tree_cpu_seconds=1., host_swap_before=0, host_swap_peak=0,
            host_swap_after=0, guard_stop_reason=None))


class ProgrammerReceiptsTest(unittest.TestCase):
    def test_declared_thinking_receipt_and_legacy_off_receipt_both_validate(self):
        legacy=example();self.assertEqual(receipt(legacy,'a'*32),legacy)
        row=dict(legacy,thinking=True,reasoning_effort='low',reasoning_characters=128)
        before=copy.deepcopy(row)
        self.assertEqual(receipt(row,'a'*32),before);self.assertEqual(row,before)
        for key,value in [('reasoning_effort',None),('reasoning_effort',True),
                ('reasoning_effort','high'),('reasoning_effort','none'),
                ('reasoning_characters',True),('reasoning_characters',-1),('reasoning_characters',2**64)]:
            bad=dict(row);bad[key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):receipt(bad,'a'*32)
        for field in ('reasoning_effort','reasoning_characters'):
            bad=dict(row);del bad[field]
            with self.assertRaises(ValueError):receipt(bad,'a'*32)
        with self.assertRaises(ValueError):receipt(dict(legacy,reasoning_characters=1),'a'*32)

    def test_complete_receipt_is_valid_and_is_not_mutated(self):
        row=example(); before=copy.deepcopy(row)
        self.assertEqual(receipt(row,'a'*32),before)
        self.assertEqual(row,before)

    def test_bad_types_missing_unknown_fields_guards_and_flags_withhold_proposal(self):
        for key,value in [('extra',1),('job_id','b'*32),('cleanup_confirmed',1),
                          ('private_settings_preserved',False),('original_state_restored',False),
                          ('context',16384.),('thinking',0),('tests_executed',True),
                          ('metal_budget_bytes',True),('elapsed_seconds',float('nan')),
                          ('elapsed_seconds',10**1000),('model','other'),('trust',{}),
                          ('input_tokens',True),('proposal','€'*12000),('proposal',' ')]:
            row=example(); row[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                receipt(row,'a'*32)
        for key in example():
            if key=='original_backend':continue  # Not needed to prove an originally inactive state.
            row=example();del row[key]
            with self.subTest(missing=key),self.assertRaises(ValueError):
                receipt(row,'a'*32)
        for key,value in [('guard_stop_reason','swap'),('host_swap_peak',256*1024**2+1),
                          ('host_swap_after',256*1024**2+1),('peak_tree_rss_bytes',True),
                          ('peak_tree_rss_bytes',0.5),('host_swap_before',0.),
                          ('peak_tree_charged_bytes',200.),
                          ('sampled_tree_cpu_seconds',float('inf')),('unknown',1)]:
            row=example(); row['resources'][key]=value
            with self.subTest(resource=key),self.assertRaises(ValueError):
                receipt(row,'a'*32)

    def test_failed_or_cancelled_job_cannot_return_a_proposal(self):
        for status in ('cancelled','failed'):
            row=example();row['status']=status
            with self.assertRaises(ValueError):receipt(row,'a'*32)
            del row['proposal'];self.assertEqual(receipt(row,'a'*32)['status'],status)

    def test_integer_metrics_remain_exact_in_failed_receipts(self):
        for key in ('input_tokens','context','metal_budget_bytes'):
            row=example();row['status']='failed';del row['proposal'];row[key]=float(row[key])
            with self.subTest(key=key),self.assertRaises(ValueError):
                receipt(row,'a'*32)
