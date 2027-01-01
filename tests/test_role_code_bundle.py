import os
from pathlib import Path
import tempfile
import unittest
from benchmarks.role_code_bundle import cases, freeze, load


class RoleCodeBundleTests(unittest.TestCase):
    def test_inventory_contains_fresh_implementation_and_two_file_repair(self):
        tasks=cases()
        self.assertEqual(len(tasks),3)
        self.assertEqual([t['arm'] for t in tasks],['implementation','implementation','seeded_repair'])
        self.assertEqual(set(tasks[-1]['seed_files']),{'ledger.py','report.py'})
        self.assertTrue(all(t['public'] and t['hidden'] and t['reference'] for t in tasks))

    @unittest.skipUnless(os.environ.get('GEMMA_RUN_CODING_SANDBOX_CHECKS')=='1',
                         'Optional real macOS sandbox check')
    def test_actual_reference_preflight_freeze_and_tamper_rejection(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'bundle'
            data=freeze(path)
            self.assertEqual(load(path),data)
            self.assertEqual(data['manifest']['policy']['attempt_limit'],3)
            with (path/'cases.json').open('a') as stream:
                stream.write(' ')
            with self.assertRaises(ValueError):
                load(path)


if __name__=='__main__':
    unittest.main()
