"""Thinking benchmark boundaries; no model starts in discovery."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock
from benchmarks import qwen_thinking as trial


class ThinkingTest(unittest.TestCase):
    def setUp(self):
        self.config=dict(package=Path('/synthetic/package'),model='pinned:q4',revision='pinned')
        self.command=['python','/synthetic/package/install/launcher.py','serve',
            '--model','pinned:q4','--revision','pinned','--max-context','16384',
            '--max-memory',str(9*1024**3),'--reasoning-effort','none','--request-timeout','600']

    def test_only_owned_reasoning_flag_changes_and_inputs_do_not_mutate(self):
        before=copy.deepcopy(self.command)
        result,changed=trial.adjusted(self.command,self.config,'low')
        self.assertTrue(changed);self.assertEqual(self.command,before)
        self.assertEqual([(a,b) for a,b in zip(before,result) if a!=b],[('none','low')])
        other=['/bin/ps','-ax']
        self.assertEqual(trial.adjusted(other,self.config,'low'),(other,False))

    def test_invalid_modes_duplicate_flags_and_changed_pins_fail_closed(self):
        for value in (True,None,'high','LOW',''):
            with self.assertRaises(ValueError):trial.adjusted(self.command,self.config,value)
        for flag in ('--model','--revision','--max-context','--max-memory','--reasoning-effort','--request-timeout'):
            changed=list(self.command);changed[changed.index(flag)+1]='wrong'
            with self.subTest(flag=flag),self.assertRaises(ValueError):trial.adjusted(changed,self.config,'low')
            with self.assertRaises(ValueError):trial.adjusted(self.command+[flag,'duplicate'],self.config,'none')

    def test_request_modes_are_explicit_and_other_payload_fields_match(self):
        case=dict(id='coding',messages=[dict(role='user',content='code')])
        before=copy.deepcopy(case)
        off=json.loads(trial.payload(case,'model','none',6144))
        on=json.loads(trial.payload(case,'model','low',6144))
        self.assertIs(off.pop('chat_template_kwargs')['enable_thinking'],False)
        self.assertIs(on.pop('chat_template_kwargs')['enable_thinking'],True)
        self.assertEqual(off.pop('reasoning_effort'),'none');self.assertEqual(on.pop('reasoning_effort'),'low')
        self.assertEqual(off,on);self.assertEqual(case,before)

    def test_context_limit_exact_types_and_output_budget_are_not_silently_truncated(self):
        worker=Mock();worker.config={'context':16384}
        for tokens in (None,True,[True],['1']):
            worker.get.return_value={'tokens':tokens}
            with self.assertRaises(ValueError):trial.context_count(worker,{'messages':[]})
        worker.get.return_value={'tokens':[1]*(16384-512-6144)}
        self.assertEqual(trial.context_count(worker,{'messages':[]}),9728)
        worker.get.return_value={'tokens':[1]*9729}
        with self.assertRaises(ValueError):trial.context_count(worker,{'messages':[]})

    def test_reasoning_and_final_content_have_separate_first_token_milestones(self):
        row=dict(answer='',reasoning_characters=0,first_content_or_tool_ms=None,finish_reason=None)
        calls={}
        trial.consume(row,calls,{'choices':[{'delta':{'reasoning_content':'analysis'}}]},100)
        trial.consume(row,calls,{'choices':[{'delta':{'content':'code'}}]},400)
        self.assertEqual(row['first_reasoning_ms'],100)
        self.assertEqual(row['first_content_or_tool_ms'],400)
        self.assertEqual(row['answer'],'code');self.assertEqual(row['reasoning_characters'],8)

    def test_repetitions_reverse_each_task_pair_without_adding_unplanned_attempts(self):
        from benchmarks.qwen_thinking_trial import order
        rows=[{'id':str(i)} for i in range(5)];jobs=order(rows)
        self.assertEqual(len(jobs),20);self.assertEqual(len({j['name'] for j in jobs}),20)
        for i in range(5):
            for repetition in range(2):
                pair=[j['effort'] for j in jobs if j['task_id']==str(i) and j['repetition']==repetition]
                expected=['none','low'] if (i+repetition)%2==0 else ['low','none']
                self.assertEqual(pair,expected)
        self.assertEqual(rows,[{'id':str(i)} for i in range(5)])

    def test_incomplete_manifests_fail_before_settings_or_model_access(self):
        import tempfile
        from unittest.mock import patch
        from benchmarks import qwen_thinking_trial as control
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp);(path/'plan.json').write_text('{}');(path/'plan.json').chmod(0o600)
            with patch.object(control,'settings') as settings,self.assertRaises(ValueError):
                control.load(path)
            settings.assert_not_called()

    def test_multi_job_progress_keeps_distinct_immutable_receipts(self):
        import contextlib
        import io
        import tempfile
        from unittest.mock import patch
        from benchmarks import qwen_thinking_trial as control
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp);(path/'host-samples.jsonl').write_text('{}\n')
            plan={'jobs':[{'name':'one','task_id':'task'},{'name':'two','task_id':'task'}]}
            row={'task':{'public_pass':True,'task_seconds':1},'restored':True}
            with patch.object(control,'load',return_value=(plan,[{'id':'task'}])), \
                 patch.object(control,'run_job',return_value=row), \
                 patch.object(control.subprocess,'Popen',return_value=Mock()), \
                 patch.object(control.signal,'signal'),patch('programmer_runtime.stop_owned'), \
                 contextlib.redirect_stdout(io.StringIO()):
                control.run(path)
            self.assertEqual(len(json.loads((path/'progress-1.json').read_text())['jobs']),1)
            self.assertEqual(len(json.loads((path/'progress-2.json').read_text())['jobs']),2)
            self.assertEqual(json.loads((path/'generation.json').read_text())['status'],'generation_complete')
