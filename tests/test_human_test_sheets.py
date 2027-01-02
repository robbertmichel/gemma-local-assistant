"""Private sheets retain inline answers and never mix computers."""
import copy
import fcntl
from pathlib import Path
import tempfile
import unittest

import prepare_human_tests as sheets


def plan():
    test=dict(id='CHECK-1',title='One combined check',steps=['Open the panel.','Record what happens.'],
              task_refs=[70,71],evidence_revision='a'*64)
    return dict(version=1,source_revision='a'*40,machines={key:dict(label=key,
        notes=['Use the normal app.'],already_verified=['Passed unchanged checks are retained.'],
        not_ready=['Other hardware remains pending.'],tests=[copy.deepcopy(test)]) for key in sheets.MACHINES})


class HumanTestSheetsTest(unittest.TestCase):
    def test_rerun_preserves_inline_answers_byte_for_byte_and_permissions(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);value=plan();before=copy.deepcopy(value)
            sheets.prepare(value,'small',root);path=root/'tests/HUMAN_TESTS.md'
            with path.open('a') as stream:stream.write('\nMy answer: speech was quick; keep these words.\n')
            saved=path.read_bytes();result=sheets.prepare(value,'small',root)
            self.assertEqual(path.read_bytes(),saved);self.assertEqual(result['added'],[])
            self.assertEqual(value,before);self.assertEqual(path.stat().st_mode & 0o077,0)
            value['source_revision']='b'*40;value['machines']['small']['tests'][0]['task_refs']=[69,70]
            sheets.prepare(value,'small',root);self.assertEqual(path.read_bytes(),saved)

    def test_substantive_update_appends_and_keeps_old_answers(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);value=plan();sheets.prepare(value,'m5',root)
            path=root/'tests/HUMAN_TESTS.md';saved=path.read_bytes()+b'\nMy result: works.\n';path.write_bytes(saved)
            value['machines']['m5']['tests'][0]['steps'].append('A newly required observation.')
            result=sheets.prepare(value,'m5',root)
            self.assertEqual(result['added'],['CHECK-1']);self.assertTrue(path.read_bytes().startswith(saved))
            self.assertEqual(path.read_text().count('My result: works.'),1)

    def test_invalid_or_duplicate_plans_fail_before_file_creation(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            values=[dict(plan(),version=True),dict(plan(),unknown=1)]
            duplicate=plan();duplicate['machines']['m5']['tests']*=2;values.append(duplicate)
            bad=plan();bad['machines']['m5']['tests'][0]['task_refs']=[True];values.append(bad)
            for value in values:
                with self.assertRaises(ValueError):sheets.prepare(value,'m5',root)
            self.assertFalse((root/'tests').exists())
            with self.assertRaises(ValueError):sheets.unique([('version',1),('version',2)])

    def test_wrong_machine_and_symlinks_never_replace_existing_data(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);value=plan();sheets.prepare(value,'intel',root)
            path=root/'tests/HUMAN_TESTS.md';saved=path.read_bytes()
            with self.assertRaises(ValueError):sheets.prepare(value,'small',root)
            self.assertEqual(path.read_bytes(),saved)
            path.unlink();target=root/'private-answer';target.write_text('keep')
            path.symlink_to(target)
            with self.assertRaises(OSError):sheets.prepare(value,'intel',root)
            self.assertEqual(target.read_text(),'keep')

    def test_status_checks_lease_without_loading_models(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);self.assertFalse(sheets.busy(root))
            lock=root/'benchmarks/gemma_mtp/app-server.lock';lock.parent.mkdir(parents=True)
            with lock.open('w') as stream:
                fcntl.flock(stream,fcntl.LOCK_EX);self.assertTrue(sheets.busy(root))
            self.assertFalse(sheets.busy(root))

    def test_locked_or_invalid_utf8_answers_are_preserved(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);value=plan();sheets.prepare(value,'m5',root)
            path=root/'tests/HUMAN_TESTS.md';original=path.read_bytes()
            with path.open('r+b') as stream:
                fcntl.flock(stream,fcntl.LOCK_EX)
                with self.assertRaises(BlockingIOError):sheets.prepare(value,'m5',root)
            self.assertEqual(path.read_bytes(),original)
            path.write_bytes(original+b'\xff')
            with self.assertRaises(UnicodeDecodeError):sheets.prepare(value,'m5',root)
            self.assertEqual(path.read_bytes(),original+b'\xff')
