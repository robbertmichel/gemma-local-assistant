"""Isolated diagnostics preserve SDK policy, locks and production boundaries."""
import copy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,MagicMock,patch

from benchmarks import gemma_sdk_diagnostics as trial
from benchmarks import gemma_sdk_server as wire
from inference_backends.litert_protocol import State


class GemmaSDKDiagnosticsTest(unittest.TestCase):
    def request(self,thinking=False):
        return dict(messages=[dict(role='system',content='rules'),
            dict(role='user',content='code')],
            chat_template_kwargs={'enable_thinking':thinking})

    def engine(self):
        engine=MagicMock();conversation=engine.create_conversation.return_value.__enter__.return_value
        conversation.render_message_to_string.return_value='rules code'
        return engine,conversation

    def test_exact_thinking_and_complete_actual_render_without_tools_execution(self):
        for thinking in (False,True):
            lm=Mock();engine,conversation=self.engine();state=State()
            request=self.request(thinking);before=copy.deepcopy(request)
            result=trial.budget_request(lm,engine,state,'/apply-template',request)
            self.assertEqual(result,{'prompt':'rules code'});self.assertEqual(request,before)
            lm.ThinkingConfig.assert_called_once_with(enable_thinking=thinking)
            options=engine.create_conversation.call_args.kwargs
            self.assertFalse(options['automatic_tool_calling']);self.assertEqual(options['max_output_tokens'],1)
            conversation.send_message_stream.assert_not_called();self.assertFalse(state.lock.locked())

    def test_missing_context_render_failure_and_busy_release(self):
        engine,conversation=self.engine();state=State()
        for value in ('code',None):
            conversation.render_message_to_string.return_value=value
            with self.assertRaises(RuntimeError):
                trial.budget_request(Mock(),engine,state,'/apply-template',self.request())
            self.assertFalse(state.lock.locked())
        state=Mock();state.lock.acquire.return_value=False
        with self.assertRaises(RuntimeError):
            trial.budget_request(Mock(),engine,state,'/apply-template',self.request())
        state.lock.release.assert_not_called()

    def test_invalid_request_never_creates_conversation(self):
        for path,request in (('/unknown',self.request()),
                ('/apply-template',dict(self.request(),unknown=True)),
                ('/apply-template',dict(self.request(),chat_template_kwargs={'enable_thinking':1})),
                ('/apply-template',dict(messages=[dict(role='assistant',content='code')]))):
            engine=Mock()
            with self.subTest(path=path,request=request),self.assertRaises(ValueError):
                trial.budget_request(Mock(),engine,State(),path,request)
            engine.create_conversation.assert_not_called()

    def test_tokenize_exact_controls_and_no_mutation(self):
        request=dict(content='code',add_special=True,parse_special=True);before=request.copy()
        engine=Mock();engine.tokenize.return_value=[1,2]
        self.assertEqual(trial.budget_request(Mock(),engine,State(),'/tokenize',request),{'tokens':[1,2]})
        self.assertEqual(request,before)
        for value in (1,False,None):
            with self.assertRaises(ValueError):
                trial.budget_request(Mock(),engine,State(),'/tokenize',dict(request,add_special=value))

    def test_sdk_payload_drops_only_unsupported_stream_options(self):
        case=self.request();before=copy.deepcopy(case)
        body=json.loads(trial.payload(case,'unused','low',6144))
        self.assertNotIn('stream_options',body);self.assertTrue(body['stream'])
        self.assertEqual(body['max_tokens'],6144);self.assertTrue(body['chat_template_kwargs']['enable_thinking'])
        self.assertEqual(case,before)

    def test_numeric_metrics_missing_is_unavailable_not_fabricated(self):
        for value in (10,None,True,float('nan'),-1,2.5):
            conversation=Mock();conversation.get_benchmark_info.return_value=SimpleNamespace(
                last_decode_token_count=value)
            frame=dict(choices=[dict(delta={},finish_reason='stop')]);before=copy.deepcopy(frame)
            def source():yield frame
            iterator=source()
            with patch.object(wire,'_stream',return_value=iterator):
                result=trial.stream(None,None,None,None,None,{'conversation':conversation})
                if value is not None and (type(value) is not int or value<0):
                    with self.assertRaises(ValueError):list(result)
                else:
                    row=list(result)[0]
                    self.assertIs(row['metrics']['speculative_token_counters_available'],False)
                    self.assertEqual(row['metrics']['litert_benchmark']['last_decode_token_count'],value)
            self.assertEqual(frame,before);self.assertIsNone(iterator.gi_frame)

    def test_scoped_backend_policy_and_owned_pid_are_restored(self):
        original_command=trial.gemma._server_command;original_payload=trial.gemma_thinking.payload
        child=Mock(pid=321,args=['python','-m',trial.MODULE,'--model',str(trial.ASSET)])
        child.poll.return_value=None
        with patch.object(trial.gemma,'_process',child), \
                patch.object(trial.gemma.PID_FILE.__class__,'read_text',return_value='321'):
            with trial.configured(dict(thinking=False,context=16384,backend='litert')):
                self.assertEqual(trial.gemma._managed_pid(trial.ASSET),321)
                self.assertIn(trial.MODULE,trial.gemma._server_command())
                self.assertIn('--ringbuffers-local-attention',trial.gemma._server_command())
                self.assertIs(trial.gemma_thinking.payload,trial.payload)
        self.assertIs(trial.gemma._server_command,original_command)
        self.assertIs(trial.gemma_thinking.payload,original_payload)
        for changes in (dict(thinking=1),dict(context=True),dict(context=8192),dict(extra=1),dict(backend='native')):
            options=dict(thinking=False,context=16384,backend='litert');options.update(changes)
            with self.assertRaises(ValueError):
                with trial.configured(options):self.fail('Invalid policy admitted')
