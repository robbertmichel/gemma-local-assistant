"""SDK probes preserve tool ownership, channels, deadlines and context budgets."""

import dataclasses
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

from benchmarks import litert_qualification as trial


@dataclasses.dataclass
class Chunk:
    text: str=''
    finish_reason: str | None=None
    channels: dict=dataclasses.field(default_factory=dict)
    tool_calls: list=dataclasses.field(default_factory=list)
    def __str__(self):return self.text


@dataclasses.dataclass
class Stats:
    tokens: int=1


class LiteRtQualificationTest(unittest.TestCase):
    def setup_engine(self,chunks):
        conversation=MagicMock();conversation.__enter__.return_value=conversation
        conversation.send_message_stream.return_value=chunks
        conversation.get_benchmark_info.return_value=Stats();conversation.token_count=16
        engine=MagicMock();engine.create_conversation.return_value=conversation
        lm=SimpleNamespace(Tool=object,SamplerConfig=lambda **kw:kw,ThinkingConfig=lambda **kw:kw)
        return lm,engine,conversation

    def test_strict_success_requires_completed_output_without_hidden_channel(self):
        case={'id':'ready','messages':[{'role':'user','content':'synthetic'}],'expected_text':'READY'}
        for finish,channels,passed in [('stop',{},True),('max_tokens',{},False),('stop',{'analysis':'private'},False)]:
            lm,engine,conversation=self.setup_engine([Chunk('READY',channels=channels),Chunk(finish_reason=finish)])
            row=trial.infer(lm,engine,case)
            self.assertEqual(row['passed'],passed)
            options=engine.create_conversation.call_args.kwargs
            self.assertFalse(options['automatic_tool_calling'])
            self.assertFalse(options['thinking_config']['enable_thinking'])
            self.assertEqual(row['answer'],'READY')
            self.assertNotIn('private',row.values())

    def test_stop_calls_cancel_at_first_content(self):
        lm,engine,conversation=self.setup_engine([Chunk('one'),Chunk('two'),Chunk(finish_reason='stop')])
        row=trial.infer(lm,engine,{'id':'cancel','messages':[{'role':'user','content':'synthetic'}]},cancel_first=True)
        conversation.cancel_process.assert_called_once()
        self.assertIsNotNone(row['cancel_to_return_ms'])
        self.assertFalse(row['deadline_reached'])

    def test_tools_are_stubs_and_history_ids_are_preserved(self):
        lm=SimpleNamespace(Tool=object)
        with self.assertRaises(RuntimeError):trial.stub(lm,{'synthetic':True}).execute({})
        case={'id':'tool-result','messages':[{'role':'assistant','tool_calls':[
            {'id':'callA','function':{'name':'get_total','arguments':'{}'}}]},
            {'role':'tool','tool_call_id':'callA','content':'synthetic'}]}
        self.assertEqual(trial.payload(case,200),case['messages'])
        self.assertEqual(trial.definitions(case)[0]['function']['name'],'get_total')

    def test_near_capacity_reserves_response_and_template_space(self):
        engine=SimpleNamespace(tokenize=lambda text:list(text))
        case=trial.near_capacity(engine,8192)
        self.assertLessEqual(case['input_text_tokens'],8192-512)
        self.assertGreater(case['input_text_tokens'],8192-530)
        self.assertTrue(case['messages'][0]['content'].startswith('Archive receipt: NORA-13.'))

    def test_typed_tool_results_keep_call_identity_in_both_arrival_orders(self):
        cases=trial.parallel_tools()
        first=trial.sdk_messages(cases[0]['messages'])
        second=trial.sdk_messages(cases[1]['messages'])
        self.assertEqual(first,second)
        results=[message['content'][0]['response'] for message in first if message['role']=='tool']
        self.assertEqual(results,[{'count':7},{'count':19}])
        bad=[{'role':'tool','tool_call_id':'unknown','content':'synthetic'}]
        with self.assertRaises(ValueError):trial.sdk_messages(bad)

    def test_missing_provider_id_is_explicitly_assigned_by_host(self):
        call=SimpleNamespace(id=None,name='record_amount',arguments={'name':'Nora','euros':13,'note':'exact'})
        lm,engine,conversation=self.setup_engine([Chunk(tool_calls=[call]),Chunk(finish_reason='stop')])
        case={'id':'tool','tool':True,'messages':[{'role':'user','content':'synthetic'}],
              'expected_tool':{'name':'record_amount','arguments':call.arguments}}
        result=trial.infer(lm,engine,case)
        self.assertTrue(result['passed'])
        self.assertEqual(result['tool_calls'][0]['id'],'host_tool_0')
        self.assertIsNone(result['tool_calls'][0]['provider_id'])
        self.assertFalse(engine.create_conversation.call_args.kwargs['automatic_tool_calling'])

    def test_native_baseline_preserves_a_guard_triggered_during_shutdown(self):
        import json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from benchmarks import native_qualification as native
        runtime=MagicMock();runtime.__enter__.return_value=runtime
        runtime.start.return_value={'ready_ms':1};runtime.reason='cleanup swap guard'
        runtime.summary.return_value={'guard_stop_reason':runtime.reason}
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(native.gemma,'_managed_pid',return_value=None), \
             patch.object(native,'Runtime',return_value=runtime), \
             patch.object(native,'cases',return_value=[]), \
             patch.object(native,'calibrate_cpu',return_value={}), \
             patch.object(native,'Job'),patch.object(native,'wait_busy',return_value={}), \
             patch.object(native,'stop_job',return_value={}), \
             patch.object(native,'recover',return_value={}), \
             patch.object(native,'speech_smoke',return_value={}):
            path=Path(temporary)/'result.json'
            with self.assertRaisesRegex(RuntimeError,'cleanup swap guard'):native.run(path,200)
            report=json.loads(path.read_text())
            self.assertEqual(report['status'],'failed')
            self.assertEqual(report['resources']['guard_stop_reason'],'cleanup swap guard')
