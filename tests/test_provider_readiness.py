"""Readiness cannot pass on a right-looking name with invented evidence."""

import copy
import unittest

from benchmarks.provider_readiness import URL, validate


class ProviderReadinessValidationTests(unittest.TestCase):
    def setUp(self):
        self.value = {'url': URL, 'answer': 'json.dumps',
                      'evidence': ['json.dumps(obj)'], 'steps': []}
        self.reference = 'The function is json . dumps (obj).'

    def test_correct_name_and_whitespace_normalised_evidence(self):
        self.assertTrue(all(validate(self.value, self.reference).values()))

    def test_malformed_missing_unknown_and_wrong_answer_are_rejected(self):
        for value in (None, [], False, {}, dict(self.value, extra=True),
                dict(self.value, answer=False), dict(self.value, answer='json.loads'),
                dict(self.value, answer='Do not use json.dumps'),
                dict(self.value, evidence=[]), dict(self.value, evidence=[False]),
                dict(self.value, evidence=['json.dumps(invented)']),
                dict(self.value, evidence=['The function is']),
                dict(self.value, url=URL+'?other'), dict(self.value, steps=[{}])):
            with self.subTest(value=value):
                self.assertFalse(all(validate(value, self.reference).values()))
        self.assertFalse(any(validate(self.value, b'not text').values()))

    def test_quote_boundaries_and_extra_quotes(self):
        for words in (12, 13):
            quote = 'json.dumps ' + ' '.join(['word']*(words-1))
            result = validate(dict(self.value, evidence=[quote]), quote)
            self.assertEqual(result['quote_matches_independent_reference_ignoring_whitespace'], words==12)
        long = 'json.dumps'+'x'*151
        self.assertFalse(validate(dict(self.value, evidence=[long]), long)[
            'quote_matches_independent_reference_ignoring_whitespace'])
        self.assertFalse(validate(dict(self.value, evidence=['json.dumps(obj)']*2), self.reference)[
            'quote_matches_independent_reference_ignoring_whitespace'])

    def test_format_diagnostic_is_separate_and_inputs_are_not_mutated(self):
        original = copy.deepcopy(self.value)
        first = validate(self.value, self.reference)
        first['same_source'] = False
        self.assertTrue(validate(self.value, self.reference)['same_source'])
        self.assertEqual(self.value, original)
        variant = validate(dict(self.value, answer='json.dumps().'), self.reference)
        self.assertTrue(variant['correct_function'])
        self.assertFalse(variant['exact_name_format'])
