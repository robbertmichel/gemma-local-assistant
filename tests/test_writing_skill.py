"""Private drafting preferences are optional, bounded and absent from routine chat."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from web import writing_skill as skill


class WritingSkillTest(unittest.TestCase):
    def test_only_writing_requests_read_private_guidance(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'SKILL.md'
            path.write_text('---\nname: synthetic\n---\nUse short sentences.')
            with patch.object(skill,'SKILL_PATH',path):
                self.assertEqual(skill.writing_instructions('Rewrite this introduction.'),'Use short sentences.')
                self.assertEqual(skill.writing_instructions('Update the README.'),'Use short sentences.')
                self.assertEqual(skill.writing_instructions('What is the weather?'),'')
            with patch.object(skill,'SKILL_PATH') as mock_path:
                self.assertEqual(skill.writing_instructions('What is13 times4?'),'')
                mock_path.open.assert_not_called()

    def test_absent_skill_is_optional_and_oversize_skill_is_not_silently_truncated(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'SKILL.md'
            with patch.object(skill,'SKILL_PATH',path):
                self.assertEqual(skill.writing_instructions('Draft an email.'),'')
                path.write_text('x'*8001)
                with self.assertRaisesRegex(ValueError,'shorten'):
                    skill.writing_instructions('Draft an email.')
