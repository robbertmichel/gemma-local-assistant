"""Full-byte integrity remains exact with descriptor-local read hints."""

import hashlib
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from model_integrity import model_sha256


class ModelIntegrityTest(TestCase):
    def test_digest_matches_all_bytes_and_does_not_change_the_file(self):
        data=b'complete model fixture\x00\xff'*10000
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'model.bin';path.write_bytes(data);before=path.stat().st_mtime_ns
            self.assertEqual(model_sha256(path),hashlib.sha256(data).hexdigest())
            self.assertEqual(path.read_bytes(),data);self.assertEqual(path.stat().st_mtime_ns,before)

    def test_darwin_hints_are_fd_local_and_failures_are_not_silently_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'model.bin';path.write_bytes(b'abc')
            with patch('model_integrity.sys.platform','darwin'),patch('fcntl.fcntl') as hint:
                self.assertEqual(model_sha256(path),hashlib.sha256(b'abc').hexdigest())
                calls=hint.call_args_list;self.assertEqual(calls[0].args[1:],(48,1));self.assertEqual(calls[1].args[1:],(45,0))
                self.assertEqual(calls[0].args[0],calls[1].args[0])
            with patch('model_integrity.sys.platform','darwin'),patch('fcntl.fcntl',side_effect=OSError('hint failed')):
                with self.assertRaisesRegex(OSError,'hint failed'):model_sha256(path)

    def test_other_platforms_still_verify_every_byte(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'model.bin';path.write_bytes(b'abc')
            with patch('model_integrity.sys.platform','other'):
                self.assertEqual(model_sha256(path),hashlib.sha256(b'abc').hexdigest())
