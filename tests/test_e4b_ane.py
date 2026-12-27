import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from benchmarks import e4b_ane as probe


class E4BPinTests(unittest.TestCase):
    def model(self):
        model = Mock(spec=Path)
        model.name = probe.MODEL
        model.is_symlink.return_value = False
        model.stat.return_value.st_size = probe.BYTES
        return model

    def test_exact_pins(self):
        with patch.object(probe, 'digest', return_value=probe.SHA256), patch.object(
                probe.importlib.metadata, 'version', side_effect=probe.PACKAGES.__getitem__):
            self.assertEqual(probe.verify(self.model()), probe.PACKAGES)

    def test_wrong_name_size_or_symlink_never_hashes(self):
        for field in ('name', 'size', 'symlink'):
            model = self.model()
            if field == 'name': model.name = 'other.litertlm'
            if field == 'size': model.stat.return_value.st_size -= 1
            if field == 'symlink': model.is_symlink.return_value = True
            with self.subTest(field=field), patch.object(probe, 'digest') as hashed:
                with self.assertRaises(ValueError): probe.verify(model)
                hashed.assert_not_called()

    def test_checksum_failure_precedes_runtime(self):
        with patch.object(probe, 'digest', return_value='0'*64), patch.object(
                probe.importlib.metadata, 'version') as version:
            with self.assertRaises(ValueError): probe.verify(self.model())
            version.assert_not_called()

    def test_wrong_runtime_rejected(self):
        with patch.object(probe, 'digest', return_value=probe.SHA256), patch.object(
                probe.importlib.metadata, 'version', return_value='newer'):
            with self.assertRaises(ValueError): probe.verify(self.model())


if __name__ == '__main__': unittest.main()
