"""Score arithmetic, strict-versus-content separation, and missing evidence."""

import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from benchmarks.dory_version_summary import metrics, content_diagnostic, read_blocks


class DorySummaryTests(unittest.TestCase):
    def test_metrics_missing_and_median(self):
        self.assertIsNone(metrics([None]))
        self.assertEqual(metrics([9, 1, None, 4, 2]),
                         {'n': 4, 'median': 3.0, 'minimum': 1, 'maximum': 9})

    def test_metrics_reject_nonfinite_bool_negative(self):
        for value in (True, False, -1, float('inf'), float('nan'), '1'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                metrics([value])

    def test_content_diagnostic_not_strict_relabel(self):
        row = dict(category='json', answer='{"id": 17}', finish_reason='stop',
                   private_reasoning_characters=0, tool_calls=[], passed=False)
        before = copy.deepcopy(row)
        self.assertTrue(content_diagnostic(row, '{"id":17}'))
        self.assertFalse(row['passed'])
        self.assertEqual(row, before)
        row['answer'] = '{"id":true}'
        self.assertFalse(content_diagnostic(row, '{"id":1}'))

    def test_diagnostics_do_not_erase_numbers_negation_or_tools(self):
        row = dict(category='number-copy', answer='"Nora paid 17, not 70."',
                   finish_reason='stop', private_reasoning_characters=0, tool_calls=[])
        self.assertTrue(content_diagnostic(row, 'Nora paid 17, not 70.'))
        self.assertFalse(content_diagnostic(row, 'Nora paid 70, not 17.'))
        row.update(category='negation', answer='Closed')
        self.assertTrue(content_diagnostic(row, 'closed'))
        self.assertFalse(content_diagnostic(row, 'open'))
        row['tool_calls'] = [{}]
        self.assertFalse(content_diagnostic(row, 'closed'))

    def test_incomplete_or_private_channel_never_content_pass(self):
        base = dict(category='arithmetic', answer='17', finish_reason='stop',
                    private_reasoning_characters=0, tool_calls=[])
        for field, value in (('finish_reason', 'length'), ('private_reasoning_characters', 1)):
            row = dict(base, **{field: value})
            self.assertFalse(content_diagnostic(row, '17'))

    def test_bad_order_rejected_before_bundle_read(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            (path/'plan.json').write_text(json.dumps({'order': ['dory2', 'dory1']}))
            (path/'controller.json').write_text('{}')
            with patch('benchmarks.dory_version_summary.load') as load:
                with self.assertRaises(ValueError):
                    read_blocks(path)
                load.assert_not_called()

    def test_missing_receipt_not_accepted(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(FileNotFoundError):
                read_blocks(Path(temporary))
