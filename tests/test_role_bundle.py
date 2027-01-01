import json
from pathlib import Path
import tempfile
import unittest

from benchmarks.role_bundle import freeze, load
from benchmarks.coding_bundle_v2 import digest


class RoleBundleTests(unittest.TestCase):
    def test_freeze_is_exact_and_cannot_overwrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'bundle'
            one = freeze(path, 123)
            self.assertEqual(len(one['cases']), 30)
            self.assertEqual(one, load(path))
            with self.assertRaises(FileExistsError):
                freeze(path, 124)

    def test_changed_bytes_and_unknown_manifest_fields_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'bundle'; freeze(path, 1)
            manifest = path/'manifest.json'
            data = json.loads(manifest.read_text()); data['unknown'] = 'invalid'
            manifest.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load(path)
            del data['unknown']; manifest.write_text(json.dumps(data))
            with (path/'cases.json').open('a') as stream:
                stream.write(' ')
            with self.assertRaises(ValueError):
                load(path)

    def test_rebound_digest_cannot_change_exact_reference_types(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'bundle'; freeze(path, 1)
            case_path = path/'cases.json'; data = json.loads(case_path.read_text())
            value = data['cases'][0]['expected_json']['paid_eur']
            data['cases'][0]['expected_json']['paid_eur'] = float(value)
            case_path.write_text(json.dumps(data))
            manifest = path/'manifest.json'; row = json.loads(manifest.read_text())
            row['files']['cases.json'] = digest(case_path); manifest.write_text(json.dumps(row))
            with self.assertRaises(ValueError):
                load(path)

    def test_public_readable_artifact_is_not_accepted_as_private(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'bundle'; freeze(path, 1)
            (path/'cases.json').chmod(0o644)
            with self.assertRaises(ValueError):
                load(path)


if __name__ == '__main__':
    unittest.main()
