"""Pure-function proposal boundaries; optional real OS sandbox execution."""

import os
import unittest

from benchmarks.coding_eval import checked_code,evaluate


class CodingEvalTest(unittest.TestCase):
    def test_extracts_only_one_complete_requested_function(self):
        code,fenced=checked_code('```python\ndef answer():\n    return 4\n```','answer')
        self.assertTrue(fenced);self.assertIn('return 4',code)
        for value in ('print(4)','def other():\n    return 4',
                      'def answer():\n    return 4\nprint(4)',
                      '@str\ndef answer():\n    return 4'):
            with self.assertRaises((ValueError,SyntaxError)):checked_code(value,'answer')

    def test_rejects_imports_private_attributes_and_effectful_calls_before_launch(self):
        for value in ('def answer():\n    import os\n    return 4',
                      'def answer():\n    return ().__class__',
                      'def answer():\n    return open("private")',
                      'def answer():\n    return eval("4")'):
            with self.assertRaises(ValueError):checked_code(value,'answer')

    @unittest.skipUnless(os.environ.get('GEMMA_RUN_CODING_SANDBOX_CHECKS')=='1',
                         'Optional real macOS sandbox check')
    def test_real_worker_checks_values_input_mutation_and_cpu_deadline(self):
        case={'function':'answer','tests':[{'args':[[1,2]],'expected':3}]}
        self.assertTrue(evaluate('def answer(rows):\n    return sum(rows)',case)['passed'])
        mutate={'function':'answer','tests':[{'args':[[1,2]],'expected':1}]}
        self.assertFalse(evaluate('def answer(rows):\n    rows.pop()\n    return 1',mutate)['passed'])
        result=evaluate('def answer(rows):\n    while True:\n        pass',case)
        self.assertFalse(result['passed']);self.assertEqual(result['status'],'failed')
