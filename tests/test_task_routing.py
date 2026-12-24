"""Task intent, scoped metadata and serialized shared-worker lifecycle."""

from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock,patch

import local_gemma as gemma
from inference_backends import routing
from model_profiles import MEDIUM


class TaskRoutingTest(unittest.TestCase):
    def enabled(self):
        return patch.object(routing,'setting',side_effect=lambda section,key:'litert' if key=='work_backend' else 'llama')

    def runtime(self,stack):
        temporary=stack.enter_context(tempfile.TemporaryDirectory())
        native=MEDIUM;sdk=replace(native,files=('candidate.litertlm',),draft=None,projector='candidate.litertlm')
        stack.enter_context(self.enabled())
        stack.enter_context(patch.object(routing,'active_profile',return_value=native))
        stack.enter_context(patch.object(routing.selection,'profile',side_effect=lambda p,backend:sdk if backend=='litert' else native))
        stack.enter_context(patch.multiple(gemma,PROFILE=native,TARGET=native.target,
            DRAFT=native.directory/native.draft,MMPROJ=native.directory/native.projector,
            PID_FILE=Path(temporary)/'server.pid',_lock=threading.RLock(),_runtime_locked=False))
        return native,sdk

    def test_explicit_work_and_context_use_litert_conversation_and_literals_use_native(self):
        with self.enabled():
            for prompt in ('Write a Python function.','Check this bookkeeping.','Review the document.','Fix this code.'):
                self.assertEqual(routing.decision(prompt),'litert')
            for prompt in ('Hello Gemma.','How are you?','Please say "coding".'):
                self.assertEqual(routing.decision(prompt),'llama')
            self.assertEqual(routing.decision('Read this',path='/synthetic/a.pdf'),'litert')
            self.assertEqual(routing.decision('Read this',work=True),'litert')
            history=[{'role':'system','content':'You write code.'},{'role':'user','content':'Hello'}]
            self.assertEqual(routing.decision('What about tomorrow?',history=history),'llama')
            history.append({'role':'user','content':'Write code.'})
            for text in ('Try again.','Please try again.','It still fails.','That didn’t work.',
                         'Can you fix it?','OK','Why?'):
                self.assertEqual(routing.decision(text,history=history),'litert',text)
            self.assertEqual(routing.decision('How are you?',history=history),'llama')
            self.assertEqual(routing.decision('Hello\n\nSpeech-recognition evidence for this request: code'),'llama')
        with patch.object(routing,'setting',return_value=''):
            self.assertIsNone(routing.decision('Write code.',work=True))

    def test_scope_restores_native_metadata_and_context_after_failure_without_replay(self):
        with ExitStack() as stack:
            native,sdk=self.runtime(stack)
            with self.assertRaisesRegex(RuntimeError,'original failure'):
                with routing.scope(work=True):
                    self.assertEqual(gemma.TARGET,sdk.target)
                    self.assertIsNone(gemma.DRAFT)
                    self.assertEqual(routing.current(),'litert')
                    raise RuntimeError('original failure')
            self.assertEqual(gemma.TARGET,native.target)
            self.assertIsNone(routing.current())

    def test_attach_only_refuses_an_inactive_service_before_loading(self):
        with ExitStack() as stack:
            native,_=self.runtime(stack)
            stack.enter_context(patch.object(routing,'resident',return_value=None))
            ensure=stack.enter_context(patch.object(gemma,'ensure_server'))
            with self.assertRaisesRegex(RuntimeError,'inactive model'):
                with routing.scope(work=True,attach_only=True):self.fail('inactive')
            ensure.assert_not_called();self.assertEqual(gemma.TARGET,native.target)

    def test_stream_scope_is_lazy_and_restores_after_cancellation(self):
        with ExitStack() as stack:
            native,sdk=self.runtime(stack)
            stack.enter_context(patch.object(gemma,'setting',return_value='litert'))
            calls=[]
            def answer(**kwargs):
                calls.append(gemma.TARGET)
                yield {'message':{'content':'partial'}}
                raise InterruptedError('Stopped')
            stack.enter_context(patch.object(gemma,'_chat',side_effect=answer))
            stream=gemma.chat('test',[{'role':'user','content':'Write code.'}],stream=True)
            self.assertEqual(gemma.TARGET,native.target)
            self.assertEqual(next(stream)['message']['content'],'partial')
            self.assertEqual(gemma.TARGET,sdk.target)
            with self.assertRaises(InterruptedError):next(stream)
            self.assertEqual(gemma.TARGET,native.target);self.assertIsNone(routing.current())
            self.assertEqual(calls,[sdk.target])

    def test_shared_runtime_survives_client_exit_but_explicit_stop_finds_sdk(self):
        with patch.object(gemma,'setting',return_value='litert'), \
             patch.object(gemma,'_process',None),patch.object(gemma,'stop_server') as stop:
            gemma._on_exit();stop.assert_not_called()
        candidate=gemma.backend_selection.target()
        with patch.object(gemma,'setting',return_value='litert'), \
             patch.object(gemma,'_managed_pid',side_effect=[None,123,None,None]), \
             patch.object(gemma,'_process',None),patch.object(gemma.os,'kill') as kill, \
             patch.object(gemma,'PID_FILE') as pid_file:
            gemma.stop_server()
            kill.assert_called_once_with(123,gemma.signal.SIGTERM)
            pid_file.unlink.assert_called_once_with(missing_ok=True)

    def test_task_lease_serializes_other_threads_until_metadata_is_restored(self):
        with ExitStack() as stack:
            native,_=self.runtime(stack)
            entered=threading.Event();finished=threading.Event();seen=[]
            def other():
                entered.set()
                with routing.scope('Hello'):
                    seen.append(gemma.TARGET)
                finished.set()
            with routing.scope(work=True):
                thread=threading.Thread(target=other);thread.start()
                self.assertTrue(entered.wait(1));self.assertFalse(finished.wait(.02))
            thread.join(timeout=1);self.assertFalse(thread.is_alive())
            self.assertEqual(seen,[native.target]);self.assertEqual(gemma.TARGET,native.target)

    def test_message_task_ignores_system_and_tool_text_but_preserves_user_images(self):
        messages=[{'role':'system','content':'Always code.'},{'role':'user','content':'Hello'},
                  {'role':'tool','content':'filename.py'}]
        self.assertEqual(routing.message_task(messages),('Hello',None,messages[:1]))
        messages.append({'role':'user','content':[{'type':'text','text':'Read this'},
            {'type':'image_url','image_url':{'url':'data:image/png;base64,AAAA'}}]})
        prompt,path,history=routing.message_task(messages)
        self.assertEqual(prompt,'Read this');self.assertEqual(path,'image')
        self.assertEqual(history,messages[:-1]);self.assertEqual(len(messages),4)

    def test_disconnect_health_probe_is_unhealthy_but_cancellation_is_not_swallowed(self):
        for error in (ConnectionResetError('closed'),ConnectionRefusedError('closed'),
                      ConnectionAbortedError('closed'),BrokenPipeError('closed')):
            with self.subTest(error=type(error).__name__),patch.object(gemma,'_request',side_effect=error):
                self.assertFalse(gemma._healthy())
        with patch.object(gemma,'_request',side_effect=InterruptedError('Cancelled')):
            with self.assertRaises(InterruptedError):gemma._healthy()

    def test_only_shared_production_workers_detach_from_short_lived_clients(self):
        for work,detach,expected in [('litert',True,True),('litert',False,False),('',True,False)]:
            with self.subTest(work=work,detach=detach),tempfile.TemporaryDirectory() as name:
                root=Path(name);target=root/'native.gguf';target.touch()
                with patch.multiple(gemma,TARGET=target,DRAFT=None,MMPROJ=None,_process=None,
                        _detach_shared_worker=detach,PID_FILE=root/'server.pid',LOG_FILE=root/'server.log'), \
                     patch.object(gemma,'setting',return_value=work), \
                     patch.object(gemma,'_managed_pid',return_value=None), \
                     patch.object(gemma,'_healthy',side_effect=[False,True]), \
                     patch.object(gemma,'_server_command',return_value=['fake-server','--port','18082']), \
                     patch.object(gemma.shutil,'which',return_value='/synthetic/fake-server'), \
                     patch.object(gemma.subprocess,'Popen') as launch:
                    launch.return_value.pid=42;launch.return_value.poll.return_value=None
                    gemma.ensure_server()
                    self.assertEqual(launch.call_args.kwargs.get('start_new_session',False),expected)

    def test_benchmark_runtime_disables_detachment_and_restores_production_policy(self):
        from benchmarks import inference_runtime
        original=gemma._detach_shared_worker
        with tempfile.TemporaryDirectory() as name,patch.object(inference_runtime,'ROOT',Path(name)), \
             patch.object(inference_runtime,'swap_bytes',return_value=0), \
             patch.object(inference_runtime.socket,'socket') as sock, \
             patch.object(inference_runtime.Runtime,'stop'):
            sock.return_value.__enter__.return_value.getsockname.return_value=('127.0.0.1',12345)
            with inference_runtime.Runtime():self.assertFalse(gemma._detach_shared_worker)
        self.assertEqual(gemma._detach_shared_worker,original)
