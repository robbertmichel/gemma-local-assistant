"""MTP controls are fixed literal/AST checks, never code execution."""

import copy
import unittest

from benchmarks.mtp_current import CASES, ORDER, SAMPLING, controls, reference_match


class CurrentMTPControlTests(unittest.TestCase):
    def row(self, answer):
        return {'answer': answer, 'finish_reason': 'stop',
                'hidden_reasoning': '', 'tool_calls': []}

    def test_reference_controls_and_declared_balance(self):
        self.assertEqual(len({case['id'] for case in CASES}), 3)
        self.assertEqual(ORDER.count(True), 4)
        self.assertEqual(ORDER.count(False), 4)
        self.assertEqual(sum(i for i, enabled in enumerate(ORDER) if enabled),
                         sum(i for i, enabled in enumerate(ORDER) if not enabled))
        self.assertEqual(SAMPLING['chat_template_kwargs'], {'enable_thinking': False})
        for case in CASES:
            answer = case.get('expected_text', case.get('expected_code'))
            self.assertTrue(all(controls(case, self.row(answer)).values()))

    def test_fences_are_diagnostic_only_and_incomplete_output_is_rejected(self):
        for case in CASES[1:]:
            row = self.row('```python\n'+case['expected_code']+'\n```')
            checks = controls(case, row)
            self.assertFalse(checks['literal_or_reference_ast_match'])
            self.assertTrue(checks['fence_stripped_diagnostic_match'])
            for change in ({'finish_reason': 'length'}, {'hidden_reasoning': 'reasoning'},
                           {'tool_calls': [{'name': 'unexpected'}]}):
                self.assertFalse(any(controls(case, dict(row, **change)).values()))

    def test_malformed_rows_and_references_cannot_pass(self):
        case = CASES[0]
        for row in (None, False, [], {}, self.row(None), self.row(False),
                    dict(self.row(case['expected_text']), hidden_reasoning=None),
                    dict(self.row(case['expected_text']), tool_calls=None)):
            with self.subTest(row=row):
                self.assertFalse(any(controls(case, row).values()))
        for bad in (None, {}, {'expected_code': True},
                    {'expected_code': 'pass', 'expected_text': 'pass'}):
            self.assertFalse(reference_match(bad, 'pass'))

    def test_checks_do_not_execute_code_or_mutate_inputs(self):
        case = CASES[2]
        row = self.row(case['expected_code']+'\nraise RuntimeError("never executed")')
        original_case, original_row = copy.deepcopy(case), copy.deepcopy(row)
        self.assertFalse(controls(case, row)['fence_stripped_diagnostic_match'])
        first = controls(case, row)
        first['complete_thinking_off'] = False
        self.assertTrue(controls(case, row)['complete_thinking_off'])
        self.assertEqual(case, original_case)
        self.assertEqual(row, original_row)

    def test_modified_code_is_rejected(self):
        case = next(case for case in CASES if case["id"] == "small-edit")
        row = {
            'answer': "def fetch(url, timeout=5):\n    return None",
            'finish_reason': 'stop',
            'hidden_reasoning': '',
            'tool_calls': []
        }
        results = controls(case, row)
        self.assertFalse(results['literal_or_reference_ast_match'])
        self.assertFalse(results['fence_stripped_diagnostic_match'])
