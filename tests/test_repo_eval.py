"""Fixture integrity and optional actual macOS sandbox controls."""

import json
import os
import unittest
from benchmarks.repo_case import fixture, hidden_tests
from benchmarks.repo_eval import checked_files, evaluate, exact, mutable


class RepoEvalTests(unittest.TestCase):
    def test_exact_types_and_cycle_safe_alias_detection(self):
        self.assertFalse(exact({'n': True}, {'n': 1}))
        self.assertFalse(exact([1], [1.0]))
        self.assertTrue(exact({'x': [None, 17]}, {'x': [None, 17]}))
        loop = []; loop.append(loop)
        self.assertEqual(mutable(loop), {id(loop)})

    def test_accepts_reference_and_rejects_bad_json_files_and_effects(self):
        files = fixture()['reference_files']
        self.assertEqual(checked_files(json.dumps({'files': files})), files)
        for raw in ('{"files":{},"files":{}}', '{"files":NaN}',
                    json.dumps({'files': dict(files, **{'../escape.py': 'x=1'})}),
                    json.dumps({'files': dict(files, **{'ledger.py': True})})):
            with self.subTest(raw=raw[:60]), self.assertRaises((ValueError, TypeError)):
                checked_files(raw)
        for code in ('import os', 'def f():\n    return open("secret")',
                     'def f():\n    return ().__class__', '@str\ndef f():\n    return 0',
                     'class X:\n    pass', 'print(4)', 'def f():\n    import report'):
            with self.subTest(code=code), self.assertRaises(ValueError):
                checked_files(json.dumps({'files': dict(files, **{'ledger.py': code})}))

    def test_heldout_ids_unique_and_independent_expected_large_integer(self):
        tests = hidden_tests()
        self.assertEqual(len(tests), 37)
        self.assertEqual(len({t['id'] for t in tests}), len(tests))
        huge = next(t for t in tests if t['id']=='large-exact-cents')
        self.assertEqual(huge['expected']['lines'], ['A: EUR 90071992547409.93'])
        fresh = hidden_tests(); tests[0]['rows'].append(17)
        self.assertEqual(fresh[0]['rows'], [])

    @unittest.skipUnless(os.environ.get('GEMMA_RUN_CODING_SANDBOX_CHECKS')=='1',
                         'Optional real macOS sandbox check')
    def test_actual_reference_seed_repair_and_mutation_controls(self):
        case = fixture()
        def run(files, tests):
            return evaluate(json.dumps({'files': files}), tests)
        self.assertTrue(run(case['reference_files'], case['public']+hidden_tests())['passed'])
        bad = run(case['seed_files'], case['public'])
        self.assertFalse(bad['passed'])
        self.assertEqual([r['reason'] for r in bad['checks']],
                         [None, 'missing_exception', 'output_aliases_input'])
        report = case['reference_files']['report.py'].replace(
            "str(cents // 100) + '.' + str(cents % 100).rjust(2, '0')", "format(cents / 100, '.2f')")
        bad = run(dict(case['reference_files'], **{'report.py': report}), hidden_tests())
        self.assertFalse(bad['passed'])
        self.assertIn('large-exact-cents', [r['id'] for r in bad['checks'] if not r['passed']])


if __name__ == '__main__':
    unittest.main()
