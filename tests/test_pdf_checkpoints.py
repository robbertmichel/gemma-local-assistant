"""Chapter checkpoints persist and select the latest unfinished PDF task."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pdf_checkpoints import latest_checkpoint, open_checkpoint, save_checkpoint


class CheckpointTest(unittest.TestCase):
    def test_approved_narration_changes_invalidate_only_the_relevant_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); source = root/'book.pdf'; source.write_bytes(b'same content')
            with patch('pdf_checkpoints.ROOT', root/'checkpoints'):
                location, data = open_checkpoint(str(source), 'Total?', 'discussion',
                                                 page_overrides={1: 'Total 41'})
                data.update(complete=True, final='41'); save_checkpoint(location, data)
                same, saved = open_checkpoint(str(source), 'Total?', 'discussion',
                                              page_overrides={1: 'Total 41'})
                self.assertEqual(same, location); self.assertEqual(saved['final'], '41')
                changed, fresh = open_checkpoint(str(source), 'Total?', 'discussion',
                                                  page_overrides={1: 'Total 35'})
                self.assertNotEqual(changed, location); self.assertFalse(fresh['complete'])
                self.assertEqual(fresh['chapters'], []); self.assertNotIn('final', fresh)
                self.assertEqual(data['final'], '41')
                ordered, _ = open_checkpoint(str(source), 'Total?', 'discussion',
                                              page_overrides={2: 'B', 1: 'A'})
                reordered, _ = open_checkpoint(str(source), 'Total?', 'discussion',
                                                page_overrides={1: 'A', 2: 'B'})
                self.assertEqual(ordered, reordered)
                for bad in ([], {True: 'A'}, {0: 'A'}, {'1': 'A'}, {1: None}):
                    with self.subTest(bad=bad), self.assertRaises(ValueError):
                        open_checkpoint(str(source), 'Total?', 'discussion', page_overrides=bad)

    def test_review_gate_is_checked_before_replaying_completed_answers(self):
        import document_chat
        import pdf_reference_lists
        for module, call in ((document_chat, lambda: document_chat.discuss_pdf(
                'book.pdf', 'Total?', 'model', lambda messages: self.fail('Model called'))),
                (pdf_reference_lists, lambda: pdf_reference_lists.extract_reference_lists(
                    'book.pdf', 'List references', 'model', lambda event: None))):
            with self.subTest(module=module.__name__), \
                    patch.object(module, 'reviewed_page_text', side_effect=ValueError('Needs review')), \
                    patch.object(module, 'open_checkpoint', return_value=(Path('/unused'),
                        {'complete': True, 'chapters': [], 'final': 'stale'})) as opened:
                with self.assertRaisesRegex(ValueError, 'Needs review'):
                    call()
                opened.assert_not_called()

    def test_save_and_resume_by_pdf_content(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = root / "book.pdf"
            second = root / "copy.pdf"
            first.write_bytes(b"same PDF content")
            second.write_bytes(first.read_bytes())
            with patch("pdf_checkpoints.ROOT", root / "checkpoints"):
                location, data = open_checkpoint(str(first), "List regulations", "references")
                data["chapters"].append({"title": "Chapter 1", "block": "Results"})
                save_checkpoint(location, data)
                self.assertEqual(latest_checkpoint(str(second))["chapters"][0]["title"], "Chapter 1")
                _, restored = open_checkpoint(str(second), "List regulations", "references")
                self.assertEqual(restored["chapters"][0]["block"], "Results")
                restored["complete"] = True
                save_checkpoint(location, restored)
                self.assertIsNone(latest_checkpoint(str(second)))


if __name__ == "__main__":
    unittest.main()
