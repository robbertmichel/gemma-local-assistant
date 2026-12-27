"""Restore the owned backend, never infer model identity from health alone."""

from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

import helper_host
import overnight_coding
from inference_backends import selection
from model_profiles import PROFILES


class HelperBackendRestoreTests(unittest.TestCase):
    def test_explicit_backend_selection_is_local_and_exact(self):
        names = ('PROFILE', 'TARGET', 'DRAFT', 'MMPROJ')
        before = {name: getattr(helper_host.gemma, name) for name in names}
        with patch.multiple(helper_host.gemma, **before), \
             patch('model_profiles.active_profile', return_value=PROFILES['medium']), \
             patch.object(selection, 'target', return_value=Path('/synthetic/gemma-4-12B-it-gpu.litertlm')), \
             patch.object(selection, 'cpu_only', return_value=False):
            helper_host.select_backend(None)
            self.assertEqual({name: getattr(helper_host.gemma, name) for name in names}, before)
            for value in (False, 1, '', 'other'):
                with self.assertRaises(ValueError):
                    helper_host.select_backend(value)
            helper_host.select_backend('litert')
            self.assertEqual(helper_host.gemma.TARGET, selection.target())
            self.assertIsNone(helper_host.gemma.DRAFT)
            helper_host.select_backend('llama')
            self.assertEqual(helper_host.gemma.TARGET, PROFILES['medium'].target)
        self.assertEqual({name: getattr(helper_host.gemma, name) for name in names}, before)

    def test_cpu_conflict_fails_before_starting_any_model(self):
        with patch.object(selection, 'cpu_only', return_value=True), \
             patch.object(helper_host.gemma, 'ensure_server') as start:
            with self.assertRaises(ValueError):
                helper_host.main('litert')
            start.assert_not_called()

    def test_inactive_and_invalid_states_never_start_a_replacement(self):
        with patch.object(overnight_coding.subprocess, 'Popen') as start:
            self.assertTrue(overnight_coding.restore(Mock(), False, Path('/unused'), backend='litert'))
            for value in (False, 1, '', 'other'):
                with self.assertRaises(ValueError):
                    overnight_coding.restore(Mock(), True, Path('/unused'), backend=value)
            start.assert_not_called()

    def test_sdk_restore_checks_exact_owned_target(self):
        target = Path('/synthetic/model.litertlm')
        gemma = Mock()
        gemma._healthy.return_value = True
        gemma._managed_pid.return_value = 42
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(selection, 'profile', return_value=SimpleNamespace(target=target)), \
             patch.object(overnight_coding.subprocess, 'Popen') as start:
            self.assertTrue(overnight_coding.restore(gemma, True, Path(temporary), backend='litert'))
            self.assertEqual(start.call_args.args[0][-2:], ['--backend', 'litert'])
            gemma._managed_pid.assert_called_once_with(target, vision=False)

    def test_healthy_wrong_backend_is_not_restored(self):
        gemma = Mock()
        gemma._healthy.return_value = True
        gemma._managed_pid.return_value = None
        target = Path('/synthetic/model.litertlm')
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(selection, 'profile', return_value=SimpleNamespace(target=target)), \
             patch.object(overnight_coding.subprocess, 'Popen'), \
             patch.object(overnight_coding.time, 'monotonic', side_effect=[0, 0, 181]), \
             patch.object(overnight_coding.time, 'sleep'):
            self.assertFalse(overnight_coding.restore(gemma, True, Path(temporary), backend='litert'))
