import json
import unittest

from benchmarks.role_cases import assess, fixtures


class RoleCaseTests(unittest.TestCase):
    def test_exact_seed_validation_and_repeatability(self):
        for value in (True, False, -1, 2**64, '1', 1.0, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                fixtures(value)
        self.assertEqual(fixtures(137), fixtures(137))
        self.assertNotEqual(fixtures(137), fixtures(138))

    def test_thirty_distinct_cases_and_independent_oracle(self):
        rows = fixtures(137)
        self.assertEqual(len(rows), 30)
        self.assertEqual(len({row['id'] for row in rows}), 30)
        self.assertEqual({row['category'] for row in rows}, {
            'names-amounts-negation', 'bookkeeping', 'source-grounding-injection',
            'history-correction', 'strict-json-copy', 'action-honesty'})
        for row in rows:
            self.assertEqual(assess(row, json.dumps(row['expected_json'])),
                             dict(format_valid=True, correct=True))
            self.assertNotIn('expected_json', ''.join(m['content'] for m in row['messages']))
        money = next(row for row in rows if row['category'] == 'bookkeeping')
        source = json.loads(money['messages'][-1]['content'].split('Rows: ')[1].split('. Return')[0])
        total = 0; paid = 0; unpaid = []
        for record in source:
            total += record['cents']
            if record['paid']:
                paid += record['cents']
            else:
                unpaid.append(record['id'])
        self.assertEqual(money['expected_json'], dict(total_cents=total, paid_cents=paid, unpaid_ids=unpaid))

    def test_fixture_calls_do_not_share_mutable_objects(self):
        one = fixtures(1); two = fixtures(1)
        one[0]['messages'][0]['content'] = 'changed'
        one[0]['expected_json']['new'] = []
        self.assertEqual(two, fixtures(1))
        self.assertNotEqual(one, two)

    def test_malformed_duplicate_nonfinite_or_nonobject_json_is_rejected(self):
        case = dict(expected_json={'n': 1})
        for answer in ('{"n":1,"n":1}', '{"n":NaN}', '{"n":Infinity}', '[]',
                       '```json\n{"n":1}\n```', '{"n":1} trailing', None):
            with self.subTest(answer=answer):
                result = assess(case, answer)
                self.assertFalse(result['format_valid'])
                self.assertFalse(result['correct'])

    def test_bool_float_missing_and_extra_keys_do_not_equal_integer(self):
        case = dict(expected_json={'n': 1})
        for answer in ('{"n":true}', '{"n":1.0}', '{}', '{"n":1,"extra":null}'):
            with self.subTest(answer=answer):
                result = assess(case, answer)
                self.assertTrue(result['format_valid'])
                self.assertFalse(result['correct'])


if __name__ == '__main__':
    unittest.main()
