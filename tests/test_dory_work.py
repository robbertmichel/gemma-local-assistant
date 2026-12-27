"""Current-model identity, exact budgets, and safe restoration boundaries."""

from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import dory_work


class DoryWorkTests(unittest.TestCase):
    def test_selected_model_and_independent_requests(self):
        a = dory_work.request('Review code', 600)
        b = dory_work.request('Review code', 600)
        self.assertEqual(a, b)
        a['prompt'] = 'changed'
        self.assertEqual(b['prompt'], 'Review code')
        self.assertIs(b['thinking'], False)
        self.assertEqual(b['max_tokens'], 2048)
        self.assertEqual(json.loads(dory_work.POLICY.read_text())['selected'], 'dory2')

    def test_prompt_utf8_and_exact_budget_boundaries(self):
        dory_work.request('é'*5000, 1)
        for value in (None, '', '  ', 1, 'é'*5001):
            with self.assertRaises(ValueError):
                dory_work.request(value, 600)
        for value in (False, True, 0, 601, 1.0, '600'):
            with self.assertRaises(ValueError):
                dory_work.request('code', value)

    def test_policy_corruption_does_not_silently_change_model(self):
        original = json.loads(dory_work.POLICY.read_text())
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'policy.json'
            for key, value in (('selected', 'dory1'), ('version', True), ('thinking', 0),
                               ('loops', 4.0), ('validation_required', False), ('extra', 1),
                               ('known_limits', []), ('evidence', None)):
                changed = dict(original, **{key: value})
                path.write_text(json.dumps(changed))
                with patch.object(dory_work, 'POLICY', path), self.assertRaises(ValueError):
                    dory_work.request('code', 600)
            path.write_text('{"selected":"dory1","selected":"dory2"}')
            with patch.object(dory_work, 'POLICY', path), self.assertRaises(ValueError):
                dory_work.request('code', 600)

    def test_unknown_cleanup_prevents_overlapping_restore(self):
        with tempfile.TemporaryDirectory() as temporary:
            child = Mock()
            child.wait.return_value = 1
            with patch.object(dory_work, 'ROOT', Path(temporary)), \
                 patch.object(dory_work.platform, 'machine', return_value='arm64'), \
                 patch.object(dory_work.gemma, 'CPU_ONLY', False), \
                 patch.object(dory_work.subprocess, 'check_output', return_value=str(24*1024**3)), \
                 patch.object(dory_work.subprocess, 'Popen', return_value=child), \
                 patch.object(dory_work, 'stop_child'), \
                 patch.object(dory_work, 'protected', return_value={}), \
                 patch.object(dory_work.gemma, 'exclusive_model_runtime', return_value=nullcontext()), \
                 patch.object(dory_work.gemma, '_managed_pid', side_effect=lambda **k: None if k.get('vision') else 42), \
                 patch.object(dory_work.gemma, '_healthy', return_value=True), \
                 patch.object(dory_work.gemma, 'stop_server'), \
                 patch.object(dory_work, 'restore') as restore:
                directory = dory_work.run('code', 1)
                result = json.loads((directory/'controller.json').read_text())
            self.assertTrue(result['cleanup_uncertain'])
            self.assertEqual(result['status'], 'failed')
            self.assertFalse(result['restored_original_state'])
            restore.assert_not_called()
