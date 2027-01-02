"""Frozen Native ablation boundaries; no models, sockets or code execution."""
import copy
import json
import unittest
from unittest.mock import Mock,patch
from benchmarks import gemma_thinking as trial


class GemmaThinkingTest(unittest.TestCase):
    def command(self):
        return ['llama-server','--model','target.gguf','--spec-type','draft-mtp',
            '--spec-draft-model','draft.gguf','--spec-draft-n-max','2','--spec-draft-ngl','all',
            '--ctx-size','16384','--flash-attn','on','--batch-size','256','--ubatch-size','256',
            '--cache-ram','0']

    def test_explicit_matrix_flags_keep_kv_precision_and_inputs_independent(self):
        original=self.command();before=copy.deepcopy(original)
        for draft in (0,1,2,4):
            for thinking in (False,True):
                result=trial.command(original,trial.policy(draft,thinking))
                self.assertEqual('--spec-type' in result,draft!=0)
                for flag in ('--cache-type-k','--cache-type-v'):
                    self.assertEqual(result.count(flag),1)
                    self.assertEqual(result[result.index(flag)+1],'f16')
                if draft:self.assertEqual(result[result.index('--spec-draft-n-max')+1],str(draft))
                self.assertEqual(result[result.index('--reasoning')+1],'on' if thinking else 'off')
                result.append('changed')
        self.assertEqual(original,before)

    def test_missing_duplicate_and_changed_fixed_flags_fail(self):
        for flag in ('--ctx-size','--flash-attn','--batch-size','--ubatch-size','--spec-draft-model'):
            broken=self.command();i=broken.index(flag);del broken[i:i+2]
            with self.subTest(flag=flag),self.assertRaises(ValueError):
                trial.command(broken,trial.policy(2,True))
        with self.assertRaises(ValueError):
            trial.command(self.command()+['--spec-type','draft-mtp'],trial.policy(0,False))
        old=self.command()+['--cache-type-k','q8_0','--cache-type-v','q8_0']
        fixed=trial.command(old,trial.policy(0,False))
        self.assertNotIn('q8_0',fixed)

    def test_policy_rejects_bool_integer_coercion_unknown_values_and_unrelated_budgets(self):
        for kwargs in (dict(draft=True),dict(draft=3),dict(thinking=1),dict(budget=True),
                       dict(budget=0),dict(context=True),dict(context=4096)):
            values=dict(draft=2,thinking=True);values.update(kwargs)
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):trial.policy(**values)
        with self.assertRaises(ValueError):trial.policy(2,False,512)
        for budget in (-1,512,1024,1536):self.assertEqual(trial.policy(2,True,budget)['budget'],budget)

    def test_wire_payload_changes_only_thinking_and_keeps_case_unmodified(self):
        case=dict(messages=[dict(role='user',content='code')],tools=[dict(type='function')])
        before=copy.deepcopy(case)
        off=json.loads(trial.payload(case,'unused','none',6144))
        on=json.loads(trial.payload(case,'unused','low',6144))
        self.assertFalse(off.pop('chat_template_kwargs')['enable_thinking'])
        self.assertTrue(on.pop('chat_template_kwargs')['enable_thinking'])
        self.assertEqual(off,on);self.assertEqual(case,before)
        self.assertNotIn('reasoning_effort',on)
        for effort,tokens in (('high',6144),('low',True),('none',6145)):
            with self.assertRaises(ValueError):trial.payload(case,'unused',effort,tokens)

    def test_stream_counts_reasoning_separately_and_copies_native_metrics(self):
        row=dict(answer='',reasoning_characters=0,first_content_or_tool_ms=None)
        raw=dict(timings={'draft_n':4},choices=[dict(delta={'reasoning_content':'hidden'})])
        trial.consume(row,{},raw,3)
        self.assertEqual(row['first_reasoning_ms'],3);self.assertEqual(row['reasoning_characters'],6)
        self.assertEqual(row['answer'],'');raw['timings']['draft_n']=99
        self.assertEqual(row['timings']['draft_n'],4)
        trial.consume(row,{},dict(choices=[dict(delta={'content':'code'})]),7)
        self.assertEqual(row['first_content_or_tool_ms'],7);self.assertEqual(row['last_content_ms'],7)
        for value in (True,None,[]):
            with self.assertRaises(ValueError):trial.consume(row,{},dict(timings=value),8)

    def test_exact_tokenization_context_boundary_and_no_truncation(self):
        case=dict(messages=[dict(role='user',content='code')]);runtime=Mock(base='synthetic')
        with patch.object(trial.gemma,'PROFILE',Mock(context=8192)):
            for counted in (None,True,[True],['1'],[1]*1985):
                with patch.object(trial,'post',side_effect=[{'prompt':'rendered'},{'tokens':counted}]),self.assertRaises(ValueError):
                    trial.rendered(runtime,case,True,6144)
            with patch.object(trial,'post',side_effect=[{'prompt':'rendered'},{'tokens':[1]*1984}]):
                value=trial.rendered(runtime,case,False,6144)
                self.assertEqual(value['input_tokens'],1984);self.assertEqual(value['prompt'],'rendered')

    def test_resource_observer_exception_kills_only_owned_child_and_records_failure(self):
        runtime=object.__new__(trial.CheckedRuntime);runtime.reason=None
        child=Mock();child.poll.return_value=None
        with patch.object(trial.Runtime,'_guard',side_effect=OSError('unavailable')), \
             patch.object(trial.gemma,'_process',child):
            runtime._guard()
        self.assertIn('observer failed',runtime.reason);child.kill.assert_called_once()
