"""Peer scope, complete task coverage and sticky cleanup ownership checks."""

import copy
from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from benchmarks import dory_peer_control as peer


class DoryPeerTests(unittest.TestCase):
    def test_device_roles_do_not_replay_m5_or_lie_about_cpu(self):
        self.assertEqual(peer.device('arm64', False, 8*1024**3), ('Small', [1]))
        self.assertEqual(peer.device('x86_64', True, 32*1024**3), ('Intel', [0, 1]))
        for args in [('arm64', False, 24*1024**3), ('x86_64', False, 32*1024**3),
                     ('arm64', True, 8*1024**3), ('arm64', 0, 8*1024**3),
                     ('arm64', False, float(8*1024**3)), ('unknown', False, 8*1024**3)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                peer.device(*args)

    def result(self):
        return dict(status='complete', block=1, variant='dory2', thinking=False,
                    context=4096, loops=4, cache='last_loop',
                    text=[dict(id='text-a', passed=False), dict(id='text-b', passed=True)],
                    cases=[dict(id='code', arm='implementation', passed=False),
                           dict(id='code', arm='seeded_repair', passed=True)])

    def test_failed_checks_are_not_discarded_from_complete_device_run(self):
        result = self.result(); before = copy.deepcopy(result)
        peer.check_result(result, 1, {'text-a', 'text-b'},
                          {('code', 'implementation'), ('code', 'seeded_repair')})
        self.assertEqual(result, before)

    def test_missing_duplicate_and_wrong_typed_results_rejected(self):
        for change in ('missing', 'duplicate', 'bool-score', 'bool-index', 'wrong-variant', 'arm-type'):
            result = self.result()
            if change == 'missing': result['cases'].pop()
            elif change == 'duplicate': result['text'][1] = result['text'][0].copy()
            elif change == 'bool-score': result['text'][0]['passed'] = 1
            elif change == 'bool-index': result['block'] = True
            elif change == 'wrong-variant': result['variant'] = 'dory1'
            else: result['cases'][0]['arm'] = []
            with self.subTest(change=change), self.assertRaises(ValueError):
                peer.check_result(result, 1, {'text-a', 'text-b'},
                                  {('code', 'implementation'), ('code', 'seeded_repair')})

    def call_guard(self, receipt, *, uncertain=False, spawn_error=None):
        with tempfile.TemporaryDirectory() as temporary:
            prefix = Path(temporary)/'guard'
            if receipt is not None:
                prefix.with_suffix('.json').write_text(json.dumps(receipt))
            child = Mock(); child.wait.return_value = 0
            record = dict(blocks=[], cleanup_uncertain=uncertain)
            with patch.object(peer.subprocess, 'Popen', return_value=child, side_effect=spawn_error), \
                 patch.object(peer, 'stop_child'):
                try:
                    result = peer.guarded(Path('observer'), ['worker'], prefix, record)
                except (RuntimeError, OSError) as error:
                    return record, error
            return record, result

    def test_guard_success_and_unknown_cleanup(self):
        valid = dict(cleanup_confirmed=True, exitcode=0, stop_reason=None)
        record, result = self.call_guard(valid)
        self.assertFalse(record['cleanup_uncertain'])
        self.assertEqual(result, valid)
        record, result = self.call_guard(None)
        self.assertIsInstance(result, RuntimeError)
        self.assertTrue(record['cleanup_uncertain'])

    def test_cleanup_uncertainty_never_resets(self):
        record, result = self.call_guard(dict(cleanup_confirmed=True, exitcode=0, stop_reason=None), uncertain=True)
        self.assertTrue(record['cleanup_uncertain'])
        self.assertIsInstance(result, RuntimeError)

    def test_guard_boolean_exit_and_resource_failure_are_failures(self):
        for receipt in [dict(cleanup_confirmed=True, exitcode=False, stop_reason=None),
                        dict(cleanup_confirmed=True, exitcode=0, stop_reason='swap'),
                        dict(cleanup_confirmed=True, exitcode=0),
                        dict(cleanup_confirmed=True, exitcode=0, stop_reason='')]:
            record, result = self.call_guard(receipt)
            self.assertIsInstance(result, RuntimeError)

    def test_spawn_failure_is_not_an_unknown_running_child(self):
        record, error = self.call_guard(None, spawn_error=OSError('synthetic spawn error'))
        self.assertIsInstance(error, OSError)
        self.assertFalse(record['cleanup_uncertain'])

    def run_failure(self, uncertain, running=True):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            def freeze(directory):
                directory.mkdir(parents=True)
                (directory/'text.json').write_text('[{"id":"text-a"},{"id":"text-b"}]')
                return {'public': [{'id': 'code'}]}
            def blocked(observer, command, prefix, record):
                record['cleanup_uncertain'] = uncertain
                raise RuntimeError('Synthetic failed first group')
            approved = dict(device='Intel', observer='fake', executed_block_indices=[0, 1])
            with patch.object(peer, 'ROOT', root), patch.object(peer, 'freeze', side_effect=freeze), \
                 patch.object(peer, 'make_plan', return_value=approved), patch.object(peer, 'unchanged'), \
                 patch.object(peer, 'protected', return_value={}), \
                 patch.object(peer.gemma, 'exclusive_model_runtime', return_value=nullcontext()), \
                 patch.object(peer.gemma, '_managed_pid', side_effect=lambda **kw: 42 if running and not kw.get('vision') else None), \
                 patch.object(peer.gemma, '_healthy', return_value=running), \
                 patch.object(peer.gemma, 'stop_server'), patch.object(peer.subprocess, 'Popen'), \
                 patch.object(peer, 'stop_child'), patch.object(peer, 'guarded', side_effect=blocked) as guard, \
                 patch.object(peer, 'restore', return_value=True) as restore:
                result = peer.run(root/'.native-runtime/dory2/fixture', Path('observer'))
                self.assertEqual(guard.call_count, 1)
                self.assertEqual(result['status'], 'failed')
                if uncertain:
                    restore.assert_not_called()
                    self.assertFalse(result['restored_original_state'])
                else:
                    restore.assert_called_once()
                    self.assertIs(restore.call_args.args[1], running)
                    self.assertTrue(result['restored_original_state'])

    def test_confirmed_cleanup_restores_and_never_tries_next_group(self):
        self.run_failure(False)

    def test_unknown_cleanup_prevents_overlap_restoration_and_next_group(self):
        self.run_failure(True)

    def test_inactive_original_is_never_requested_to_start_on_restore(self):
        self.run_failure(False, running=False)

    def test_result_directory_cannot_escape_private_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            escape = root/'.native-runtime/dory2/../../outside'
            with patch.object(peer, 'ROOT', root), \
                 patch.object(peer, 'freeze', side_effect=RuntimeError('Fixture generation must not start')) as freeze:
                with self.assertRaises(ValueError):
                    peer.run(escape, Path('observer'))
                freeze.assert_not_called()
            self.assertFalse((root/'outside').exists())

    def test_actual_weight_and_command_must_match_frozen_plan(self):
        result = self.result()
        model = dict(sha256='expected', command=['server', '--model', 'case.gguf'])
        result.update(weight_sha256='expected', runtime_command=model['command'].copy())
        ids = {'text-a', 'text-b'}; cases = {('code', 'implementation'), ('code', 'seeded_repair')}
        peer.check_result(result, 1, ids, cases, model)
        for field, value in [('weight_sha256', 'foreign'), ('runtime_command', ['different-server'])]:
            changed = copy.deepcopy(result); changed[field] = value
            with self.assertRaises(ValueError):
                peer.check_result(changed, 1, ids, cases, model)
