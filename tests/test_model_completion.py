"""Output limits and broken streams must never become completed answers."""

from contextlib import nullcontext
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import local_gemma as gemma
from inference_backends.litert_protocol import completion_reason


class CompletionTest(unittest.TestCase):
    def test_sdk_stop_is_normalised_using_actual_decode_count(self):
        def conversation(count):
            return SimpleNamespace(get_benchmark_info=lambda:SimpleNamespace(last_decode_token_count=count))
        self.assertEqual(completion_reason(conversation(3),'stop',16),'stop')
        self.assertEqual(completion_reason(conversation(16),'stop',16),'length')
        self.assertEqual(completion_reason(None,'max_tokens',16),'length')
        self.assertIsNone(completion_reason(None,None,16))
        for value in (0,-1,True,3.0,None):
            with self.subTest(value=value),self.assertRaises(RuntimeError):
                completion_reason(conversation(value),'stop',16)
        with self.assertRaises(RuntimeError):completion_reason(None,'unknown',16)

    def frame(self,content='',finish=None):
        return b'data: '+json.dumps({'choices':[{'delta':{'content':content},'finish_reason':finish}]}).encode()+b'\n'

    def test_partial_text_survives_but_length_error_and_missing_finish_fail(self):
        for suffix in (self.frame(finish='length'),b'data: {"error":"worker failed"}\n',b'data: [DONE]\n'):
            data=self.frame('PARTIAL')+suffix
            with (patch.object(gemma,'exclusive_model_runtime',lambda **kwargs:nullcontext()),
                  patch.object(gemma,'ensure_server'),patch.object(gemma,'_request',return_value=io.BytesIO(data))):
                iterator=gemma.chat('test',[{'role':'user','content':'fixture'}],stream=True)
                self.assertEqual(next(iterator)['message']['content'],'PARTIAL')
                with self.assertRaises(gemma.RequestError):list(iterator)

    def test_completed_stream_and_nonstream_incomplete_contract(self):
        data=self.frame('READY','stop')+b'data: [DONE]\n'
        with (patch.object(gemma,'exclusive_model_runtime',lambda **kwargs:nullcontext()),
              patch.object(gemma,'ensure_server'),patch.object(gemma,'_request',return_value=io.BytesIO(data))):
            self.assertEqual(list(gemma.chat('test',[{'role':'user','content':'fixture'}],stream=True)),
                             [{'message':{'content':'READY'}}])
        for finish in ('length',None):
            data=json.dumps({'choices':[{'message':{'content':'partial'},'finish_reason':finish}]}).encode()
            with (patch.object(gemma,'exclusive_model_runtime',lambda **kwargs:nullcontext()),
                  patch.object(gemma,'ensure_server'),patch.object(gemma,'_request',return_value=io.BytesIO(data))):
                with self.assertRaises(gemma.RequestError):
                    gemma.chat('test',[{'role':'user','content':'fixture'}])

    def test_unset_sdk_reply_budget_allows_long_answers_and_reports_usage(self):
        from unittest.mock import MagicMock
        import threading
        from inference_backends.litert_protocol import State, stream
        from tests.test_litert_qualification import Chunk
        lm=SimpleNamespace(Tool=object,SamplerConfig=lambda **kwargs:kwargs,ThinkingConfig=lambda **kwargs:kwargs)
        engine=MagicMock();conversation=engine.create_conversation.return_value.__enter__.return_value
        conversation.send_message_stream.return_value=[Chunk('answer'),Chunk(finish_reason='stop')]
        conversation.get_benchmark_info.return_value=SimpleNamespace(last_decode_token_count=700,last_prefill_token_count=100)
        rows=list(stream(lm,engine,{'messages':[{'role':'user','content':'fixture'}]},State(),threading.Event(),{}))
        budget=engine.create_conversation.call_args.kwargs['max_output_tokens']
        self.assertGreater(budget,512);self.assertLessEqual(budget,12288)
        self.assertEqual(rows[-1]['choices'][0]['finish_reason'],'stop')
        self.assertEqual(rows[-1]['usage'],{'completion_tokens':700,'prompt_tokens':100,'total_tokens':800})
