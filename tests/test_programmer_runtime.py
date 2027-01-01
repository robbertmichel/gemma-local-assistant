"""Worker restoration, cancellation and context safety; synthetic fixtures only."""

import hashlib
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import programmer_runtime as runtime
import programmer_work as work


class ProgrammerRuntimeTest(unittest.TestCase):
    def test_thinking_mode_allows_reasoning_but_still_rejects_bad_counts_and_tools(self):
        with tempfile.TemporaryDirectory() as temp:
            worker=Mock(directory=Path(temp),base='http://127.0.0.1:1',model='qwen',key='synthetic')
            worker.cancelled=threading.Event()
            config=dict(output_tokens=4096,context=16384,response_seconds=10,reasoning_effort='low')
            good=dict(answer='code',finish_reason='stop',reasoning_characters=128,tool_calls=[])
            worker.get.side_effect=[{'tokens':[1]},{'active_requests':[]}]
            with patch('benchmarks.role_probe.probe',return_value=good) as probe:
                result,count=work.generation(worker,'code',config)
            self.assertEqual(result,good);self.assertEqual(count,1)
            self.assertEqual(probe.call_args.args[3],'low')
            for change in (dict(reasoning_characters=True),dict(reasoning_characters=-1),
                           dict(finish_reason='length'),dict(tool_calls=[{'name':'execute'}])):
                worker.get.side_effect=[{'tokens':[1]}]
                with patch('benchmarks.role_probe.probe',return_value=dict(good,**change)),self.assertRaises(RuntimeError):
                    work.generation(worker,'code',config)

    def test_restoration_stays_in_the_lease_and_restores_module_globals(self):
        from inference_backends.selection import target
        original = {key: object() for key in ('PROFILE', 'TARGET', 'DRAFT', 'MMPROJ')}
        gemma = Mock(**original)
        gemma._managed_pid.return_value = 42; gemma._healthy.return_value = True
        caller = threading.get_ident()
        def ensure():
            self.assertEqual(threading.get_ident(), caller)
            self.assertEqual(gemma.TARGET, target())
        gemma.ensure_server.side_effect = ensure
        with patch.object(work.subprocess, 'Popen', side_effect=AssertionError('No lock-waiting helper')):
            self.assertTrue(work.restore_in_lease(gemma, True, Path('/tmp'), backend='litert'))
        self.assertIsNone(gemma._process)
        for key, value in original.items():
            self.assertIs(getattr(gemma, key), value)
        gemma.ensure_server.side_effect = RuntimeError('failed start')
        with self.assertRaises(RuntimeError):
            work.restore_in_lease(gemma, True, Path('/tmp'), backend='litert')
        for key, value in original.items():
            self.assertIs(getattr(gemma, key), value)

    def perform(self, *, original=True, failure=None, clean=True, close_error=None):
        cancelled = threading.Event()
        gemma = Mock(TARGET=Path('native.gguf'))
        gemma._managed_pid.return_value = None; gemma._healthy.return_value = original
        resident = Mock(return_value=dict(backend='litert') if original else None)
        restore = Mock(return_value=True)
        worker = Mock(cleaned=clean, resources={}, reason=None)
        worker.start.return_value = .1; worker.close.side_effect = close_error
        result = dict(cleanup_confirmed=True, original_state_restored=False)
        with patch.object(work, 'generation', side_effect=failure,
                return_value=({'answer':'proposal', 'wall_seconds':.2, 'reasoning_characters':0}, 10)), \
             patch.object(work.subprocess, 'Popen'), patch('overnight_coding.stop_child'):
            try:
                work.perform(dict(model='qwen', context=16384, metal_bytes=9*1024**3),
                    {'task':'code'}, Path('/tmp'), gemma, resident, lambda:Path('sdk.litertlm'),
                    restore, Mock(return_value=worker), cancelled, Mock(), result)
            except Exception as error:
                result['caught'] = error
        return result, restore, gemma

    def test_exact_backend_restored_after_success_generation_failure_or_reporting_error(self):
        for failure, close_error in [(None, None), (ValueError('bad generation'), None),
                                     (None, OSError('sampler unavailable'))]:
            result, restore, gemma = self.perform(failure=failure, close_error=close_error)
            restore.assert_called_once_with(gemma, True, Path('/tmp'), backend='litert')
            self.assertTrue(result['original_state_restored'])
            gemma.stop_server.assert_called_once_with(Path('sdk.litertlm'))
            if failure or close_error:
                self.assertIn('caught', result)
            else:
                self.assertEqual(result['status'], 'unverified_proposal')
                self.assertFalse(result['code_applied']); self.assertFalse(result['tests_executed'])

    def test_uncertain_cleanup_prevents_restore_and_inactive_state_stays_inactive(self):
        result, restore, _ = self.perform(clean=False, close_error=RuntimeError('still alive'))
        restore.assert_not_called(); self.assertFalse(result['cleanup_confirmed'])
        result, restore, gemma = self.perform(original=False)
        restore.assert_called_once_with(gemma, False, Path('/tmp'), backend=None)
        self.assertTrue(result['original_state_restored'])

    def test_context_and_token_types_fail_before_generation(self):
        worker = Mock(); worker.cancelled = threading.Event()
        config = dict(output_tokens=4096, context=16384, response_seconds=10)
        with patch('benchmarks.role_probe.probe') as probe:
            for tokens in ([True], 'tokens', [0]*12000):
                worker.get.return_value = {'tokens':tokens}
                with self.assertRaises(ValueError):
                    work.generation(worker, 'code', config)
            probe.assert_not_called()

    def test_incomplete_reasoning_and_oversized_proposals_are_withheld(self):
        with tempfile.TemporaryDirectory() as temp:
            worker = Mock(directory=Path(temp), base='http://127.0.0.1:1', model='qwen', key='synthetic')
            worker.cancelled = threading.Event(); worker.get.return_value = {'tokens':[1]}
            config = dict(output_tokens=4096, context=16384, response_seconds=10)
            original = dict(answer='code', finish_reason='stop', reasoning_characters=0, tool_calls=[])
            for change in (dict(answer=' '), dict(answer='€'*12000), dict(finish_reason='length'),
                           dict(reasoning_characters=1), dict(tool_calls=[{'name':'execute'}])):
                response = dict(original, **change)
                with patch('benchmarks.role_probe.probe', return_value=response):
                    with self.assertRaises(RuntimeError):
                        work.generation(worker, 'code', config)
                self.assertEqual(response, dict(original, **change))

    def test_asset_cache_rechecks_changed_bytes_and_never_accepts_bad_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root/'.native-runtime/programmer').mkdir(parents=True, mode=0o700)
            source = dict(repository='example/model', revision='a'*40,
                          files=[dict(file='weights.gguf', bytes=4,
                                      sha256=hashlib.sha256(b'GGUF').hexdigest())])
            snapshot = root/'cache/hub/models--example--model/snapshots'/('a'*40)
            snapshot.mkdir(parents=True); asset = snapshot/'weights.gguf'; asset.write_bytes(b'GGUF')
            with patch.object(runtime, 'ROOT', root), \
                 patch.object(runtime, 'pinned', return_value=dict(weights=source, draft=source)), \
                 patch('fcntl.fcntl'):
                runtime.verify_assets({'cache':root/'cache'}, threading.Event())
                cache = root/'.native-runtime/programmer/verified-assets.json'
                self.assertEqual(cache.stat().st_mode & 0o077, 0)
                before = cache.read_bytes()
                asset.write_bytes(b'BAD!')
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    runtime.verify_assets({'cache':root/'cache'}, threading.Event())
                self.assertEqual(cache.read_bytes(), before)

    def test_swap_guard_and_observer_failure_cancel_instead_of_silently_disabling(self):
        for value in (256*1024**2+1, OSError('sampler failed')):
            worker = runtime.Worker({}, Path('/tmp'), threading.Event())
            worker.child = Mock(); worker.child.poll.return_value = None
            worker.resources.update(host_swap_before=0, host_swap_peak=0)
            with patch.object(runtime, 'swap_bytes', side_effect=value if isinstance(value, Exception) else None,
                              return_value=value), patch.object(runtime, 'cpu_tree'):
                worker.guard()
            self.assertTrue(worker.cancelled.is_set()); self.assertIsNotNone(worker.reason)

    def test_cancelled_and_unmanaged_requests_do_not_release_the_normal_model(self):
        for active in (True, False):
            gemma = Mock(); gemma._managed_pid.return_value = None; gemma._healthy.return_value = active
            event = threading.Event()
            if not active:
                event.set()
            with self.assertRaises((ValueError, InterruptedError)):
                work.perform({}, {}, Path('/tmp'), gemma, lambda _:None, Mock(), Mock(),
                             Mock(), event, Mock(), dict(cleanup_confirmed=True))
            gemma.stop_server.assert_not_called()
