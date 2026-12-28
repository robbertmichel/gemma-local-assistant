"""Real-model fixture boundaries tested without starting or querying a model."""

from contextlib import contextmanager, ExitStack
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import local_gemma as gemma
from benchmarks import web_tunnel_live as live, web_tunnel_workflow as workflow


class LiveTunnelTest(unittest.TestCase):
    def test_idle_slot_evidence_rejects_missing_malformed_and_boolean_substitutes(self):
        for rows in (None,[],{},[{}],[{'is_processing':0}],[{'is_processing':'false'}],[None]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):live.idle_slots(rows)
        self.assertTrue(live.idle_slots([{'is_processing':False}]))
        self.assertFalse(live.idle_slots([{'is_processing':False},{'is_processing':True}]))

    def test_fixture_hooks_must_be_an_explicit_callable_pair(self):
        for kwargs in ({'runner':lambda:None},{'model_state':lambda:{}},
                       {'runner':False,'model_state':lambda:{}}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                with workflow.fixture(**kwargs):self.fail('Invalid hooks accepted')

    def test_inactive_native_and_busy_workers_are_never_loaded_or_replaced(self):
        for owned in (None,{'backend':'llama'}):
            with patch('inference_backends.routing.resident',return_value=owned),self.assertRaises(RuntimeError):
                with live.resident_fixture():self.fail('Unqualified resident accepted')
        owned={'backend':'litert','model':'synthetic.litertlm','pid':42}
        with patch('inference_backends.routing.resident',return_value=owned), \
                patch.object(gemma,'_healthy',return_value=True), \
                patch.object(gemma,'_request',return_value=io.BytesIO(b'[{"is_processing":true}]')), \
                patch.object(gemma,'ensure_server') as start,self.assertRaises(RuntimeError):
            try:
                with live.resident_fixture():self.fail('Busy model accepted')
            finally:start.assert_not_called()

    def test_count_actual_requests_preserve_payload_and_refuse_switch_or_thinking(self):
        owned={'backend':'litert','model':'synthetic.litertlm','pid':42}
        sent=[];hooks={}
        def request(path,payload=None,**kwargs):
            sent.append((path,payload))
            return io.BytesIO(json.dumps([{'is_processing':False}] if path=='/slots' else {}).encode())
        @contextmanager
        def fixture(**kwargs):hooks.update(kwargs);yield 12345
        with ExitStack() as stack:
            for name,value in [('inference_backends.routing.resident',lambda _:owned),
                    ('benchmarks.coding_compare_control.protected',lambda:{}),
                    ('helper_host.select_backend',lambda _:None),
                    ('benchmarks.web_tunnel_workflow.fixture',fixture)]:
                stack.enter_context(patch(name,value))
            stack.enter_context(patch.multiple(gemma,TARGET=Path(owned['model']),
                _healthy=lambda **_:True,_managed_pid=lambda **_:42,_request=request))
            with live.resident_fixture() as (port,report):
                self.assertEqual(port,12345)
                payload={'stream':True,'chat_template_kwargs':{'enable_thinking':False}}
                with gemma._request('/v1/chat/completions',payload):pass
                self.assertNotIn('max_tokens',payload)
                self.assertEqual(sent[-1][1]['max_tokens'],768)
                self.assertEqual(hooks['model_state'](),{'model_calls':1,'model_idle':True})
                for bad in (None,{},dict(payload,chat_template_kwargs={'enable_thinking':True})):
                    with self.assertRaises(ValueError):gemma._request('/v1/chat/completions',bad)
                with self.assertRaises(RuntimeError):gemma.ensure_server(vision=True)
                with self.assertRaises(ValueError):hooks['runner']('p',[],None,'v',False,lambda _:None)
                self.assertEqual(report['model_calls'],1)
            self.assertTrue(report['original_model_preserved'])
            self.assertTrue(report['private_settings_preserved'])
