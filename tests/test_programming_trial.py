"""Programming experiments preserve template controls and owner wait budgets."""

from pathlib import Path
import unittest
from unittest.mock import MagicMock,patch

from benchmarks import programming_trial as trial


class ProgrammingTrialTest(unittest.TestCase):
    def test_candidate_uses_four_loops_and_current_official_template(self):
        value=trial.native_command(Path('/synthetic/bf16.gguf'),'last_loop',8192)
        self.assertIn('dory.num_loops=int:4,dory.recurrent_kv_cache_mode=str:last_loop',value)
        self.assertEqual(value[value.index('--ctx-size')+1],'8192')
        self.assertTrue(value[value.index('--chat-template-file')+1].endswith('/inputs/chat_template.jinja'))
        with self.assertRaises(ValueError):trial.native_command(Path('/synthetic/model'),'per_loop',262144)

    def test_deadline_is_failure_without_executing_partial_code(self):
        runtime=MagicMock();runtime.snapshot.return_value={'process':{'user_cpu_seconds':0,'system_cpu_seconds':0}}
        runtime.get.return_value=[{'is_processing':False}]
        for identifier,budget in [('merge-ranges',120),('invoice-cents',300)]:
            with patch.object(trial,'probe',side_effect=InterruptedError),patch.object(trial,'evaluate') as evaluate:
                result=trial.generate(runtime,{'id':identifier,'prompt':'synthetic'},False)
            self.assertEqual(result['evaluation']['status'],'response_deadline')
            self.assertEqual(result['response_budget_seconds'],budget)
            self.assertFalse(result['evaluation']['passed']);evaluate.assert_not_called()

    def test_extended_thinking_budget_and_output_cap_reach_probe(self):
        runtime=MagicMock();runtime.snapshot.return_value={'process':{'user_cpu_seconds':0,'system_cpu_seconds':0}}
        runtime.get.return_value=[{'is_processing':False}]
        answer={'hidden_reasoning':'synthetic reasoning','finish_reason':'stop','tool_calls':[],
                'answer':'synthetic code','wall_ms':1}
        with patch.object(trial,'probe',return_value=answer) as probe, \
             patch.object(trial,'evaluate',return_value={'passed':True}), \
             patch.object(trial.threading,'Timer') as timer:
            row=trial.generate(runtime,{'id':'merge-ranges','prompt':'synthetic'},True,
                               response_seconds=600,max_tokens=6144)
        self.assertEqual(timer.call_args.args[0],600)
        self.assertEqual(probe.call_args.kwargs['sampling'],
                         {'max_tokens':6144,'chat_template_kwargs':{'enable_thinking':True}})
        self.assertEqual(row['private_reasoning_characters'],19)
        self.assertEqual(row['response_budget_seconds'],600)
        self.assertTrue(row['evaluation']['passed']);self.assertNotIn('hidden_reasoning',row)

    def test_extended_runtime_preserves_swap_guard_and_bounds_deadline(self):
        from benchmarks import inference_runtime as module
        for swap,now,reason in [(257*1024**2,1,'Host swap grew >256MiB'),
                                (0,1921,'1920-second deadline')]:
            runtime=object.__new__(module.Runtime)
            runtime.finished=MagicMock();runtime.finished.wait.return_value=False
            runtime.swap_peak=runtime.swap_before=0;runtime.started=0
            runtime.deadline_seconds=1920;runtime.reason=None
            with patch.object(module,'swap_bytes',return_value=swap), \
                 patch.object(module.time,'monotonic',return_value=now), \
                 patch.object(module.gemma,'_process',None):runtime._guard()
            self.assertEqual(runtime.reason,reason)
        with self.assertRaises(ValueError):module.Runtime(deadline_seconds=3601)
