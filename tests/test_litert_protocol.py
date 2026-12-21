"""Experimental application bridge cancellation, image and ownership contracts."""

import base64
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock,patch

from benchmarks import litert_protocol as protocol
from benchmarks import litert_app_runtime as runtime
from tests.test_litert_qualification import Chunk


class ProtocolTest(unittest.TestCase):
    def test_inline_images_convert_without_mutation_or_arbitrary_file_access(self):
        blob=base64.b64encode(b'PNG fixture').decode()
        history=[{'role':'user','content':[{'type':'image_url','image_url':{'url':'data:image/png;base64,'+blob}}]}]
        self.assertEqual(protocol.wire_messages(history)[0]['content'],[{'type':'image','blob':blob}])
        self.assertIn('image_url',history[0]['content'][0])
        for content in ([{'type':'image','path':'/private/fixture'}],
                        [{'type':'image_url','image_url':{'url':'https://example.test/image.png'}}]):
            with self.assertRaises(ValueError):protocol.wire_messages([{'role':'user','content':content}])

    def test_disconnect_cancels_only_its_active_sdk_conversation(self):
        lm=SimpleNamespace(Tool=object,SamplerConfig=lambda **kw:kw,ThinkingConfig=lambda **kw:kw)
        engine=MagicMock();conversation=engine.create_conversation.return_value
        conversation.__enter__.return_value=conversation
        conversation.send_message_stream.return_value=[Chunk('one'),Chunk('two'),Chunk(finish_reason='stop')]
        state=protocol.State();cancelled=threading.Event();active={}
        iterator=protocol.stream(lm,engine,{'messages':[{'role':'user','content':'synthetic'}]},state,cancelled,active)
        self.assertEqual(next(iterator)['choices'][0]['delta']['content'],'one')
        self.assertTrue(state.slots()[0]['is_processing'])
        cancelled.set()
        with self.assertRaises(InterruptedError):next(iterator)
        conversation.cancel_process.assert_called_once()
        self.assertFalse(state.busy);self.assertNotIn('conversation',active)
        self.assertFalse(engine.create_conversation.call_args.kwargs['automatic_tool_calling'])

    def test_cancelled_waiter_leaves_the_running_conversation_owned(self):
        state=protocol.State();state.lock.acquire();state.busy=True
        cancelled=threading.Event();cancelled.set();engine=MagicMock()
        try:
            with self.assertRaises(InterruptedError):next(protocol.stream(None,engine,
                {'messages':[{'role':'user','content':'synthetic'}]},state,cancelled,{}))
            self.assertTrue(state.busy);engine.create_conversation.assert_not_called()
        finally:state.lock.release()

    def test_only_owned_pid_and_asset_are_recognised_for_both_modalities(self):
        process=MagicMock();process.poll.return_value=None;process.pid=123;process.args=runtime.command()
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(runtime.gemma,'_managed_pid',return_value=None), \
             patch.object(runtime.gemma,'_process',process), \
             patch.object(runtime.gemma,'PID_FILE',Path(temporary)/'server.pid'):
            runtime.gemma.PID_FILE.write_text('123')
            with runtime.configured():
                self.assertEqual(runtime.gemma._managed_pid(vision=False),123)
                self.assertEqual(runtime.gemma._managed_pid(vision=True),123)
                runtime.gemma.PID_FILE.write_text('456')
                self.assertIsNone(runtime.gemma._managed_pid())

    def test_wire_thinking_switch_and_output_budget_reach_sdk(self):
        lm=SimpleNamespace(Tool=object,SamplerConfig=lambda **kw:kw,ThinkingConfig=lambda **kw:kw)
        for thinking in (True,False):
            engine=MagicMock();conversation=engine.create_conversation.return_value
            conversation.__enter__.return_value=conversation
            conversation.send_message_stream.return_value=[Chunk('code'),Chunk(finish_reason='max_tokens')]
            payload={'messages':[{'role':'user','content':'synthetic'}],'max_tokens':12288,
                     'chat_template_kwargs':{'enable_thinking':thinking}}
            events=list(protocol.stream(lm,engine,payload,protocol.State(),threading.Event(),{}))
            settings=engine.create_conversation.call_args.kwargs
            self.assertEqual(settings['thinking_config']['enable_thinking'],thinking)
            self.assertEqual(settings['max_output_tokens'],12288)
            self.assertEqual(events[-1]['choices'][0]['finish_reason'],'length')
