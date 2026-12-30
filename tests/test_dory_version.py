"""Fresh reference contracts and version/runtime configuration boundaries."""

import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import dory_version_cases as cases
from benchmarks.coding_eval_v2 import check, equal
from benchmarks.dory_version_trial import configuration, ORDER, block


class DoryVersionTests(unittest.TestCase):
    def test_references_public_and_disjoint_heldout(self):
        for case in cases.fixtures():
            public = {t['id'] for t in case['tests']}
            hidden = cases.heldout()[case['id']]
            self.assertFalse(public & {t['id'] for t in hidden})
            for test in case['tests']+hidden:
                with self.subTest(case=case['id'], test=test['id']):
                    result = check(getattr(cases, case['function']), test)
                    self.assertTrue(result['passed'], result)

    def test_fixture_calls_independent(self):
        original = cases.fixtures()
        modified = cases.fixtures()
        modified[0]['tests'][0]['args'][0].append('changed')
        self.assertTrue(equal(original, cases.fixtures()))
        hidden = cases.heldout()
        modified = cases.heldout()
        modified['runs'][0]['args'].append('changed')
        self.assertTrue(equal(hidden, cases.heldout()))

    def test_exact_int_and_nonmutation(self):
        for value in (True, False, 0.0, -1, None):
            with self.assertRaises(ValueError):
                cases.summarize_runs([{'id': 'a', 'ms': value}])
        rows = [{'name': 'z', 'status': 'ready'}, {'name': 'a', 'status': 'offline'}]
        saved = copy.deepcopy(rows)
        result = cases.connection_rows(rows)
        result[0]['status'] = 'busy'
        self.assertEqual(rows, saved)

    def test_text_count_and_category_balance(self):
        rows = cases.text_cases()
        self.assertEqual(len(rows), 30)
        self.assertEqual(len({r['id'] for r in rows}), 30)
        groups = {r['category'] for r in rows}
        self.assertEqual(len(groups), 6)
        for group in groups:
            self.assertEqual(sum(r['category'] == group for r in rows), 5)
        self.assertTrue(all(type(r['expected']) is str and r['expected'] for r in rows))

    def test_counterbalance_and_commands(self):
        self.assertEqual(ORDER, ('dory1', 'dory2', 'dory2', 'dory1'))
        for version in ('dory1', 'dory2'):
            asset, checksum, cmd = configuration(version)
            self.assertEqual(len(checksum), 64)
            self.assertEqual(cmd[cmd.index('--model')+1], str(asset))
            self.assertEqual(cmd[cmd.index('--reasoning')+1], 'off')
            self.assertEqual(cmd[cmd.index('--ctx-size')+1], '4096')
            override = cmd[cmd.index('--override-kv')+1]
            prefix = 'dory' if version == 'dory1' else 'dory2'
            self.assertEqual(override, f'{prefix}.num_loops=int:4,{prefix}.recurrent_kv_cache_mode=str:last_loop')
            if version == 'dory2':
                self.assertEqual(cmd.count('--cors-origins'), 1)
                self.assertEqual(cmd[cmd.index('--cors-origins')+1], 'localhost')
        for version in ('', 'dory3', None, True):
            with self.assertRaises(ValueError):
                configuration(version)

    def test_invalid_block_no_files_or_load(self):
        for index in (True, False, -1, 4, 1.0, None):
            with self.assertRaises(ValueError):
                block('/missing', '/missing', index)

    def test_plan_roundtrip_keeps_exact_types_for_continuation(self):
        from benchmarks.dory_version_control import plan
        with tempfile.TemporaryDirectory() as temporary:
            asset = Path(temporary)/'asset'
            asset.write_bytes(b'fake')
            with patch('benchmarks.dory_version_control.configuration', return_value=(asset, 'hash', ['binary'])), \
                 patch('benchmarks.dory_version_control.digest', return_value='hash'), \
                 patch('benchmarks.dory_version_control.platform.platform', return_value='test-host'), \
                 patch('benchmarks.dory_version_control.subprocess.check_output', return_value='24000000000'):
                value = plan(Path(temporary))
            self.assertTrue(equal(value, json.loads(json.dumps(value))))
