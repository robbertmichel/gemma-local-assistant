"""Task completion must describe verified work, not merely a returned reply."""

import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from web.app import app
from web.task_store import list_tasks
from web import execution_store as store
from web import excel_mcp_server as excel
from web.excel_receipts import WriteLedger


class ExecutionTaskTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        for target, value in (
                ('web.execution_store.DATABASE', self.folder/'receipts/receipts.sqlite'),
                ('web.task_store.TASKS_FILE', self.folder/'tasks.json'),
                ('web.excel_mcp_server.FOLDER', self.folder),
                ('web.excel_mcp_server.OUTPUT', self.folder/'excel-output')):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_generic_reply_completion_does_not_claim_an_action_finished(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch('web.task_store.TASKS_FILE', Path(temporary)/'tasks.json'), \
             patch('web.routes_chat.run_chat', return_value='An explanation only.'):
            response = app.test_client().post('/api/chat', json={
                'prompt': 'Explain this document and its limitations.', 'history': []})
            events = [json.loads(row) for row in response.data.splitlines()]
            self.assertEqual(events[-1]['type'], 'done')
            task = list_tasks()[0]
            self.assertEqual(task['state'], 'done')
            self.assertEqual(task['progress'], 'Reply finished; no external action confirmed.')

    def test_api_tasks_use_verified_partial_unverified_and_stopped_evidence(self):
        for index, mode in enumerate(('verified', 'partial', 'unverified', 'stopped'), 1):
            identifier = f'{index:032x}'
            def work(*args, **kwargs):
                ledger = WriteLedger()
                arguments = {'name': 'synthetic.xlsx', 'sheet': 'Plan', 'rows_json': '[[17]]'}
                if mode != 'unverified':
                    request = ledger.prepare('create_workbook', arguments)
                    ledger.accept(request, excel.create_workbook(**arguments))
                if mode == 'partial':
                    other = dict(arguments, name='uncertain.xlsx')
                    ledger.prepare('create_workbook', other)
                    excel.create_workbook(**other)  # Lost response: persisted pending, no invented receipt.
                    ledger.failed = True
                if mode == 'stopped':
                    raise InterruptedError('Synthetic stop after a verified save')
                return ledger.answer()
            with self.subTest(mode=mode), patch('web.routes_chat.run_chat', side_effect=work):
                response = app.test_client().post('/api/chat', json={
                    'prompt': 'Create an Excel workbook with the document values.',
                    'history': [], 'request_id': identifier})
                events = [json.loads(row) for row in response.data.splitlines()]
                self.assertIn(events[-1]['type'], {'done', 'stopped'})
                task = list_tasks()[0]
                expected = {'verified': 'done', 'partial': 'error', 'unverified': 'error', 'stopped': 'stopped'}
                self.assertEqual(task['state'], expected[mode])
                record = app.test_client().get('/api/executions/'+identifier).get_json()
                self.assertEqual(record['status'], mode)
                if mode == 'partial':
                    self.assertIn('Partially verified', task['progress'])
                if mode == 'stopped':
                    self.assertEqual(record['attempts'][0]['status'], 'verified')

    def test_receipt_endpoint_rejects_bad_or_missing_ids_without_creating_data(self):
        client = app.test_client()
        self.assertEqual(client.get('/api/executions/not-an-id').status_code, 400)
        self.assertEqual(client.get('/api/executions/'+'e'*32).status_code, 404)
        self.assertFalse(store.DATABASE.exists())

    def test_async_cancellation_retains_pending_evidence_and_resets_scope(self):
        from asyncio import CancelledError
        from web.execution_scope import execution_scope, current_execution
        identifier = 'b'*32
        with self.assertRaises(InterruptedError):
            with execution_scope(identifier) as execution:
                execution.begin()
                store.start_attempt(identifier, 'create_workbook', 'b'*64, None, None)
                raise CancelledError()
        record = store.read(identifier)
        self.assertEqual(record['status'], 'stopped')
        self.assertEqual(record['attempts'][0]['status'], 'pending')
        self.assertNotEqual(current_execution().id, identifier)

    def test_transport_failure_after_stop_remains_stopped_and_retains_receipt(self):
        identifier = 'c'*32
        def work(*args, **kwargs):
            ledger = WriteLedger()
            arguments = {'name': 'synthetic.xlsx', 'sheet': 'Plan', 'rows_json': '[[17]]'}
            request = ledger.prepare('create_workbook', arguments)
            ledger.accept(request, excel.create_workbook(**arguments))
            kwargs['cancelled'].set()
            raise RuntimeError('Synthetic transport failure during Stop')
        with patch('web.routes_chat.run_chat', side_effect=work):
            response = app.test_client().post('/api/chat', json={
                'prompt': 'Create an Excel workbook from this document.',
                'history': [], 'request_id': identifier})
            events = [json.loads(row) for row in response.data.splitlines()]
        self.assertEqual(events[-1]['type'], 'stopped')
        self.assertEqual(list_tasks()[0]['state'], 'stopped')
        record = store.read(identifier)
        self.assertEqual(record['status'], 'stopped')
        self.assertEqual(record['attempts'][0]['status'], 'verified')

    def test_replayed_request_cannot_repeat_a_verified_write(self):
        identifier = 'd'*32
        def work(*args, **kwargs):
            ledger = WriteLedger()
            arguments = {'name': 'synthetic.xlsx', 'sheet': 'Plan', 'rows_json': '[[17]]'}
            request = ledger.prepare('create_workbook', arguments)
            ledger.accept(request, excel.create_workbook(**arguments))
            return ledger.answer()
        payload = {'prompt': 'Create an Excel workbook from this document.',
                   'history': [], 'request_id': identifier}
        with patch('web.routes_chat.run_chat', side_effect=work):
            first = app.test_client().post('/api/chat', json=payload)
            self.assertIn(b'"type": "done"', first.data)
            before = store.read(identifier)
            replay = app.test_client().post('/api/chat', json=payload)
            self.assertIn(replay.status_code, (200, 409))
            if replay.status_code == 200:
                self.assertIn(b'"type": "error"', replay.data)
        self.assertEqual(len(list(excel.OUTPUT.glob('*.xlsx'))), 1)
        self.assertEqual(store.read(identifier), before)

    def test_persistence_failure_never_marks_a_saved_file_complete(self):
        def work(*args, **kwargs):
            ledger = WriteLedger()
            arguments = {'name': 'synthetic.xlsx', 'sheet': 'Plan', 'rows_json': '[[17]]'}
            request = ledger.prepare('create_workbook', arguments)
            ledger.accept(request, excel.create_workbook(**arguments))
            with patch.object(store, 'finish', side_effect=store.EvidenceError('Synthetic disk failure')):
                return ledger.answer()
        with patch('web.routes_chat.run_chat', side_effect=work):
            response = app.test_client().post('/api/chat', json={
                'prompt': 'Create an Excel workbook from this document.', 'history': []})
            events = [json.loads(row) for row in response.data.splitlines()]
        self.assertIn("couldn't persist", events[-1]['answer'])
        self.assertNotIn('Reopened and verified', events[-1]['answer'])
        self.assertEqual(list_tasks()[0]['state'], 'error')
        self.assertEqual(len(list(excel.OUTPUT.glob('*.xlsx'))), 1)

    def test_duplicate_active_request_does_not_create_an_orphan_task(self):
        import queue
        import threading
        identifier = 'f'*32
        active = {identifier: (threading.Event(), queue.Queue(), None)}
        with (patch('web.routes_chat._active', active),
              patch('web.routes_chat.add_task') as add):
            response = app.test_client().post('/api/chat', json={
                'prompt': 'Explain this document.', 'history': [], 'request_id': identifier})
        self.assertEqual(response.status_code, 409)
        add.assert_not_called()

    def test_receipt_endpoint_requires_authentication_before_reading_storage(self):
        from flask import Flask
        from web.access import install
        from web.routes_chat import chat_api
        protected = Flask('receipt-auth-fixture', static_folder=None)
        protected.register_blueprint(chat_api)
        values = {'password_hash': 'synthetic-unused-hash', 'session_secret': 'synthetic-secret-'*4,
                  'instance_id': '0123456789abcdef', 'session_hours': '8'}
        with patch('web.access.setting', side_effect=lambda _, key: values[key]):
            install(protected)
        with patch.object(store, 'read') as read:
            response = protected.test_client().get('/api/executions/'+'a'*32)
        self.assertEqual(response.status_code, 401)
        read.assert_not_called()

    def test_client_fields_and_history_cannot_supply_verified_execution(self):
        with patch('web.routes_chat.run_chat', return_value='An explanation only.'):
            response = app.test_client().post('/api/chat', json={
                'prompt': 'Explain this document.', 'execution': {'status': 'verified'},
                'history': [{'role': 'assistant', 'content': 'I saved it.',
                             'execution': {'status': 'verified'}}]})
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'An explanation', response.data)
        self.assertEqual(list_tasks()[0]['progress'], 'Reply finished; no external action confirmed.')
        self.assertFalse(store.DATABASE.exists())
