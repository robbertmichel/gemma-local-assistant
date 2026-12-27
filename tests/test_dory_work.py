"""Current-model identity, exact budgets, and safe restoration boundaries."""

from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import dory_work


class DoryWorkTests(unittest.TestCase):
    def test_owned_sdk_is_released_and_restored_as_sdk(self):
        with tempfile.TemporaryDirectory() as temporary:
            cafe, child = Mock(), Mock()
            def launch(command, **kwargs):
                if command[0] == '/usr/bin/caffeinate':
                    return cafe
                prefix = Path(command[command.index('--prefix')+1])
                def wait(**kwargs):
                    prefix.with_suffix('.json').write_text(json.dumps(dict(
                        cleanup_confirmed=True, exitcode=0, stop_reason=None)))
                    (prefix.parent/'proposal.json').write_text(json.dumps(dict(status='unverified_proposal')))
                    return 0
                child.wait.side_effect = wait
                return child
            with patch.object(dory_work, 'ROOT', Path(temporary)), \
                 patch.object(dory_work.platform, 'machine', return_value='arm64'), \
                 patch.object(dory_work.gemma, 'CPU_ONLY', False), \
                 patch.object(dory_work.subprocess, 'check_output', return_value=str(24*1024**3)), \
                 patch.object(dory_work.subprocess, 'Popen', side_effect=launch), \
                 patch.object(dory_work, 'stop_child') as stop, \
                 patch.object(dory_work, 'protected', return_value={}), \
                 patch.object(dory_work.gemma, 'exclusive_model_runtime', return_value=nullcontext()), \
                 patch.object(dory_work.gemma, '_managed_pid', return_value=None), \
                 patch.object(dory_work.gemma, '_healthy', return_value=True), \
                 patch('inference_backends.routing.resident', return_value=dict(backend='litert')), \
                 patch.object(dory_work.gemma, 'stop_server') as release, \
                 patch.object(dory_work, 'restore', return_value=True) as restore:
                directory = dory_work.run('code', 1)
                record = json.loads((directory/'controller.json').read_text())
            self.assertEqual(record['status'], 'unverified_proposal')
            self.assertEqual(record['original_backend'], 'litert')
            release.assert_called_once_with(dory_work.gemma.backend_selection.target())
            restore.assert_called_once_with(dory_work.gemma, True, directory, backend='litert')
            stop.assert_any_call(cafe)
            stop.assert_any_call(child)

    def test_exact_peer_hardware_and_resource_receipts_gate_execution(self):
        self.assertEqual(dory_work.execution_device('arm64', False, 24*1024**3)[0], 'M5')
        for facts in [('arm64', 0, 8*1024**3), ('x86_64', True, True),
                      ('arm64', False, 16*1024**3), ('x86_64', True, 8*1024**3)]:
            with self.subTest(facts=facts), self.assertRaises(ValueError):
                dory_work.execution_device(*facts)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'benchmarks').mkdir()
            for role, architecture, cpu, memory in [('small', 'arm64', False, 8*1024**3),
                                                   ('intel', 'x86_64', True, 32*1024**3)]:
                source = json.loads((dory_work.ROOT/f'benchmarks/dory2-{role}-summary.json').read_text())
                provenance = (dory_work.ROOT/'benchmarks/dory2-provenance.json').read_text()
                (root/'benchmarks/dory2-provenance.json').write_text(provenance)
                observer = root/'observer'
                observer.write_text('synthetic gate fixture; never executed')
                intel_observer = root/'.native-runtime/dory2/observer/bin/python'
                intel_observer.parent.mkdir(parents=True, exist_ok=True)
                intel_observer.write_text('synthetic gate fixture; never executed')
                path = root/f'benchmarks/dory2-{role}-summary.json'
                with patch.object(dory_work, 'ROOT', root), patch.object(dory_work, 'OBSERVER', observer):
                    with self.assertRaises(FileNotFoundError):
                        dory_work.execution_device(architecture, cpu, memory)
                    for key, value in [('resource_fit_passed', 1), ('thinking', 0),
                                       ('loops', True), ('context', 4096.0),
                                       ('original_state_restored', False), ('memory_bytes', True),
                                       ('architecture', 'other'), ('cpu_only', 1)]:
                        path.write_text(json.dumps(dict(source, **{key: value})))
                        with self.subTest(key=key), self.assertRaises(ValueError):
                            dory_work.execution_device(architecture, cpu, memory)
                    path.write_text(json.dumps(source))
                    self.assertEqual(dory_work.execution_device(architecture, cpu, memory)[0], role.title())
                    selected = source if role == 'small' else source['variants']['dory2']
                    selected['model_sha256'] = 'wrong'
                    path.write_text(json.dumps(source))
                    with self.assertRaises(ValueError):
                        dory_work.execution_device(architecture, cpu, memory)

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
            cafe = Mock()
            child.wait.return_value = 1
            with patch.object(dory_work, 'ROOT', Path(temporary)), \
                 patch.object(dory_work.platform, 'machine', return_value='arm64'), \
                 patch.object(dory_work.gemma, 'CPU_ONLY', False), \
                 patch.object(dory_work.subprocess, 'check_output', return_value=str(24*1024**3)), \
                 patch.object(dory_work.subprocess, 'Popen', side_effect=[cafe, child]) as popen, \
                 patch.object(dory_work, 'stop_child') as stop, \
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
            self.assertEqual(popen.call_args_list[0].args[0][:3], ['/usr/bin/caffeinate', '-i', '-w'])
            self.assertTrue(popen.call_args_list[0].kwargs['start_new_session'])
            stop.assert_any_call(cafe)
            stop.assert_any_call(child)
