"""Strict structured-response contracts before and after vendor decoding."""

import copy
import json
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import MagicMock

from inference_backends import litert_constraints as constraints
from inference_backends.litert_requests import chat
from inference_backends.litert_protocol import State, stream
from tests.test_litert_qualification import Chunk


def response_format():
    return {'type':'json_schema','json_schema':{'name':'receipt','strict':True,
        'schema':{'type':'object','properties':{
            'amount':{'type':['number','null']},'currency':{'type':'string','enum':['EUR']}},
            'required':['amount','currency'],'additionalProperties':False}}}


class ConstraintTest(unittest.TestCase):
    def test_valid_format_is_independent_and_request_is_not_mutated(self):
        value=response_format();before=copy.deepcopy(value)
        schema=constraints.schema(value);self.assertEqual(schema,value['json_schema']['schema'])
        schema['properties']['currency']['enum'].append('USD')
        self.assertEqual(value,before)
        request={'messages':[{'role':'user','content':'extract'}],'response_format':value}
        self.assertEqual(chat(request),request)

    def test_invalid_metadata_types_unknown_fields_and_limits_are_rejected(self):
        valid=response_format()
        for value in (None,True,{}, {'type':'text'},
                dict(valid,extra=True),{'type':'json_schema','json_schema':dict(valid['json_schema'],strict=1)},
                {'type':'json_schema','json_schema':dict(valid['json_schema'],name='')},
                {'type':'json_schema','json_schema':dict(valid['json_schema'],schema={'$ref':'https://example.test/schema'})}):
            with self.subTest(value=value),self.assertRaises(ValueError):constraints.schema(value)
        for change in ({'tools':[{'function':{'name':'x'}}]},
                       {'chat_template_kwargs':{'enable_thinking':True}}):
            with self.assertRaises(ValueError):chat({'messages':[{'role':'user','content':'x'}],
                'response_format':valid,**change})

    def test_schema_structure_cannot_silently_drop_or_loosen_fields(self):
        for change in ({'required':[]},{'required':['amount','amount','currency']},
                       {'additionalProperties':True},{'additionalProperties':0},
                       {'properties':{'amount':True}}, {'type':'array'},
                       {'oneOf':[{'type':'object'}]}):
            value=response_format();value['json_schema']['schema'].update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):constraints.schema(value)
        value=response_format();nested={'type':'string'}
        for _ in range(10):nested={'type':'array','items':nested,'maxItems':2}
        value['json_schema']['schema']['properties']['amount']=nested
        with self.assertRaises(ValueError):constraints.schema(value)

    def test_result_validation_rejects_fences_duplicates_nonfinite_and_wrong_values(self):
        schema=constraints.schema(response_format())
        for amount in (17,1.01,None):
            constraints.validate_result(json.dumps({'amount':amount,'currency':'EUR'}),schema)
        invalid=['```json\n{"amount":17,"currency":"EUR"}\n```',
            '{"amount":17,"amount":17,"currency":"EUR"}',
            '{"amount":NaN,"currency":"EUR"}', '{"amount":1e999,"currency":"EUR"}',
            '{"amount":true,"currency":"EUR"}', '{"amount":17,"currency":"euros"}',
            '{"amount":17}', '{"amount":17,"currency":"EUR","extra":1}', '[]']
        for value in invalid:
            with self.subTest(value=value),self.assertRaises(ValueError):constraints.validate_result(value,schema)

    def test_arrays_integer_boundaries_and_nested_objects_are_checked(self):
        value=response_format();value['json_schema']['schema']['properties']['amount']={
            'type':'array','items':{'type':'integer'},'minItems':1,'maxItems':2}
        schema=constraints.schema(value)
        constraints.validate_result('{"amount":[0,-1],"currency":"EUR"}',schema)
        for amount in ([],[1,2,3],[True],[1.0]):
            with self.assertRaises(ValueError):
                constraints.validate_result(json.dumps({'amount':amount,'currency':'EUR'}),schema)
        for maximum in (True,-1,129,1.0):
            changed=copy.deepcopy(value);changed['json_schema']['schema']['properties']['amount']['maxItems']=maximum
            with self.assertRaises(ValueError):constraints.schema(changed)

    def test_real_stream_contract_passes_constraints_and_validates_completion(self):
        lm=SimpleNamespace(Tool=object,SamplerConfig=lambda **kw:kw,ThinkingConfig=lambda **kw:kw,
            ConstrainedDecodingConfig=lambda **kw:kw,
            LiteRtLmConstraintProviderType=SimpleNamespace(LL_GUIDANCE='llguidance'),
            ResponseFormat=SimpleNamespace(json=lambda value:copy.deepcopy(value)))
        for text,reason,failed in [('{"amount":17,"currency":"EUR"}','stop',False),
                ('```json\n{"amount":17,"currency":"EUR"}\n```','stop',True),
                ('{"amount":17','max_tokens',False)]:
            engine=MagicMock();conversation=engine.create_conversation.return_value.__enter__.return_value
            conversation.send_message_stream.return_value=[Chunk(text),Chunk(finish_reason=reason)]
            conversation.get_benchmark_info.return_value=SimpleNamespace(last_decode_token_count=16,last_prefill_token_count=20)
            payload={'messages':[{'role':'user','content':'extract'}],
                'response_format':response_format(),'max_tokens':128};state=State();active={}
            if failed:
                with self.assertRaises(ValueError):list(stream(lm,engine,payload,state,threading.Event(),active))
            else:
                rows=list(stream(lm,engine,payload,state,threading.Event(),active))
                self.assertEqual(rows[-1]['choices'][0]['finish_reason'],'length' if reason=='max_tokens' else 'stop')
            self.assertFalse(state.busy);self.assertEqual(active,{})
            config=engine.create_conversation.call_args.kwargs['constrained_decoding_config']
            self.assertEqual(config,{'enable':True,'provider':'llguidance'})
            conversation.send_message_stream.assert_called_once_with(payload['messages'][0],
                response_format=response_format()['json_schema']['schema'])

    def test_explicit_json_object_is_syntax_only_without_silent_schema_weakening(self):
        schema=constraints.schema({'type':'json_object'})
        constraints.validate_result('{"arbitrary":[1,null,{"x":true}]}',schema)
        for value in ('[]','null','```json\n{}\n```','{"x":NaN}'):
            with self.assertRaises(ValueError):constraints.validate_result(value,schema)
        with self.assertRaises(ValueError):constraints.schema({'type':'json_object','schema':{}})

    def test_bad_constraints_reject_before_headers_or_vendor_creation(self):
        from tests.test_litert_http import HTTPTest
        invalid=response_format();invalid['json_schema']['schema']['additionalProperties']=True
        for value in (invalid,{'type':'json_object','extra':True}):
            handler=HTTPTest().handler('/v1/chat/completions',json.dumps({
                'messages':[{'role':'user','content':'extract'}], 'stream':True,
                'response_format':value}).encode())
            handler.do_POST();handler.send_response.assert_called_once_with(400)
            handler.server.engine.create_conversation.assert_not_called()

    def test_structured_cancel_closes_conversation_and_does_not_leave_state_busy(self):
        lm=SimpleNamespace(Tool=object,SamplerConfig=lambda **kw:kw,ThinkingConfig=lambda **kw:kw,
            ConstrainedDecodingConfig=lambda **kw:kw,
            LiteRtLmConstraintProviderType=SimpleNamespace(LL_GUIDANCE='llguidance'),
            ResponseFormat=SimpleNamespace(json=lambda value:value))
        engine=MagicMock();conversation=engine.create_conversation.return_value.__enter__.return_value
        conversation.send_message_stream.return_value=[Chunk('{"amount":'),Chunk('17}')]
        state=State();cancelled=threading.Event();active={}
        iterator=stream(lm,engine,{'messages':[{'role':'user','content':'extract'}],
            'response_format':response_format()},state,cancelled,active)
        next(iterator);cancelled.set()
        with self.assertRaises(InterruptedError):next(iterator)
        conversation.cancel_process.assert_called_once()
        self.assertFalse(state.busy);self.assertEqual(active,{})
