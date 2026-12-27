"""Model checksums must not allocate a model-sized Python byte string."""

import hashlib
from pathlib import Path
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch

from benchmarks.coding_bundle_v2 import digest


class BenchmarkDigestTests(unittest.TestCase):
    def test_exact_hashes_at_chunk_boundaries_without_read_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'weights'
            for size in (0, 1, 1024**2-1, 1024**2, 1024**2+1, 3*1024**2+17):
                data = (bytes(range(256))*((size+255)//256))[:size]
                path.write_bytes(data)
                expected = hashlib.sha256(data).hexdigest()
                with self.subTest(size=size), patch.object(
                        Path, 'read_bytes', side_effect=AssertionError('Unbounded file read')):
                    self.assertEqual(digest(path), expected)

    def test_peak_python_allocation_is_bounded_for_large_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'weights'
            block = b'\x00\xff\x01\x80'*262144
            expected = hashlib.sha256()
            with path.open('wb') as stream:
                for _ in range(16):
                    stream.write(block)
                    expected.update(block)
            tracemalloc.start()
            try:
                actual = digest(path)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            self.assertEqual(actual, expected.hexdigest())
            self.assertLess(peak, 3*1024**2)

    def test_missing_and_directory_errors_are_not_hidden(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                digest(Path(directory)/'missing')
            with self.assertRaises(IsADirectoryError):
                digest(Path(directory))
