"""Bounded retention must match full UTF-8 decode, strip and truncation."""

from pathlib import Path
import tempfile
import unittest

from attachments import read_attachment


class TextAttachmentTest(unittest.TestCase):
    def test_prefix_and_whitespace_match_original_for_all_limits(self):
        fixtures = ["Short text", " \u2003\nHello café 🦆\r\nworld\u00a0 ",
                    " \n"*70000+"Start end"+"\t"*70000,
                    "Hello"+" "*150000+"later",
                    "a"*65535+" 🦆"+"z"*70000,
                    "  content"+" \n"*70000]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"example.txt"
            for text in fixtures:
                path.write_bytes(b"\xef\xbb\xbf"+text.encode())
                original = path.read_bytes()
                full = path.read_text(encoding="utf-8-sig").strip()
                for limit in (0, 1, 5, 48000, 65536, 200000, None, -1):
                    with self.subTest(length=len(text), limit=limit):
                        expected = full
                        if limit is not None and len(full) > limit:
                            expected = full[:limit]+f"\n[Document truncated at {limit:,} characters]"
                        self.assertEqual(read_attachment(str(path), limit), expected)
                self.assertEqual(path.read_bytes(), original)

    def test_late_invalid_utf8_is_still_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"example.txt"
            path.write_bytes(b"valid text"*20000+b"\xff")
            with self.assertRaises(UnicodeDecodeError):
                read_attachment(str(path), 5)

    def test_empty_and_all_whitespace_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"example.txt"
            for text in ("", "\u2003 \n"*70000):
                path.write_text(text)
                with self.assertRaisesRegex(ValueError, "No readable text"):
                    read_attachment(str(path), 0)


if __name__ == "__main__":
    unittest.main()
