"""Frozen oracles, hidden-test isolation and bounded repair lifecycle checks."""

from contextlib import contextmanager
import inspect
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock,patch

from benchmarks import overnight_trial as trial
from benchmarks.coding_eval import checked_code,evaluate
import overnight_coding as launcher
from tests import overnight_oracles


class OvernightTest(unittest.TestCase):
    def test_project_fixtures_match_trusted_oracles_without_mutation(self):
        cases=json.loads((trial.ROOT/'benchmarks/overnight-cases.json').read_text())['cases']
        self.assertEqual(len(trial.tasks()),9)
        for case in cases:
            function=getattr(overnight_oracles,case['function'])
            checked_code(inspect.getsource(function),case['function'])
            for test in case['tests']:
                with self.subTest(case=case['id'],test=test):
                    args=json.loads(json.dumps(test['args']));before=json.dumps(args,sort_keys=True)
                    if 'error' in test:
                        with self.assertRaises(ValueError):function(*args)
                    else:self.assertEqual(function(*args),test['expected'])
                    self.assertEqual(json.dumps(args,sort_keys=True),before)

    def test_repairs_use_public_feedback_and_hidden_tests_score_final_only(self):
        case={'id':'synthetic','function':'answer','prompt':'Return answer()',
              'tests':[{'args':[],'expected':1},{'args':[0],'expected':1},
                       {'args':['HIDDEN_CANARY'],'expected':2}]}
        bad={'answer':'def answer():\n return 0','finish_reason':'stop','evaluation':{'status':'complete','passed':False}}
        good={'answer':'def answer():\n return 1','finish_reason':'stop','evaluation':{'status':'complete','passed':True}}
        generator=MagicMock(side_effect=[bad,good]);checker=MagicMock(return_value={'passed':True})
        checkpoints=[]
        result=trial.solve(None,case,1000,clock=lambda:0,generator=generator,checker=checker,
                           on_attempt=lambda rows:checkpoints.append(len(rows)))
        self.assertEqual(checkpoints,[1,2])
        self.assertTrue(result['passed']);self.assertEqual(len(result['attempts']),2)
        for call in generator.call_args_list:
            self.assertNotIn('HIDDEN_CANARY',json.dumps(call.args[1]))
            self.assertEqual(call.kwargs['response_seconds'],600)
            self.assertTrue(call.args[2]);self.assertEqual(call.kwargs['max_tokens'],12288)
        self.assertIn('Previous proposal',generator.call_args.args[1]['prompt'])
        self.assertEqual(checker.call_count,1)
        self.assertEqual(checker.call_args.args[1]['tests'],case['tests'][2:])

    def test_expired_budget_and_timed_out_answer_are_unscored(self):
        case={'id':'synthetic','function':'answer','prompt':'synthetic','tests':[{}, {}, {}]}
        generator=MagicMock();checker=MagicMock()
        result=trial.solve(None,case,5,clock=lambda:0,generator=generator,checker=checker)
        generator.assert_not_called();checker.assert_not_called()
        self.assertEqual(result['heldout']['status'],'unscored')
        generator.return_value={'evaluation':{'status':'response_deadline','passed':False}}
        result=trial.solve(None,case,50,clock=lambda:0,generator=generator,checker=checker)
        self.assertEqual(generator.call_count,1);self.assertEqual(generator.call_args.kwargs['response_seconds'],50)
        checker.assert_not_called();self.assertFalse(result['passed'])

    def test_default_command_is_dry_run_and_does_not_call_run(self):
        with patch.object(launcher,'preflight',return_value={'conditions':[{}, {}, {}]}), \
             patch.object(launcher,'run') as run,patch('sys.argv',['overnight_coding.py']), \
             patch('builtins.print') as output:
            launcher.main()
        run.assert_not_called()
        self.assertIn('DRY RUN ONLY',str(output.call_args_list))

    def test_extra_gemma_setup_actually_disables_thinking(self):
        self.assertEqual(trial.CONDITIONS,(('installed',True),('bf16',True),('installed',False),
                                           ('litert',True),('litert',False)))
        case={'id':'synthetic','function':'answer','prompt':'synthetic','tests':[{}, {}, {}]}
        generator=MagicMock(return_value={'answer':'def answer():\n return 1','finish_reason':'stop',
                                        'evaluation':{'status':'complete','passed':True}})
        checker=MagicMock(return_value={'passed':True})
        trial.solve(None,case,1000,thinking=False,clock=lambda:0,generator=generator,checker=checker)
        self.assertFalse(generator.call_args.args[2])
        self.assertEqual(generator.call_args.kwargs['response_seconds'],600)

    def test_litert_setups_use_real_sdk_worker_and_identical_coding_limits(self):
        case={'id':'synthetic','function':'answer','prompt':'synthetic','tests':[{}, {}, {}]}
        for thinking in (True,False):
            generator=MagicMock(return_value={'evaluation':{'status':'response_deadline','passed':False}})
            with trial.configured('litert'):
                self.assertEqual(trial.gemma.PROFILE.context,16384)
                self.assertTrue(str(trial.gemma.TARGET).endswith('.litertlm'))
                self.assertIn('benchmarks.litert_http',trial.gemma._server_command())
                trial.solve(None,case,1000,thinking=thinking,clock=lambda:0,generator=generator)
            self.assertEqual(generator.call_args.args[2],thinking)
            self.assertEqual(generator.call_args.kwargs['response_seconds'],600)
            self.assertEqual(generator.call_args.kwargs['max_tokens'],12288)

    def test_both_model_profiles_have_the_same_context(self):
        with patch.object(trial.gemma,'PROFILE',MagicMock(context=16384)):
            with trial.configured('installed'):self.assertEqual(trial.gemma.PROFILE.context,16384)
        with trial.configured('bf16'):
            command=trial.gemma._server_command()
            self.assertEqual(command[command.index('--ctx-size')+1],'16384')
            self.assertIn('dory.num_loops=int:4,dory.recurrent_kv_cache_mode=str:last_loop',command)

    def test_interruption_stops_owned_child_and_restores_after_lease_release(self):
        events=[]
        @contextmanager
        def lease(**kwargs):
            events.append('enter')
            try:yield
            finally:events.append('exit')
        def restore(*args):
            self.assertEqual(events,['enter','exit']);return True
        cafe=MagicMock();child=MagicMock()
        child.stdout.__iter__.side_effect=KeyboardInterrupt
        previous=os.umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as temporary, \
                 patch.object(launcher,'STORE',Path(temporary)), \
                 patch.object(launcher,'preflight',return_value={'conditions':[{}, {}, {}]}), \
                 patch.object(trial.gemma,'exclusive_model_runtime',lease), \
                 patch.object(trial.gemma,'_managed_pid',side_effect=lambda **kw:None if kw.get('vision') else 123), \
                 patch.object(trial.gemma,'stop_server') as stop_server, \
                 patch.object(launcher.subprocess,'Popen',side_effect=[cafe,child]), \
                 patch.object(launcher,'stop_child') as stop_child, \
                 patch.object(launcher,'restore',side_effect=restore),patch('builtins.print'):
                path=launcher.run(1);record=json.loads((path/'controller.json').read_text())
                self.assertEqual(record['status'],'interrupted')
                self.assertTrue(record['restored_original_state'])
                stop_server.assert_called_once();stop_child.assert_called_once_with(child)
        finally:os.umask(previous)

    @unittest.skipUnless(os.environ.get('GEMMA_RUN_CODING_SANDBOX_CHECKS')=='1','Optional real OS sandbox')
    def test_reference_proposals_execute_in_real_sandbox(self):
        for case in json.loads((trial.ROOT/'benchmarks/overnight-cases.json').read_text())['cases']:
            with self.subTest(case=case['id']):
                function=getattr(overnight_oracles,case['function'])
                self.assertTrue(evaluate(inspect.getsource(function),case)['passed'])
