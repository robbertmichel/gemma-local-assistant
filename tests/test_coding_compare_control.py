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
