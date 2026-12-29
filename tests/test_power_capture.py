"""Bounded power command, private files and complete plist prerequisites."""

from pathlib import Path
import plistlib
import tempfile
from unittest import TestCase
from unittest.mock import patch
from benchmarks.power_capture import Capture,command,first_sample


class PowerCaptureTest(TestCase):
    def test_complete_first_xml_sample_does_not_require_a_later_separator(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'power.plist'
            sample=plistlib.dumps({'elapsed_ns':1000000000,'processor':{'cpu_power':10}})
            path.write_bytes(sample)
            self.assertEqual(first_sample(path)['processor']['cpu_power'],10)
            path.write_bytes(sample+sample[:50])
            self.assertEqual(first_sample(path)['elapsed_ns'],1000000000)
            path.write_bytes(sample[:-10])
            self.assertIsNone(first_sample(path))

    def test_failed_authentication_happens_before_any_model_or_sampler_change(self):
        import subprocess
        from benchmarks import whole_app_power as workflow
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(workflow.sys.stdin,'isatty',return_value=True), \
             patch.object(workflow.subprocess,'run',side_effect=subprocess.CalledProcessError(1,['sudo','-v'])) as auth, \
             patch.object(workflow.gemma,'stop_server') as stop, \
             patch.object(workflow,'Capture') as capture:
            with self.assertRaises(subprocess.CalledProcessError):
                workflow.run(Path(folder),{'source_hashes':{},'assets':[]})
            auth.assert_called_once_with(['/usr/bin/sudo','-v'],check=True,timeout=180)
            stop.assert_not_called();capture.assert_not_called()

    def test_exact_bounded_command_never_runs_project_code_as_root(self):
        self.assertEqual(command(1)[:2],['/usr/bin/sudo','/usr/bin/powermetrics'])
        self.assertEqual(command(600)[-3:],['600','--format','plist'])
        for value in (True,0,601,1.0,None):
            with self.assertRaises(ValueError):command(value)

    def test_missing_partial_invalid_and_complete_plist_samples(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'power.plist';self.assertIsNone(first_sample(path))
            path.write_bytes(b'<?xml');self.assertIsNone(first_sample(path))
            path.write_bytes(b'invalid\x00')
            with self.assertRaises(ValueError):first_sample(path)
            path.write_bytes(plistlib.dumps({'sample':1})+b'\x00'+b'partial')
            self.assertEqual(first_sample(path),{'sample':1})
            path.write_bytes(plistlib.dumps({})+b'\x00')
            with self.assertRaises(ValueError):first_sample(path)

    def test_existing_file_is_not_overwritten_and_no_sampler_is_started(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'power.plist';path.write_bytes(b'keep')
            with patch('benchmarks.power_capture.subprocess.Popen') as start,self.assertRaises(FileExistsError):
                Capture(path).start()
            start.assert_not_called();self.assertEqual(path.read_bytes(),b'keep')

    def test_bad_headroom_restores_original_model_without_sudo_or_workloads(self):
        from contextlib import nullcontext
        import io,json
        from benchmarks import whole_app_power as workflow
        original={'pid':123,'backend':'llama','model':'synthetic.gguf','context':16384}
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder)
            with patch.object(workflow,'resident',return_value=original), \
                 patch.object(workflow,'protected',return_value={}), \
                 patch.object(workflow.gemma,'exclusive_model_runtime',lambda **_:nullcontext()), \
                 patch.object(workflow.gemma,'_healthy',return_value=True), \
                 patch.object(workflow.gemma,'_managed_pid',return_value=None), \
                 patch.object(workflow.gemma,'_request',return_value=io.BytesIO(b'[{"is_processing":false}]')), \
                 patch.object(workflow.gemma,'stop_server'), \
                 patch.object(workflow,'released_headroom',return_value={'minimum_available':1,'swap_growth':0}), \
                 patch.object(workflow,'restore',return_value=True) as restore, \
                 patch.object(workflow,'stop_child'), \
                 patch.object(workflow.subprocess,'Popen'), \
                 patch.object(workflow,'Capture') as capture, \
                 patch.object(workflow,'phase') as phase:
                result=workflow.run(directory,{'source_hashes':{},'assets':[],
                    'minimum_released_available_bytes':12*1024**3},preflight_only=True)
            self.assertEqual(result['status'],'blocked_headroom')
            self.assertTrue(result['restored_original_state'])
            self.assertTrue(result['model_identity_preserved'])
            capture.assert_not_called();phase.assert_not_called();restore.assert_called_once()
            self.assertEqual(json.loads((directory/'controller.json').read_text())['phases'],[])

    def test_memory_workload_never_requests_sudo_and_stops_after_phase_failure(self):
        from contextlib import ExitStack,nullcontext
        from benchmarks import whole_app_power as workflow
        for fail in (False,True):
            with self.subTest(fail=fail),tempfile.TemporaryDirectory() as folder,ExitStack() as stack:
                for target,kwargs in (
                    ('resident',{'return_value':None}),
                    ('protected',{'return_value':{}}),
                    ('gemma.exclusive_model_runtime',{'side_effect':lambda **_:nullcontext()}),
                    ('gemma._healthy',{'return_value':False}),
                    ('released_headroom',{'return_value':{'minimum_available':10*1024**3,'swap_growth':0}}),
                    ('stop_child',{}),('subprocess.Popen',{})):
                    stack.enter_context(patch('benchmarks.whole_app_power.'+target,**kwargs))
                capture=stack.enter_context(patch.object(workflow,'Capture'))
                phase=stack.enter_context(patch.object(workflow,'phase',
                    side_effect=RuntimeError('guard failed') if fail else None))
                result=workflow.run(Path(folder),{'source_hashes':{},'assets':[],
                    'minimum_released_available_bytes':9*1024**3,
                    'order':['llama','litert']},memory_only=True)
                capture.assert_not_called()
                self.assertFalse(result['energy_capture_requested'])
                self.assertNotIn('sampler',result)
                self.assertTrue(result['private_settings_preserved'])
                self.assertTrue(result['model_identity_preserved'])
                self.assertEqual(result['status'],'failed' if fail else 'complete_memory_only')
                self.assertEqual([x.args[1] for x in phase.call_args_list],
                    ['llama'] if fail else ['llama','litert'])
