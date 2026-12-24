"""Bundled text/vision mode reuses SDK state; Native still requires reload."""

from pathlib import Path
from unittest.mock import MagicMock, patch
import unittest

import runtime_smoke as smoke


class BackendSmokeTest(unittest.TestCase):
    def exercise(self, *, bundled, replace=False):
        runtime=MagicMock();runtime.stop.return_value={'exited':True}
        worker=MagicMock();worker.poll.return_value=None
        job=MagicMock();job.thread.is_alive.return_value=False
        count=0
        def start(**kwargs):
            nonlocal count
            count+=1
            if replace and count==2:smoke.gemma._process=MagicMock()
            return {'ready':True}
        runtime.start.side_effect=start
        target=smoke.gemma.backend_selection.target() if bundled else Path('/synthetic/native.gguf')
        with (patch.object(smoke.gemma,'TARGET',target),patch.object(smoke.gemma,'_process',worker),
              patch.object(smoke,'Job',return_value=job),patch.object(smoke,'announce'),
              patch.object(smoke,'wait_busy',return_value={}),
              patch.object(smoke,'stop_job',return_value={'watcher_left':False}),
              patch.object(smoke,'recover',return_value={'passed':True})):
            return smoke.exercise(runtime)

    def test_sdk_bundle_reuses_worker_across_modalities(self):
        self.assertIn('switch_recovery',self.exercise(bundled=True))

    def test_unexpected_sdk_reload_and_missing_native_reload_are_failures(self):
        with self.assertRaisesRegex(RuntimeError,'not reused'):
            self.exercise(bundled=True,replace=True)
        with self.assertRaisesRegex(RuntimeError,'did not exit'):
            self.exercise(bundled=False)

    def test_sdk_busy_barrier_preserves_fragment_units(self):
        import threading
        from types import SimpleNamespace
        from benchmarks.inference_cases import wait_busy
        rows=[{'id':0,'is_processing':True,'n_decoded':2,'decoded_unit':'stream_fragments'}]
        runtime=SimpleNamespace(reason=None,get=lambda path:rows)
        job=SimpleNamespace(done=threading.Event(),error=None)
        result=wait_busy(runtime,job,min_decoded=1,timeout=1)
        self.assertEqual(result[0]['decoded_unit'],'stream_fragments')
        self.assertEqual(result[0]['n_decoded'],2)
        del rows[0]['decoded_unit'];job.done.set()
        with self.assertRaisesRegex(RuntimeError,'ended before observed generation'):
            wait_busy(runtime,job,min_decoded=1,timeout=1)
