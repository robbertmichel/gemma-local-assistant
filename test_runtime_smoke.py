"""Install validation must clean up and preserve an already-running app."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import runtime_smoke as smoke


class RuntimeSmokeTest(unittest.TestCase):
    def test_preflight_refuses_running_app_before_starting_private_server(self):
        with patch.object(smoke.gemma, '_managed_pid', return_value=42), \
             patch.object(smoke, 'Runtime') as runtime, \
             tempfile.TemporaryDirectory() as name, \
             patch.object(smoke, 'RESULT', Path(name)/'result.json'), \
             redirect_stdout(io.StringIO()) as output:
            self.assertEqual(smoke.main(), 1)
            runtime.assert_not_called()
            report=json.loads(smoke.RESULT.read_text())
            self.assertEqual(report['status'], 'failed')
            self.assertIn('Quit Gemma', report['error'])
            self.assertIn('Expected wait: 1–3 minutes', output.getvalue())
            self.assertIn('does not train', output.getvalue())

    def test_exercise_stops_recovers_switches_and_reaps_each_previous_process(self):
        runtime=Mock(); processes=[]
        def start(**_kwargs):
            if processes: processes[-1].poll.return_value=0
            process=Mock();process.poll.return_value=None;processes.append(process)
            smoke.gemma._process=process
            return {'pid': len(processes)}
        runtime.start.side_effect=start
        runtime.stop.return_value={'exited': True}
        job=Mock();job.thread.is_alive.return_value=False
        with patch.object(smoke.gemma, '_process', None), \
             patch.object(smoke, 'Job', return_value=job), \
             patch.object(smoke, 'wait_busy', return_value=['busy']), \
             patch.object(smoke, 'stop_job', return_value={'watcher_left': False}), \
             patch.object(smoke, 'recover', return_value={'answer': 'READY'}) as recover, \
             redirect_stdout(io.StringIO()):
            report=smoke.exercise(runtime)
        self.assertEqual(runtime.start.call_args_list, [unittest.mock.call(),
            unittest.mock.call(vision=True), unittest.mock.call()])
        self.assertEqual(recover.call_count, 2)
        job.cancelled.set.assert_called_once()
        self.assertTrue(report['shutdown']['exited'])
        self.assertTrue(all(p.poll() == 0 for p in processes[:-1]))

    def test_resource_guard_failure_is_recorded_after_context_cleanup(self):
        runtime=Mock();runtime.__enter__=Mock(return_value=runtime)
        runtime.__exit__=Mock(return_value=False);runtime.reason='Host swap grew >256MiB'
        runtime.summary.return_value={'guard_stop_reason': runtime.reason}
        with tempfile.TemporaryDirectory() as name, \
             patch.object(smoke, 'RESULT', Path(name)/'result.json'), \
             patch.object(smoke, 'preflight'), patch.object(smoke, 'Runtime', return_value=runtime), \
             patch.object(smoke, 'exercise', return_value={}), redirect_stdout(io.StringIO()):
            self.assertEqual(smoke.main(), 1)
            self.assertIn('Host swap', json.loads(smoke.RESULT.read_text())['error'])
            runtime.__exit__.assert_called_once()

    def test_tripped_guard_prevents_loading_a_replacement_model(self):
        from benchmarks import inference_runtime
        with tempfile.TemporaryDirectory() as name, \
             patch.object(inference_runtime, 'ROOT', Path(name)), \
             patch.object(inference_runtime, 'swap_bytes', return_value=0), \
             patch.object(inference_runtime.socket, 'socket') as socket, \
             patch.object(inference_runtime.Runtime, 'stop'):
            socket.return_value.__enter__.return_value.getsockname.return_value=('127.0.0.1', 12345)
            with inference_runtime.Runtime() as runtime:
                runtime.reason='Host swap grew >256MiB'
                with self.assertRaisesRegex(RuntimeError, 'Host swap'):
                    smoke.gemma._server_command(vision=True)
