"""Stop must preserve existing models and clean only newly owned startup work."""

from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import local_gemma as gemma
from web import image_generation as images
from benchmarks.inference_cases import native_interval


class InferenceCancellationTest(unittest.TestCase):
    def test_exited_startup_reports_signal_or_status_and_reaps_only_owned_process(self):
        for code,detail in ((-9,'signal 9'),(1,'exit status 1')):
            with self.subTest(code=code),tempfile.TemporaryDirectory() as name:
                root=Path(name);target=root/'model.gguf';target.touch()
                with patch.multiple(gemma,PROFILES={},TARGET=target,DRAFT=None,_process=None,
                        PID_FILE=root/'server.pid',LOG_FILE=root/'server.log'), \
                     patch.object(gemma,'_managed_pid',return_value=None), \
                     patch.object(gemma,'_healthy',return_value=False), \
                     patch.object(gemma.shutil,'which',return_value='/fake/llama-server'), \
                     patch.object(gemma.subprocess,'Popen') as launch:
                    process=launch.return_value;process.pid=99;process.poll.return_value=code
                    with self.assertRaisesRegex(gemma.RequestError,detail):gemma.ensure_server()
                    process.wait.assert_called_once()
                    process.terminate.assert_not_called()
                    self.assertFalse((root/'server.pid').exists())
                    self.assertIsNone(gemma._process)

    def test_pid_publication_failure_reaps_new_owned_process(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);target=root/'model.gguf';target.touch()
            with patch.multiple(gemma,PROFILES={},TARGET=target,DRAFT=None,_process=None,
                    PID_FILE=root/'server.pid',LOG_FILE=root/'server.log'), \
                 patch.object(gemma,'_managed_pid',return_value=None), \
                 patch.object(gemma,'_healthy',return_value=False), \
                 patch.object(gemma.shutil,'which',return_value='/fake/llama-server'), \
                 patch.object(Path,'write_text',side_effect=PermissionError('PID publication')), \
                 patch.object(gemma.subprocess,'Popen') as launch:
                process=launch.return_value;process.pid=99;process.poll.return_value=None
                with self.assertRaises(PermissionError): gemma.ensure_server()
                process.terminate.assert_called_once();process.wait.assert_called_once()
                self.assertIsNone(gemma._process)

    def test_new_startup_cancellation_reaps_process_and_clears_pid_even_after_terminate_timeout(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);target=root/'model.gguf';target.touch();event=threading.Event()
            def health(**_kwargs):
                if launch.called: event.set();raise InterruptedError('Stop')
                return False
            with patch.multiple(gemma,PROFILES={},TARGET=target,DRAFT=None,_process=None,
                    PID_FILE=root/'server.pid',LOG_FILE=root/'server.log'), \
                 patch.object(gemma,'_managed_pid',return_value=None), \
                 patch.object(gemma,'_healthy',side_effect=health), \
                 patch.object(gemma.shutil,'which',return_value='/fake/llama-server'), \
                 patch.object(gemma.subprocess,'Popen') as launch:
                process=launch.return_value;process.pid=99;process.poll.return_value=None
                process.wait.side_effect=[subprocess.TimeoutExpired('server',1),None]
                with self.assertRaises(InterruptedError): gemma.ensure_server(cancelled=event)
                process.terminate.assert_called_once();process.kill.assert_called_once()
                self.assertEqual(process.wait.call_count,2)
                self.assertIsNone(gemma._process)
                self.assertFalse((root/'server.pid').exists())
                self.assertFalse(gemma._runtime_locked)

    def test_cancelled_image_prompt_cannot_start_model(self):
        event=threading.Event();event.set()
        with patch.object(gemma,'ensure_server') as start:
            with self.assertRaises(InterruptedError): images.compose_prompt('a blue square',[],cancelled=event)
            start.assert_not_called()

    def test_cancelled_image_handoff_returns_before_another_chat_releases_lock(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);worker=root/'unused-image-worker';worker.touch()
            event=threading.Event();entered=threading.Event();done=threading.Event();errors=[]
            def compose(*_args,**_kwargs): entered.set();return 'blue square'
            def action():
                try: images.generate_image('blue square',[],lambda _event:None,event)
                except BaseException as exc: errors.append(type(exc))
                finally: done.set()
            with patch.multiple(gemma,PID_FILE=root/'server.pid',_lock=threading.RLock(),_runtime_locked=False), \
                 patch.object(images,'WORKER',worker),patch.object(images,'compose_prompt',side_effect=compose), \
                 patch.object(gemma,'stop_server') as stop:
                thread=threading.Thread(target=action,daemon=True)
                try:
                    with gemma.exclusive_model_runtime():
                        thread.start();self.assertTrue(entered.wait(1));event.set()
                        self.assertTrue(done.wait(.3),'Cancelled image job blocked on active chat')
                        stop.assert_not_called()
                finally:
                    event.set();thread.join(timeout=1)
                self.assertFalse(thread.is_alive());self.assertEqual(errors,[InterruptedError])

    def test_native_log_latency_uses_matching_task_and_crosses_minute_boundary(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'server.log'
            path.write_text('0.59.001.000 W srv stop: cancel task, id_task = 76\n'
                '0.59.990.000 W srv stop: cancel task, id_task = 7\n'
                '1.00.015.500 I slot release: id 0 | task 7 | stop processing\n')
            self.assertAlmostEqual(native_interval(path,0,7),25.5)
            with self.assertRaises(ValueError): native_interval(path,0,76)
