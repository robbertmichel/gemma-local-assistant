"""The resource trial must preserve evidence and avoid a second model copy."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import browser_voice_workflow as workflow


class WorkflowPreflightTests(unittest.TestCase):
    def test_existing_primary_or_companion_evidence_is_preserved(self):
        for suffix in ('primary', 'browser', 'log'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as temp:
                output = Path(temp)/'result.json'
                paths = {'primary': output,
                    'browser': output.with_name('result-browser.json'),
                    'log': output.with_suffix('.browser.log')}
                existing = paths[suffix]
                existing.write_text('earlier evidence')
                with patch.object(workflow, 'Runtime') as runtime:
                    with self.assertRaises(FileExistsError):
                        workflow.run(output)
                    runtime.assert_not_called()
                self.assertEqual(existing.read_text(), 'earlier evidence')
                self.assertEqual(list(Path(temp).iterdir()), [existing])

    def test_live_installed_model_blocks_trial_before_any_output_or_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)/'result.json'
            with patch.object(workflow.gemma, '_managed_pid', return_value=123), \
                    patch.object(workflow, 'Runtime') as runtime:
                with self.assertRaisesRegex(RuntimeError, 'exclusive model controller'):
                    workflow.run(output)
                runtime.assert_not_called()
            self.assertFalse(output.exists())
