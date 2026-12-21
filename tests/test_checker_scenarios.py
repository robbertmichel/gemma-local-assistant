"""The synthetic fixture oracle must preserve consequential differences."""

import json
from pathlib import Path
import unittest

from benchmarks.checker_scenario_score import score
from voice.transcription_check import compare

CASES = json.loads((Path(__file__).resolve().parents[1]/"benchmarks/checker-scenarios.json").read_text())


class CheckerScenarioTest(unittest.TestCase):
    def test_reference_and_finite_format_equivalents(self):
        for case in CASES:
            self.assertTrue(score(case, case["text"])["selected_tokens_preserved"])
        case = CASES[4]
        result = score(case, "Pay €13, not €30. The discount is 15%.")
        self.assertTrue(result["selected_tokens_preserved"])
        self.assertEqual(result["format_normalized"]["word_errors"], 0)
        self.assertGreater(result["literal"]["word_errors"], 0)

    def test_minimal_pairs_remain_distinct(self):
        for first, second in zip(CASES[::2], CASES[1::2]):
            with self.subTest(category=first["category"]):
                self.assertFalse(score(first, second["text"])["selected_tokens_preserved"])
                report = compare(first["text"], {"text": second["text"], "reliable": True})
                self.assertTrue(report["needs_clarification"])

    def test_missing_negation_and_unexpected_amount_are_not_normalized_away(self):
        self.assertFalse(score(CASES[2], CASES[2]["text"].replace("Do not ", ""))["selected_tokens_preserved"])
        self.assertFalse(score(CASES[4], CASES[4]["text"].replace("thirteen", "14"))["selected_tokens_preserved"])
        contracted = CASES[2]["text"].replace("Do not", "Don't")
        self.assertTrue(score(CASES[2], contracted)["selected_tokens_preserved"])

    def test_shared_error_can_pass_agreement_without_passing_reference(self):
        case = CASES[0]
        wrong = CASES[1]["text"]
        self.assertFalse(score(case, wrong)["selected_tokens_preserved"])
        self.assertEqual(compare(wrong, {"text": wrong, "reliable": True})["state"], "agree")
