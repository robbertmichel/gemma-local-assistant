"""Focused comparison ordering, interruption and restoration ownership."""

from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from benchmarks import coding_compare_control as control


class CodingControlTest(unittest.TestCase):
    def exercise(self, behaviour, *, vision=False):
        events = []
        @contextmanager
        def lease(**kwargs):
            events.append('lease-enter')
            try:
                yield
            finally:
                events.append('lease-exit')
        def restore(*args):
            self.assertEqual(events, ['lease-enter', 'lease-exit'])
            events.append('restore')
            return True
        previous = __import__('os').umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as temporary, \
                 patch.object(control, 'ROOT', Path(temporary)), \
                 patch.object(control, 'plan', return_value={'version': 2}), \
                 patch.object(control, 'protected', return_value={'config': 'same'}), \
                 patch.object(control.gemma, 'exclusive_model_runtime', lease), \
                 patch.object(control.gemma, '_managed_pid', side_effect=lambda **kw: 123 if vision or not kw.get('vision') else None), \
                 patch.object(control.gemma, '_healthy', return_value=True), \
                 patch.object(control.gemma, 'stop_server') as stop, \
                 patch.object(control, 'blocks', side_effect=behaviour) as blocks, \
                 patch.object(control, 'restore', side_effect=restore) as restored, \
                 patch.object(control.subprocess, 'Popen', return_value=MagicMock()), \
                 patch('builtins.print'):
                directory = control.run('unused-frozen-bundle')
                record = json.loads((directory/'controller.json').read_text())
                return record, stop.call_count, restored.call_count, blocks.call_count
        finally:
            __import__('os').umask(previous)

    def test_normal_completion_restores_only_after_exclusive_lease_exits(self):
        result, stopped, restored, blocks = self.exercise(None)
        self.assertEqual(result['status'], 'complete')
        self.assertTrue(result['private_settings_preserved'])
        self.assertEqual((stopped, restored, blocks), (1, 1, 1))

    def test_interrupt_stops_trial_and_restores_original_state(self):
        result, _, restored, _ = self.exercise(KeyboardInterrupt)
        self.assertEqual(result['status'], 'interrupted')
        self.assertTrue(result['restored_original_state'])
        self.assertEqual(restored, 1)

    def test_unknown_cleanup_refuses_to_overlap_another_resident_model(self):
        def uncertain(bundle, directory, approved, record):
            record['cleanup_uncertain'] = True
            raise RuntimeError('No cleanup receipt')
        result, _, restored, _ = self.exercise(uncertain)
        self.assertEqual(result['status'], 'failed')
        self.assertFalse(result['restored_original_state'])
        self.assertEqual(restored, 0)

    def test_vision_mode_is_left_running_without_starting_experiment(self):
        result, stopped, restored, blocks = self.exercise(None, vision=True)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual((stopped, restored, blocks), (0, 0, 0))

    def test_declared_counterbalance_and_equal_task_budgets_are_stable(self):
        self.assertEqual(control.ORDER, ('installed', 'litert', 'litert', 'installed'))
        self.assertLessEqual(control.BLOCK_SECONDS+30, 3600)

    def test_receipt_presence_without_cleanup_confirmation_is_not_enough(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory/'observer-0.json').write_text(json.dumps({'cleanup_confirmed': False}))
            process = MagicMock(); process.wait.return_value = 0
            record = {'cleanup_uncertain': False, 'blocks': []}
            with (patch.object(control, 'load', return_value={}),
                  patch.object(control.subprocess, 'Popen', return_value=process),
                  patch.object(control, 'stop_child')):
                with self.assertRaisesRegex(RuntimeError, 'cleanup'):
                    control.blocks('unused-bundle', directory, {'code_hashes': {}}, record)
            self.assertTrue(record['cleanup_uncertain'])

    def prior_fixture(self, root):
        from benchmarks.coding_generation_v2 import SAMPLING
        prior = root/'.native-runtime/coding-v2/prior'
        (prior/'block-0').mkdir(parents=True)
        approved = dict(context=16384, thinking=False, native_model='native', native_sha256='native-sha',
            sdk_model='sdk', sdk_sha256='sdk-sha', sdk_packages={}, fixture_hashes={}, tasks_per_block=2,
            order=list(control.ORDER), code_hashes={'benchmarks/coding_generation_v2.py': 'same',
                                                   'benchmarks/litert_guard.py': 'new'})
        old = json.loads(json.dumps(approved)); old['code_hashes']['benchmarks/litert_guard.py'] = 'old'
        data = dict(status='complete', variant='installed', context=16384, thinking=False,
            max_tokens=3072, case_budget_seconds=300, response_seconds=120, attempts=3,
            sampling=SAMPLING, weight_sha256='native-sha',
            runtime_command=['server', '--port', '1', '--metrics', '--slots'],
            cases=[{'id': 'case', 'arm': arm} for arm in ('implementation', 'seeded_repair')])
        for name, value in (('plan.json', old), ('block-0/result.json', data),
                ('observer-0.json', {'exitcode': 0, 'stop_reason': None}),
                ('recovery-v1.json', {'restored': True, 'normal_ready': True, 'native_model': 'native',
                                     'experiment_processes_absent_before_restore': True})):
            (prior/name).write_text(json.dumps(value))
        return prior, approved

    def test_continuation_preserves_reference_and_refuses_fixture_or_proposal_reset(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve(); prior, approved = self.prior_fixture(root)
            original = (prior/'block-0/result.json').read_bytes()
            with (patch.object(control, 'ROOT', root),
                  patch.object(control, 'load', return_value={'public': [{'id': 'case'}]}),
                  patch.object(control.gemma, '_server_command', return_value=['server', '--port', '18082'])):
                self.assertEqual(control.validate_continuation(prior, 'bundle', approved)[0], prior)
                bad = dict(approved, fixture_hashes={'changed': 'yes'})
                with self.assertRaisesRegex(ValueError, 'invariants'):
                    control.validate_continuation(prior, 'bundle', bad)
                attempted = prior/'block-1/config-implementation'; attempted.mkdir(parents=True)
                (attempted/'attempt-1.json').write_text('{}')
                with self.assertRaisesRegex(ValueError, 'reset'):
                    control.validate_continuation(prior, 'bundle', approved)
            self.assertEqual((prior/'block-0/result.json').read_bytes(), original)

    def test_continuation_rejects_generation_changes_and_float_budgets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve(); prior, approved = self.prior_fixture(root)
            with (patch.object(control, 'ROOT', root),
                  patch.object(control, 'load', return_value={'public': [{'id': 'case'}]}),
                  patch.object(control.gemma, '_server_command', return_value=['server', '--port', '18082'])):
                bad = json.loads(json.dumps(approved)); bad['code_hashes']['benchmarks/coding_generation_v2.py'] = 'changed'
                with self.assertRaisesRegex(ValueError, 'implementation'):
                    control.validate_continuation(prior, 'bundle', bad)
                path = prior/'block-0/result.json'; data = json.loads(path.read_text()); data['context'] = 16384.0
                path.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, 'budgets'):
                    control.validate_continuation(prior, 'bundle', approved)
