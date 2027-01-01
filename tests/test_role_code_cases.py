import os
import unittest
from benchmarks.role_code_cases import fixtures, hidden
from benchmarks.coding_eval_v2 import evaluate


class RoleCodeCasesTests(unittest.TestCase):
    def test_public_and_hidden_ids_are_disjoint_and_fresh(self):
        for case in fixtures():
            held = hidden(case['id'])
            ids = [r['id'] for r in held+case['public']]
            self.assertEqual(len(ids),len(set(ids)))
            self.assertTrue(all(('error' in r) != ('expected' in r) for r in held))
        a=hidden('strict-eur-v1');a[0]['args'].append(17)
        self.assertEqual(len(hidden('strict-eur-v1')[0]['args']),1)
        with self.assertRaises(ValueError):
            hidden('unknown')

    @unittest.skipUnless(os.environ.get('GEMMA_RUN_CODING_SANDBOX_CHECKS')=='1',
                         'Optional real macOS sandbox check')
    def test_reference_and_known_wrong_implementations_in_actual_sandbox(self):
        for case in fixtures():
            result=evaluate(case['reference'],dict(function=case['function'],tests=case['public']+hidden(case['id'])))
            self.assertTrue(result['passed'],result)
        case=fixtures()[0]
        wrong="def parse_eur(text):\n    return round(float(text.replace('EUR ', '').replace('€', ''))*100)"
        result=evaluate(wrong,dict(function=case['function'],tests=hidden(case['id'])))
        self.assertFalse(result['passed'])
        case=fixtures()[1]
        wrong=case['reference'].replace('name = ready[0]', 'name = sorted(ready)[0]')
        result=evaluate(wrong,dict(function=case['function'],tests=hidden(case['id'])))
        self.assertFalse(result['passed'])


if __name__ == '__main__':
    unittest.main()
