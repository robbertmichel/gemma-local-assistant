"""Tool identity, multimodal ordering and private-channel boundaries."""

import base64
from contextlib import nullcontext
import io
import json
import unittest
from unittest.mock import patch

import local_gemma as gemma
from model_messages import has_images


def call(identifier,name='lookup',arguments=None):
    return {'id':identifier,'function':{'name':name,'arguments':arguments or {}}}


class MessageBoundaryTest(unittest.TestCase):
    def test_explicit_results_can_arrive_out_of_order_without_function_names(self):
        value={'name':'Nóra','note':'She said "not30". C:\\drafts\\note.txt {x}'}
        messages=[{'role':'assistant','tool_calls':[call('first',arguments=value),call('second')]},
                  {'role':'tool','tool_call_id':'second','content':'second result'},
                  {'role':'tool','tool_call_id':'first','content':'first result'}]
        original=json.dumps(messages)
        result=gemma._messages_for_api(messages)
        self.assertEqual([row['tool_call_id'] for row in result[1:]],['first','second'])
        self.assertEqual([row['content'] for row in result[1:]],['first result','second result'])
        self.assertEqual(json.loads(result[0]['tool_calls'][0]['function']['arguments']),value)
        self.assertEqual(json.dumps(messages),original)

    def test_unknown_duplicate_consumed_and_mismatched_ids_are_rejected(self):
        head={'role':'assistant','tool_calls':[call('one')]}
        good={'role':'tool','tool_call_id':'one','content':'ok'}
        histories=[
            [head,{'role':'tool','tool_call_id':'unknown'}],
            [head,good,good],
            [head,dict(good,tool_name='different')],
            [{'role':'assistant','tool_calls':[call('one'),call('one')]}],
            [head,{'role':'tool','tool_call_id':42}],
        ]
        for messages in histories:
            with self.subTest(messages=messages),self.assertRaises(gemma.RequestError):
                gemma._messages_for_api(messages)

    def test_legacy_named_results_keep_fifo_and_generated_ids(self):
        result=gemma._messages_for_api([
            {'role':'assistant','tool_calls':[call(None),call(None)]},
            {'role':'tool','tool_name':'lookup','content':'a'},
            {'role':'tool','tool_name':'lookup','content':'b'}])
        ids=[row['id'] for row in result[0]['tool_calls']]
        self.assertEqual(len(set(ids)),2)
        self.assertEqual([row['tool_call_id'] for row in result[1:]],ids)

    def test_images_precede_prompt_and_text_parts_do_not_select_vision(self):
        raw=b'synthetic-image';url='data:image/png;base64,dHdv'
        result=gemma._messages_for_api([{'role':'user','content':'Inspect both','images':[raw,url]}])
        parts=result[0]['content']
        self.assertEqual([row['type'] for row in parts],['image_url','image_url','text'])
        self.assertEqual(base64.b64decode(parts[0]['image_url']['url'].split(',')[1]),raw)
        self.assertEqual(parts[1]['image_url']['url'],url)
        self.assertTrue(has_images(result))
        text=gemma._messages_for_api([{'role':'user','content':[{'type':'text','text':'hello'}]}])
        self.assertFalse(has_images(text))

    def test_only_active_tool_turn_retains_reasoning(self):
        active=gemma._Message({'content':'','reasoning_content':'SYNTHETIC_ACTIVE',
                              'tool_calls':[call('new')]})
        old={'role':'assistant','reasoning_content':'SYNTHETIC_OLD','tool_calls':[call('old')]}
        messages=[{'role':'user','content':'old'},old,
                  {'role':'tool','tool_call_id':'old','content':'done'},
                  {'role':'assistant','content':'old final','reasoning_content':'SYNTHETIC_FINAL'},
                  {'role':'user','content':'next'},active,
                  {'role':'tool','tool_call_id':'new','content':'current result'}]
        result=gemma._messages_for_api(messages)
        self.assertNotIn('reasoning_content',result[1])
        self.assertNotIn('reasoning_content',result[3])
        self.assertEqual(result[5]['reasoning_content'],'SYNTHETIC_ACTIVE')
        ordinary=gemma._Message({'content':'visible','reasoning_content':'SYNTHETIC_PRIVATE'})
        self.assertNotIn('reasoning_content',ordinary.model_dump())
        self.assertEqual(ordinary.content,'visible')

    def test_text_part_chat_stays_text_and_stream_never_emits_reasoning(self):
        frames=[{'choices':[{'delta':{'reasoning_content':'SYNTHETIC_PRIVATE'}}]},
                {'choices':[{'delta':{'content':'Final'},'finish_reason':'stop'}]}]
        body=b''.join(b'data: '+json.dumps(frame).encode()+b'\n' for frame in frames)+b'data: [DONE]\n'
        with patch.object(gemma,'exclusive_model_runtime',return_value=nullcontext()), \
             patch.object(gemma,'ensure_server') as ensure, \
             patch.object(gemma,'_request',return_value=io.BytesIO(body)) as request:
            chunks=list(gemma.chat('installed',[{'role':'user','content':[{'type':'text','text':'hello'}]}],stream=True))
        self.assertEqual(chunks,[{'message':{'content':'Final'}}])
        self.assertFalse(ensure.call_args.kwargs['vision'])
        self.assertEqual(request.call_args.args[1]['chat_template_kwargs'],{'enable_thinking':False})

    def test_partial_result_block_cannot_be_sent_as_a_complete_continuation(self):
        messages=[{'role':'assistant','tool_calls':[call('first'),call('second')]},
                  {'role':'tool','tool_call_id':'second','content':'second result'}]
        with self.assertRaisesRegex(gemma.RequestError,'Missing tool results'):
            gemma._messages_for_api(messages)

    def test_reused_ids_in_later_turn_do_not_change_earlier_result_order(self):
        first=[{'role':'assistant','tool_calls':[call('a'),call('b')]},
               {'role':'tool','tool_call_id':'b','content':'b1'},
               {'role':'tool','tool_call_id':'a','content':'a1'}]
        later=[{'role':'user','content':'next'},
               {'role':'assistant','tool_calls':[call('b'),call('c')]},
               {'role':'tool','tool_call_id':'c','content':'c2'},
               {'role':'tool','tool_call_id':'b','content':'b2'}]
        result=gemma._messages_for_api(first+later)
        self.assertEqual([row['content'] for row in result if row['role']=='tool'],['a1','b1','b2','c2'])
