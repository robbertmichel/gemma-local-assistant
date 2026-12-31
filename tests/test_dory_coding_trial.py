"""Coding workers preserve evidence, fixed budgets and cleanup on failure."""

from contextlib import ExitStack, nullcontext
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from benchmarks import dory_coding_trial as trial


class DoryCodingTrialTests(unittest.TestCase):
    def test_bad_arguments_and_resident_worker_cannot_start_a_model(self):
        bundle = {'manifest': {'preflight_checker': 'sandbox-v2'}, 'public': [{'id': 'case'}]}
        with tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
            output = Path(temporary)/'run'
            stack.enter_context(patch.object(trial, 'load', return_value=bundle))
            runtime = stack.enter_context(patch.object(trial, 'Runtime'))
            for variant, identifier, arm in [(True, 'case', 'implementation'),
                    ('bf16-last_loop', [], 'implementation'),
                    ('bf16-last_loop', 'missing', 'implementation'),
                    ('bf16-last_loop', 'case', False)]:
                with self.subTest(arguments=(variant, identifier, arm)), self.assertRaises(ValueError):
                    trial.run(variant, temporary, identifier, arm, output)
            with patch('inference_backends.routing.resident', return_value={'pid': 1}), \
                    self.assertRaises(RuntimeError):
                trial.run('bf16-last_loop', temporary, 'case', 'implementation', output)
            runtime.assert_not_called(); self.assertFalse(output.exists())

    def test_explicit_dory_scope_restores_runtime_and_command(self):
        original = (trial.gemma.PROFILE, trial.gemma.TARGET, trial.gemma._server_command)
        for variant in trial.VARIANTS[:-1]:
            with self.subTest(variant=variant):
                with trial.configured(variant) as metadata:
                    self.assertEqual(metadata['context'], 4096)
                    self.assertEqual(metadata['loops'], 4)
                    command = trial.gemma._server_command()
                    self.assertEqual(command[command.index('--reasoning')+1], 'off')
                    self.assertIn('recurrent_kv_cache_mode=str:'+variant.split('-', 1)[1],
                                  command[command.index('--override-kv')+1])
                    command.append('changed')
                    self.assertNotIn('changed', trial.gemma._server_command())
                    with self.assertRaises(ValueError):
                        trial.gemma._server_command(vision=True)
                self.assertEqual((trial.gemma.PROFILE, trial.gemma.TARGET,
                                  trial.gemma._server_command), original)
        for variant in (True, None, [], 'dory1', 'bf16'):
            with self.subTest(invalid=variant), self.assertRaises(ValueError):
                with trial.configured(variant):
                    self.fail('Invalid stack entered')

    def test_worker_budget_display_and_cleanup_success_and_error(self):
        for fail in (False, True):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
                folder = Path(temporary); asset = folder/'model'; asset.write_bytes(b'abc')
                runtime = MagicMock(); runtime.__enter__.return_value = runtime
                runtime.reason = None; runtime.summary.return_value = {'new_swap': 0}
                runtime.start.return_value = {}; runtime.stop.return_value = {'stopped': True}
                metadata = dict(asset=asset, bytes=3, sha256='expected', context=4096)
                stack.enter_context(patch.object(trial, 'configured', return_value=nullcontext(metadata)))
                stack.enter_context(patch.object(trial, 'load', return_value={
                    'manifest': {'preflight_checker': 'sandbox-v2'}, 'public': [{'id': 'case'}]}))
                stack.enter_context(patch('inference_backends.routing.resident', return_value=None))
                stack.enter_context(patch.object(trial.gemma, '_healthy', return_value=False))
                stack.enter_context(patch.object(trial.gemma, '_server_command', return_value=['worker']))
                stack.enter_context(patch.object(trial, 'Runtime', return_value=runtime))
                stack.enter_context(patch.object(trial, 'model_sha256', return_value='expected'))
                collect = stack.enter_context(patch.object(trial, 'collect', return_value={
                    'answer': 'READY', 'finish_reason': 'stop'}))
                def solved(bundle, identifier, arm, generate, output, **budgets):
                    if fail:
                        raise ValueError('public failure')
                    generate(prompt='Public task only', response_seconds=599,
                             max_tokens=6144, thinking=False)
                    return {'attempts': []}
                solve = stack.enter_context(patch.object(trial, 'solve', side_effect=solved))
                output = folder/'run'
                if fail:
                    with self.assertRaisesRegex(ValueError, 'public failure'):
                        trial.run('bf16-last_loop', folder, 'case', 'implementation', output)
                else:
                    trial.run('bf16-last_loop', folder, 'case', 'implementation', output)
                runtime.stop.assert_called_once()
                self.assertEqual(solve.call_args.kwargs,
                                 dict(budget=600, response_seconds=600, max_tokens=6144))
                result = json.loads((output/'result.json').read_text())
                self.assertEqual(result['status'], 'failed' if fail else 'complete')
                self.assertEqual(result['asset'], 'model')
                self.assertEqual(result['sandbox_policy'], trial.SANDBOX_POLICY)
                if not fail:
                    self.assertEqual(collect.call_args.kwargs['prompt'],
                                     trial.SANDBOX_POLICY+'Public task only')
                    self.assertEqual(collect.call_args.kwargs['response_seconds'], 599)
                    self.assertEqual(collect.call_args.kwargs['max_tokens'], 6144)
                    self.assertFalse(collect.call_args.kwargs['thinking'])
                with self.assertRaisesRegex(ValueError, 'Preserve'):
                    trial.run('bf16-last_loop', folder, 'case', 'implementation', output)
