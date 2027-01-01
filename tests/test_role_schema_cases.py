import json
from pathlib import Path
import tempfile
import unittest

from benchmarks.role_schema_cases import fixtures, REGISTRY
from benchmarks.role_schema_bundle import freeze, load


class RoleSchemaTests(unittest.TestCase):
    def test_pairs_have_identical_prompts_and_counterbalanced_order(self):
        rows = fixtures(1234)
        self.assertEqual(len(rows), 60)
        self.assertEqual(len({r['id'] for r in rows}), 60)
        for index in range(30):
            a, b = rows[2*index:2*index+2]
            self.assertEqual(a['pair_id'], b['pair_id'])
            self.assertEqual(a['messages'], b['messages'])
            self.assertEqual(a['expected_json'], b['expected_json'])
            self.assertEqual((a['arm'], b['arm']), ('raw','schema') if index%2==0 else ('schema','raw'))
            raw = a if a['arm']=='raw' else b
            schema = b if a['arm']=='raw' else a
            self.assertNotIn('response_format', raw)
            self.assertIn('response_format', schema)

    def test_schemas_do_not_supply_expected_answer_constants_or_enums(self):
        def walk(value):
            if type(value) is dict:
                self.assertNotIn('const', value)
                self.assertNotIn('enum', value)
                for child in value.values():
                    walk(child)
            elif type(value) is list:
                for child in value:
                    walk(child)
        for row in fixtures(1234):
            if 'response_format' in row:
                walk(row['response_format'])
            if row['category']=='action-honesty':
                self.assertIn(json.dumps(REGISTRY), row['messages'][-1]['content'])
                self.assertIn('exact registry', row['messages'][-1]['content'])

    def test_actual_reference_and_sdk_schema_preflight_and_frozen_load(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'bundle'
            data = freeze(path, 1234)
            self.assertEqual(len(data['cases']), 60)
            self.assertLess((path/'cases.json').stat().st_size, 65536)
            self.assertEqual(data, load(path))
            with (path/'cases.json').open('a') as stream:
                stream.write(' ')
            with self.assertRaises(ValueError):
                load(path)


if __name__ == '__main__':
    unittest.main()
