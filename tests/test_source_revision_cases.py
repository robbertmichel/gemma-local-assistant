"""Independent fixture arithmetic, strict structure and withheld semantic checks."""

import copy
import json
import re
import unittest
from decimal import Decimal

from benchmarks.source_revision_cases import assess, fixtures, public_check


class SourceRevisionCasesTests(unittest.TestCase):
    def test_reference_and_discount_oracle_for_multiple_seeds(self):
        for seed in (0, 1, 237, 2**32-1):
            rows = fixtures(seed)
            self.assertEqual(len(rows), 6)
            self.assertEqual(len({r['id'] for r in rows}), 6)
            for row in rows:
                encoded = json.dumps(row['expected'])
                self.assertTrue(public_check(encoded, row['expected'])['passed'])
                self.assertTrue(assess(encoded, row['expected']))
            case = rows[2]
            cents = json.loads(re.search(r'\[[\d, ]+\]', case['source'])[0])
            total = sum(Decimal(n) for n in cents)
            self.assertEqual(case['expected']['discounted_cents'], int(total*Decimal('.8')))
            self.assertEqual(total*Decimal('.8') % 1, 0)

    def test_wrong_semantics_do_not_enter_repair_feedback(self):
        reference = fixtures(7)[0]['expected']
        wrong = dict(reference, amount_eur=0)
        feedback = public_check(json.dumps(wrong), reference)
        self.assertTrue(feedback['passed'])
        self.assertFalse(assess(json.dumps(wrong), reference))
        self.assertNotIn(str(reference['amount_eur']), feedback['feedback'])

    def test_malformed_duplicates_nonfinite_extra_and_exact_types(self):
        ref = {'amount': 17}
        for answer in ('', '[]', 'null', 'true', '```json\n{"amount":17}\n```',
                       '{"amount":17,"amount":17}', '{"amount":NaN}',
                       '{"amount":17,"extra":0}', '{"amount":true}', '{"amount":17.0}'):
            self.assertFalse(public_check(answer, ref)['passed'], answer)
            self.assertFalse(assess(answer, ref), answer)
        self.assertFalse(public_check('{"keep":[true]}', {'keep':[123]})['passed'])
        self.assertFalse(assess('{"keep":[true]}', {'keep':[1]}))

    def test_no_mutation_alias_or_invalid_seed(self):
        first = fixtures(91)
        saved = copy.deepcopy(first)
        for row in first: public_check(json.dumps(row['expected']), row['expected'])
        self.assertEqual(first, saved)
        first[1]['expected']['keep'].append(999)
        self.assertEqual(fixtures(91), saved)
        for value in (True, None, '1', 1.0, -1, 2**32):
            with self.assertRaises(ValueError): fixtures(value)

    def test_future_source_label_contract_is_explicit(self):
        case=next(c for c in fixtures(7) if c['id']=='revision')
        self.assertIn('source must be exactly "S2"',case['instruction'])


if __name__ == '__main__': unittest.main()
