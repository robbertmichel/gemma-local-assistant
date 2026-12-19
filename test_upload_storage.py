"""Upload copying keeps byte fidelity, bounded reads and size validation."""

import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from werkzeug.datastructures import FileStorage
from web import storage


class UploadStorageTest(unittest.TestCase):
    def test_short_reads_copy_all_bytes_without_closing_source(self):
        class ShortReads(io.BytesIO):
            def read(self, size=-1):
                if size < 0 or size > 256*1024:
                    raise AssertionError("Unbounded upload read")
                return super().read(min(size, 8191))
        content = b"English text\r\n"*30000
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(storage, "UPLOADS", Path(temporary)/"uploads"), \
             ShortReads(content) as stream:
            identifier, name = storage.save_upload(FileStorage(stream=stream, filename="notes.txt"))
            self.assertEqual(name, "notes.txt")
            self.assertEqual(storage.uploaded_path(identifier).read_bytes(), content)
            self.assertFalse(stream.closed)

    def test_empty_and_oversized_uploads_remove_partial_folder(self):
        for content in (b"", b"12345"):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as temporary, \
                 patch.object(storage, "UPLOADS", Path(temporary)/"uploads"), \
                 patch.object(storage, "MAX_BYTES", 4):
                with self.assertRaisesRegex(ValueError, "nonempty file"):
                    storage.save_upload(FileStorage(stream=io.BytesIO(content), filename="notes.txt"))
                self.assertEqual(list(storage.UPLOADS.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
