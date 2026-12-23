"""Version-two fixture truth, strict value/alias checks and repair isolation."""

import inspect
import json
import os
from pathlib import Path
import tempfile
import unittest

from benchmarks.coding_bundle_v2 import freeze, load
from benchmarks.coding_cases_v2 import fixtures
from benchmarks.coding_eval_v2 import check, equal, evaluate
from benchmarks.coding_trial_v2 import solve
from tests import coding_v2_references as references


def reference_checker(code, case):
    expected = inspect.getsource(getattr(references, case['function']))
    passed = code == expected
    return {'status': 'complete', 'passed': passed, 'checks': [
        {'id': case['tests'][0]['id'], 'passed': passed, 'reason': None if passed else 'wrong_value',
         'expected': 'reference', 'actual': 'defective'}]}


class CodingV2Tests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = self.root/'bundle'
        self.bundle = freeze(self.directory, checker=reference_checker)

    def test_reference_functions_satisfy_every_public_and_fresh_heldout_case(self):
        public, hidden = fixtures('fresh-canary')
        identifiers = []
        for case in public:
            function = getattr(references, case['function'])
            for test in case['tests']+hidden[case['id']]:
                identifiers.append(test['id'])
                with self.subTest(case=case['id'], check=test['id']):
                    result = check(function, test)
                    self.assertTrue(result['passed'], result)
        self.assertEqual(len(identifiers), len(set(identifiers)))
        self.assertEqual(len(public), 3)

    def test_exact_types_mutation_and_nested_aliases_are_independent_gates(self):
        self.assertFalse(equal(True, 1))
        self.assertFalse(equal({True: 1}, {1: 1}))
        self.assertFalse(equal([1.0], [1]))
        invalid = check(lambda: float('nan'), {'id': 'nonfinite', 'args': [], 'expected': 1})
        self.assertFalse(invalid['passed'])
        json.dumps(invalid, allow_nan=False)
        args = [{'s': {'key': 'value'}}]
        test = {'id': 'alias', 'args': args, 'expected': args[0]}
        result = check(lambda source: source.copy(), test)
        self.assertEqual(result['reason'], 'output_aliases_input')
        def mutate(source):
            source['s']['key'] = 'changed'
            return {}
        self.assertEqual(check(mutate, dict(test, expected={}))['reason'], 'input_mutated')
        self.assertEqual(args, [{'s': {'key': 'value'}}])

    def test_bundle_is_private_non_overwriting_fresh_and_tamper_evident(self):
        self.assertEqual(self.directory.stat().st_mode & 0o777, 0o700)
        for path in self.directory.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            freeze(self.directory, checker=reference_checker)
        second = freeze(self.root/'second', checker=reference_checker)
        self.assertNotEqual(second['manifest']['hashes']['heldout.json'], self.bundle['manifest']['hashes']['heldout.json'])
        with (self.directory/'heldout.json').open('a') as stream:
            stream.write(' ')
        with self.assertRaisesRegex(ValueError, 'changed'):
            load(self.directory)

    def test_repairs_receive_only_public_feedback_and_first_scores_wait_until_end(self):
        case = self.bundle['public'][0]
        seed, reference = self.bundle['seeds'][case['id']], self.bundle['references'][case['id']]
        answers, prompts, events = iter([seed, reference]), [], []
        def generate(**kwargs):
            prompts.append(kwargs['prompt']); events.append('generate')
            self.assertIs(kwargs['thinking'], False)
            return {'answer': next(answers), 'finish_reason': 'stop'}
        def checker(code, tested):
            hidden = tested['tests'][0]['id'].startswith('hidden-')
            events.append('hidden' if hidden else 'public')
            if hidden:
                self.assertEqual(len(prompts), 2)
            return reference_checker(code, tested)
        report = solve(self.directory, case['id'], 'implementation', generate,
                       self.root/'run', checker=checker)
        self.assertEqual(events, ['generate', 'public', 'generate', 'public', 'hidden', 'hidden'])
        self.assertFalse(report['first_implementation_correct'])
        self.assertTrue(report['passed'])
        self.assertFalse(report['sandbox_checker'])
        self.assertEqual(report['fixture_preflight_checker'], 'test-double')
        self.assertIn('Expected versus actual', prompts[1])
        self.assertIn('defective', prompts[1])
        for prompt in prompts:
            self.assertNotIn('withheld_', prompt)
            self.assertNotIn('hidden-', prompt)
        self.assertTrue((self.root/'run/attempt-1.json').exists())
        with self.assertRaises(FileExistsError):
            solve(self.directory, case['id'], 'implementation', generate, self.root/'run', checker=checker)

    def test_seeded_repair_is_labelled_separately_and_requires_public_failure(self):
        case = self.bundle['public'][0]; prompts = []
        def generate(**kwargs):
            prompts.append(kwargs['prompt'])
            return {'answer': self.bundle['references'][case['id']], 'finish_reason': 'stop'}
        report = solve(self.directory, case['id'], 'seeded_repair', generate,
                       self.root/'repair', checker=reference_checker)
        self.assertFalse(report['seed_baseline']['passed'])
        self.assertIsNone(report['first_implementation_correct'])
        self.assertTrue(report['first_repair_correct'])
        self.assertEqual(len(report['attempts']), 1)
        self.assertIn(self.bundle['seeds'][case['id']], prompts[0])
        report['first_heldout']['passed'] = False
        self.assertTrue(report['heldout']['passed'])

    def test_hidden_failure_is_final_without_feedback_or_more_repairs(self):
        count = []
        def generate(**kwargs):
            count.append(kwargs)
            return {'answer': self.bundle['references']['config-v2'], 'finish_reason': 'stop'}
        def checker(code, case):
            result = reference_checker(code, case)
            result['passed'] = not case['tests'][0]['id'].startswith('hidden-')
            return result
        result = solve(self.directory, 'config-v2', 'implementation', generate,
                       self.root/'hidden-fail', checker=checker)
        self.assertEqual(len(count), 1)
        self.assertEqual(result['outcome'], 'heldout_failed')
        self.assertFalse(result['first_implementation_correct'])

    def test_three_proposal_cap_preserves_exhausted_attempts(self):
        calls = []
        def generate(**kwargs):
            calls.append(kwargs)
            return {'answer': self.bundle['seeds']['config-v2'], 'finish_reason': 'stop'}
        result = solve(self.directory, 'config-v2', 'implementation', generate,
                       self.root/'exhausted', checker=reference_checker)
        self.assertEqual(len(calls), 3)
        self.assertEqual(result['outcome'], 'exhausted')
        self.assertEqual(len(list((self.root/'exhausted').glob('attempt-*.json'))), 3)

    def test_incomplete_reasoning_tool_and_transport_results_cannot_pass(self):
        cases = ({'finish_reason': 'length'}, {'tool_calls': [{'id': 'x'}]},
                 {'private_reasoning_characters': True}, {'reasoning_content': 'unexpected'},
                 {'answer': None})
        for number, update in enumerate(cases):
            row = dict({'answer': self.bundle['references']['config-v2'], 'finish_reason': 'stop'}, **update)
            def no_score(*args):
                self.fail('Incomplete proposal reached scoring')
            result = solve(self.directory, 'config-v2', 'implementation', lambda **kw: row,
                           self.root/f'incomplete-{number}', checker=no_score)
            self.assertEqual(result['outcome'], 'incomplete')
            self.assertEqual(result['heldout']['status'], 'unscored')
        def disconnect(**kwargs):
            raise InterruptedError('cancelled')
        result = solve(self.directory, 'config-v2', 'implementation', disconnect,
                       self.root/'cancelled', checker=reference_checker)
        self.assertEqual(result['attempts'][0]['generation_error'], 'InterruptedError')
        self.assertFalse(result['passed'])

    def test_invalid_budgets_and_expired_deadlines_never_invoke_generator(self):
        def forbidden(**kwargs):
            self.fail('Generator must not run')
        for budget in (True, 0, 1801, 1.0, None):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                solve(self.directory, 'config-v2', 'implementation', forbidden,
                      self.root/'invalid', budget=budget, checker=reference_checker)
        clock = iter([0, 301, 302])
        result = solve(self.directory, 'config-v2', 'implementation', forbidden,
                       self.root/'expired', checker=reference_checker, clock=lambda: next(clock))
        self.assertEqual(result['attempts'], [])
        self.assertEqual(result['outcome'], 'incomplete')

    def test_manifest_unknown_fields_duplicate_keys_types_and_file_modes_fail_closed(self):
        path = self.directory/'manifest.json'
        original = path.read_text()
        for value in (dict(json.loads(original), extra=True), dict(json.loads(original), version=2.0)):
            path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                load(self.directory)
        path.write_text(original.rstrip()[:-1]+', "version": 2}')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            load(self.directory)
        path.write_text(original)
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            load(self.directory)

    def test_symlink_and_mid_run_tamper_cannot_score_heldout_or_erase_attempts(self):
        path = self.directory/'heldout.json'
        original = path.read_text()
        def generate(**kwargs):
            path.write_text(original+' ')
            return {'answer': self.bundle['references']['config-v2'], 'finish_reason': 'stop'}
        with self.assertRaisesRegex(ValueError, 'changed'):
            solve(self.directory, 'config-v2', 'implementation', generate,
                  self.root/'tampered', checker=reference_checker)
        self.assertTrue((self.root/'tampered/attempt-1.json').exists())
        self.assertEqual(json.loads((self.root/'tampered/blocked.json').read_text())['status'], 'fixture_changed')
        path.rename(self.directory/'saved-hidden.json')
        path.symlink_to(self.directory/'saved-hidden.json')
        with self.assertRaises(OSError):
            load(self.directory)

    @unittest.skipUnless(os.environ.get('GEMMA_RUN_CODING_SANDBOX_CHECKS') == '1', 'Optional real macOS sandbox')
    def test_real_sandbox_references_seed_failures_and_output_type_alias_cpu_limits(self):
        bundle = freeze(self.root/'actual')
        for row in bundle['preflight']:
            self.assertTrue(row['reference_public']['passed'])
            self.assertTrue(row['reference_heldout']['passed'])
            self.assertFalse(row['seed_public']['passed'])
        for case in bundle['public']:
            identifier = case['id']
            def generator(**kwargs):
                return {'answer': bundle['references'][identifier], 'finish_reason': 'stop',
                        'origin': 'controlled reference self-test, not model inference'}
            report = solve(self.root/'actual', identifier, 'seeded_repair', generator,
                           self.root/('actual-repair-'+identifier))
            self.assertTrue(report['passed'])
            self.assertTrue(report['sandbox_checker'])
            self.assertTrue(report['first_repair_correct'])
        test = {'function': 'answer', 'tests': [{'id': 'one', 'args': [], 'expected': 1}]}
        self.assertFalse(evaluate('def answer():\n    return True', test)['passed'])
        invalid = evaluate('def answer():\n    return 1e999-1e999', test)
        self.assertFalse(invalid['passed'])
        json.dumps(invalid, allow_nan=False)
        aborted = evaluate('def answer():\n    while True:\n        pass', test)
        self.assertFalse(aborted['passed'])
        self.assertTrue(aborted['error'])
        self.assertLess(aborted['exitcode'], 0)
        large = dict(test, tests=test['tests']*1000)
        self.assertIn('output limit', evaluate('def answer():\n    return 1', large)['error'])
