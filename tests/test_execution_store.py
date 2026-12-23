"""Durable evidence survives crashes, rejects replay and excludes raw inputs."""

import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from web import execution_store as store


class ExecutionStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name)/'receipts/receipts.sqlite'
        patcher = patch.object(store, 'DATABASE', self.database)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.request_id = 'a'*32

    def start(self, value=1, operation='create_workbook'):
        return store.start_attempt(self.request_id, operation, f'{value:064x}',
            'source.xlsx' if operation == 'write_cells' else None,
            'b'*64 if operation == 'write_cells' else None)

    def verify(self, sequence, count=1):
        store.verify_attempt(self.request_id, sequence, 'excel-output/result.xlsx', 'c'*64, count)

    def test_missing_reads_do_not_create_storage(self):
        self.assertIsNone(store.read(self.request_id))
        self.assertFalse(store.exists(self.request_id))
        self.assertFalse(self.database.parent.exists())

    def test_pending_and_verified_receipts_are_durable_and_independent(self):
        store.begin(self.request_id)
        sequence = self.start()
        self.assertEqual(store.read(self.request_id)['attempts'][0]['status'], 'pending')
        self.verify(sequence)
        self.assertEqual(store.finish(self.request_id), ('verified', 1))
        snapshot = store.read(self.request_id)
        self.assertTrue(snapshot['attempts'][0]['verified_at'])
        snapshot['attempts'][0]['status'] = 'invented'
        self.assertEqual(store.read(self.request_id)['attempts'][0]['status'], 'verified')
        self.assertEqual(self.database.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.database.parent.stat().st_mode & 0o777, 0o700)
        before = self.database.read_bytes(), self.database.stat().st_mtime_ns
        store.read(self.request_id)
        self.assertEqual(before, (self.database.read_bytes(), self.database.stat().st_mtime_ns))

    def test_crash_leaves_uncertain_attempt_and_blocks_replay(self):
        output = self.database.parent.parent/'synthetic-write.txt'
        script = ('import os,sys; from pathlib import Path; from web import execution_store as s; '
                  's.DATABASE=Path(sys.argv[1]); s.begin("a"*32); '
                  's.start_attempt("a"*32,"create_workbook","b"*64,None,None); '
                  'Path(sys.argv[2]).write_text("SYNTHETIC_CELL_CONTENT"); os._exit(7)')
        child = subprocess.run([sys.executable, '-c', script, str(self.database), str(output)],
                               capture_output=True, timeout=15)
        self.assertEqual(child.returncode, 7)
        self.assertTrue(output.exists())
        record = store.read(self.request_id)
        self.assertEqual(record['status'], 'processing')
        self.assertEqual(record['attempts'][0]['status'], 'pending')
        self.assertNotIn(b'SYNTHETIC_CELL_CONTENT', self.database.read_bytes())
        with self.assertRaises(store.EvidenceError):
            store.begin(self.request_id)
        with self.assertRaisesRegex(store.EvidenceError, 'uncertain'):
            self.start(2)
        self.assertEqual(store.finish(self.request_id, failed=True), ('unverified', 0))

    def test_partial_and_stopped_requests_preserve_verified_results(self):
        store.begin(self.request_id)
        self.verify(self.start())
        second = self.start(2)
        store.invalidate(self.request_id, second)
        self.assertEqual(store.finish(self.request_id, failed=True), ('partial', 1))
        store.stop(self.request_id)
        record = store.read(self.request_id)
        self.assertEqual(record['status'], 'stopped')
        self.assertEqual([row['status'] for row in record['attempts']], ['verified', 'unverified'])
        with self.assertRaises(store.EvidenceError):
            store.verify_attempt(self.request_id, second, 'excel-output/late.xlsx', 'c'*64, 1)

    def test_strict_ids_types_paths_and_counts_are_checked_before_writes(self):
        for value in (None, True, 1, '', 'A'*32, '../'+'a'*32):
            with self.subTest(value=value), self.assertRaises(store.EvidenceError):
                store.begin(value)
        self.assertFalse(self.database.exists())
        store.begin(self.request_id)
        for offset, source in enumerate(('../source.xlsx', '/source.xlsx', 'plain.txt', '@upload/invalid'), 1):
            candidate = f'{offset:032x}'
            store.begin(candidate)
            with self.subTest(source=source), self.assertRaises(store.EvidenceError):
                store.start_attempt(candidate, 'write_cells', 'b'*64, source, 'c'*64)
            self.assertEqual(store.read(candidate)['attempts'], [])
        sequence = self.start(operation='write_cells')
        for count in (True, 0, 201, 501, 1.0):
            with self.subTest(count=count), self.assertRaises(store.EvidenceError):
                self.verify(sequence, count)
        for path in ('../result.xlsx', 'excel-output//result.xlsx', 'elsewhere/result.xlsx'):
            with self.subTest(path=path), self.assertRaises(store.EvidenceError):
                store.verify_attempt(self.request_id, sequence, path, 'c'*64, 1)
        with self.assertRaises(store.EvidenceError):
            store.finish(self.request_id, failed=1)
        with self.assertRaises(TypeError):
            store.finish(self.request_id, unknown=True)
        self.assertEqual(store.read(self.request_id)['attempts'][0]['status'], 'pending')

    def test_duplicate_verification_and_attempt_limit_are_enforced(self):
        store.begin(self.request_id)
        for number in range(1, 41):
            sequence = self.start(number)
            self.assertEqual(sequence, number)
            self.verify(sequence)
        before = store.read(self.request_id)
        with self.assertRaises(store.EvidenceError):
            self.verify(1)
        with self.assertRaises(store.EvidenceError):
            self.start(41)
        self.assertEqual(store.read(self.request_id), before)
        self.assertEqual(store.finish(self.request_id), ('verified', 40))

    def test_unknown_storage_versions_and_public_permissions_fail_closed(self):
        store.begin(self.request_id)
        self.database.chmod(0o644)
        with self.assertRaises(store.EvidenceError):
            store.read(self.request_id)
        self.database.chmod(0o600)
        with sqlite3.connect(self.database) as connection:
            connection.execute('PRAGMA user_version=99')
        before = self.database.read_bytes()
        with self.assertRaises(store.EvidenceError):
            store.read(self.request_id)
        self.assertEqual(self.database.read_bytes(), before)

    def test_concurrent_requests_stay_separate_and_only_one_id_claim_wins(self):
        from concurrent.futures import ThreadPoolExecutor
        def claim(_):
            try:
                store.begin(self.request_id)
                return True
            except store.EvidenceError:
                return False
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(claim, range(4))), 1)
        def independent(number):
            request_id = f'{number:032x}'
            store.begin(request_id)
            sequence = store.start_attempt(request_id, 'create_workbook', f'{number:064x}', None, None)
            store.verify_attempt(request_id, sequence, f'excel-output/{number}.xlsx', 'c'*64, 1)
            return store.finish(request_id)
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(independent, range(1, 9))), [('verified', 1)]*8)
