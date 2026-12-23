"""Excel completion must follow actual current-request file verification."""

import unittest
import json
import tempfile
from pathlib import Path
from dataclasses import FrozenInstanceError, replace
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

from local_gemma import _ChatResponse
from web.excel_mcp_client import run_excel
from web import excel_mcp_server as excel
from web.excel_receipts import WriteLedger, prepare_write, verify_write, result_payload
from web.execution_scope import execution_scope, current_execution
from web import execution_store as store
from uuid import uuid4


class ExcelCompletionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        patcher = patch('web.execution_store.DATABASE', Path(temporary.name)/'receipts/receipts.sqlite')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_write_request_without_tool_result_cannot_claim_saved(self):
        false_claim = 'I have saved and verified your new workbook.'
        response = _ChatResponse({'message': {'content': false_claim}})
        events = []
        with patch('web.excel_mcp_client.ollama.chat', return_value=response):
            answer = run_excel('Create a new Excel workbook.', [], events.append)
        self.assertNotEqual(answer, false_claim)
        self.assertIn('no verified', answer.lower())
        self.assertEqual(events, [{'type': 'token', 'text': answer}])


class ExcelReceiptFileTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        patcher = patch('web.execution_store.DATABASE', self.folder/'receipts/receipts.sqlite')
        patcher.start()
        self.addCleanup(patcher.stop)
        for field, value in (('FOLDER', self.folder), ('OUTPUT', self.folder/'excel-output')):
            patcher = patch.object(excel, field, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        book = Workbook()
        book.active.title = 'Plan'
        book.active['A1'] = 1
        book.save(self.folder/'source.xlsx')
        book.close()
        self.arguments = {'name': 'new.xlsx', 'sheet': 'Plan', 'rows_json': '[["Task", 2]]'}

    def created(self, ledger=None):
        ledger = ledger or WriteLedger()
        request = ledger.prepare('create_workbook', self.arguments)
        result = excel.create_workbook(**self.arguments)
        return ledger, request, result

    def test_create_receipt_is_independent_of_argument_mutation(self):
        ledger, request, result = self.created()
        self.arguments['sheet'] = 'Changed later'
        ledger.accept(request, result)
        self.assertIn('verified 1 row.', ledger.answer())
        self.assertIn(result['saved_as'], ledger.answer())
        with self.assertRaises(FrozenInstanceError):
            request.operation = 'unknown'

    def test_write_receipt_checks_values_and_keeps_source(self):
        arguments = {'name': 'source.xlsx', 'sheet': 'Plan', 'cells_json': '{"A1": 17}'}
        arguments['preview_token'] = excel.preview_write_cells(**arguments)['preview_token']
        ledger = WriteLedger()
        request = ledger.prepare('write_cells', arguments)
        result = excel.write_cells(**arguments)
        ledger.accept(request, result)
        self.assertIn('verified 1 cell.', ledger.answer())
        book = load_workbook(self.folder/'source.xlsx')
        self.assertEqual(book['Plan']['A1'].value, 1)
        book.close()

    def test_missing_malformed_unknown_and_boolean_receipts_are_rejected(self):
        _, request, result = self.created()
        bad = (None, {}, dict(result, rows=True), dict(result, verified=1),
               dict(result, unexpected=True), dict(result, rows=2),
               dict(result, saved_as='../source.xlsx'), dict(result, saved_as='source.xlsx'))
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                verify_write(request, value)
        self.assertEqual(result['rows'], 1)

    def test_stale_output_and_source_cannot_confirm_completion(self):
        ledger, request, result = self.created()
        ledger.accept(request, result)
        output = self.folder/result['saved_as']
        book = load_workbook(output)
        book['Plan']['A1'] = 'Changed'
        book.save(output)
        book.close()
        self.assertIn('no verified', ledger.answer())
        self.assertTrue(output.exists())

    def test_duplicate_and_borrowed_requests_are_not_accepted(self):
        ledger, request, result = self.created()
        with self.assertRaisesRegex(ValueError, 'already attempted'):
            ledger.prepare('create_workbook', self.arguments)
        ledger.accept(request, result)
        with self.assertRaises(ValueError):
            ledger.accept(request, result)
        other = WriteLedger()
        other.prepare('create_workbook', self.arguments)
        with self.assertRaises(ValueError):
            other.accept(replace(request), result)
        with self.assertRaises(ValueError):
            verify_write(prepare_write('create_workbook', self.arguments), result)

    def test_source_change_after_tool_result_invalidates_receipt(self):
        arguments = {'name': 'source.xlsx', 'sheet': 'Plan', 'cells_json': '{"A1": 17}'}
        arguments['preview_token'] = excel.preview_write_cells(**arguments)['preview_token']
        ledger = WriteLedger()
        request = ledger.prepare('write_cells', arguments)
        result = excel.write_cells(**arguments)
        ledger.accept(request, result)
        source = self.folder/'source.xlsx'
        source.write_bytes(source.read_bytes()+b'changed')
        with self.assertRaisesRegex(ValueError, 'Source changed'):
            verify_write(request, result)
        self.assertIn('no verified', ledger.answer())

    def test_boolean_cell_cannot_be_substituted_for_numeric_one(self):
        self.arguments['rows_json'] = '[[true]]'
        _, request, result = self.created()
        output = self.folder/result['saved_as']
        book = load_workbook(output)
        book['Plan']['A1'] = 1
        book.save(output)
        book.close()
        with self.assertRaisesRegex(ValueError, 'values'):
            verify_write(request, result)

    def test_partial_completion_reports_only_verified_copy(self):
        ledger, request, result = self.created()
        ledger.accept(request, result)
        ledger.failed = True
        answer = ledger.answer()
        self.assertIn(result['saved_as'], answer)
        self.assertIn('remain unverified or unfinished', answer)
        self.assertIn('not recalculated', answer)

    def test_malformed_nested_and_duplicate_arguments_are_rejected(self):
        for rows in ('null', '[1]', '[[{}]]', '[[NaN]]', '[]', '[[]]',
                     json.dumps([[1]*31]), json.dumps([[1]]*501)):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                prepare_write('create_workbook', dict(self.arguments, rows_json=rows))
        for value in (True, 1, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                prepare_write('create_workbook', dict(self.arguments, sheet=value))
        with self.assertRaises(ValueError):
            prepare_write('create_workbook', dict(self.arguments, unknown='value'))
        duplicate = {'name': 'source.xlsx', 'sheet': 'Plan', 'preview_token': 'token',
                     'cells_json': '{"A1": 1, "A1": 2}'}
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            prepare_write('write_cells', duplicate)

    def test_client_uses_actual_success_failure_and_duplicate_call_receipts(self):
        from contextlib import asynccontextmanager
        from types import SimpleNamespace
        from unittest.mock import AsyncMock

        for error, duplicate, model_error in ((False, False, False), (True, False, False),
                                             (False, True, False), (False, False, True)):
            with self.subTest(error=error, duplicate=duplicate, model_error=model_error):
                async def call_tool(name, arguments):
                    record = store.read(current_execution().id)
                    self.assertEqual(record['attempts'][-1]['status'], 'pending')
                    self.assertNotIn('Task', json.dumps(record))
                    result = None if error else excel.create_workbook(**arguments)
                    return SimpleNamespace(isError=error, structuredContent=result, content=[])

                tool = SimpleNamespace(name='create_workbook', description='Create a workbook',
                    inputSchema={'type': 'object', 'properties': {
                        name: {'type': 'string'} for name in self.arguments},
                        'required': list(self.arguments), 'additionalProperties': False})
                session = SimpleNamespace(initialize=AsyncMock(),
                    list_tools=AsyncMock(return_value=SimpleNamespace(tools=[tool])),
                    call_tool=AsyncMock(side_effect=call_tool))

                @asynccontextmanager
                async def connection(*args):
                    yield (None, None)

                @asynccontextmanager
                async def client(*args):
                    yield session

                calls = [{'id': 'first', 'type': 'function', 'function': {
                    'name': 'create_workbook', 'arguments': json.dumps(self.arguments)}}]
                if duplicate:
                    calls.append(dict(calls[0], id='duplicate'))
                first = _ChatResponse({'message': {'content': '', 'tool_calls': calls}})
                false_claim = 'I updated your bank account and finished everything.'
                final = _ChatResponse({'message': {'content': false_claim}})
                if model_error:
                    final = RuntimeError('Model disconnected after saving')
                events = []
                with (execution_scope(uuid4().hex) as execution,
                      patch('web.excel_mcp_client.stdio_client', connection),
                      patch('web.excel_mcp_client.ClientSession', client),
                      patch('web.excel_mcp_client.ollama.chat', side_effect=[first, final])):
                    answer = run_excel('Create an Excel workbook.', [], events.append)
                session.call_tool.assert_awaited_once()
                self.assertNotIn(false_claim, answer)
                if error:
                    self.assertIn('no verified', answer)
                else:
                    self.assertIn('Reopened and verified', answer)
                if duplicate or model_error:
                    self.assertIn('remain unverified or unfinished', answer)
                self.assertEqual(events[-1], {'type': 'token', 'text': answer})
                record = store.read(execution.id)
                expected = 'unverified' if error else 'partial' if duplicate or model_error else 'verified'
                self.assertEqual(record['status'], expected)

    def test_real_mcp_transport_returns_verifiable_create_and_edit_results(self):
        import asyncio
        import sys
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        # The child deliberately uses this synthetic folder, never Gemma Files.
        bootstrap = ('import sys; from pathlib import Path; '
                     'from web import excel_mcp_server as server; '
                     'server.FOLDER=Path(sys.argv[1]); '
                     'server.OUTPUT=server.FOLDER/"excel-output"; '
                     'server.mcp.run(transport="stdio")')
        params = StdioServerParameters(command=sys.executable,
            args=['-c', bootstrap, str(self.folder)], cwd=str(Path.cwd()))
        ledger = WriteLedger()

        async def exercise():
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    request = ledger.prepare('create_workbook', self.arguments)
                    created = await session.call_tool('create_workbook', arguments=self.arguments)
                    self.assertFalse(created.isError)
                    ledger.accept(request, result_payload(created))
                    arguments = {'name': 'source.xlsx', 'sheet': 'Plan',
                                 'cells_json': '{"A1": 17}'}
                    preview = await session.call_tool('preview_write_cells', arguments=arguments)
                    self.assertFalse(preview.isError)
                    arguments['preview_token'] = result_payload(preview)['preview_token']
                    request = ledger.prepare('write_cells', arguments)
                    edited = await session.call_tool('write_cells', arguments=arguments)
                    self.assertFalse(edited.isError)
                    ledger.accept(request, result_payload(edited))

        asyncio.run(exercise())
        answer = ledger.answer()
        self.assertIn('verified 1 row.', answer)
        self.assertIn('verified 1 cell.', answer)
        self.assertNotIn('remain unverified', answer)

    def test_direct_mcp_json_requires_success_single_block_and_unique_keys(self):
        from types import SimpleNamespace

        def result(text, **overrides):
            fields = {'isError': False, 'structuredContent': None,
                      'content': [SimpleNamespace(type='text', text=text)]}
            return SimpleNamespace(**dict(fields, **overrides))

        self.assertEqual(result_payload(result('{"verified":true}')), {'verified': True})
        for value in (result('{}', isError=True), result('{}', isError=None),
                      result('{}', content=[]), result('not JSON'),
                      result('{"verified":true,"verified":false}'),
                      result(' '*16001)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                result_payload(value)

    def test_row_boundaries_and_symlink_output_are_checked_before_writes(self):
        valid = dict(self.arguments, rows_json=json.dumps([[1]*30]*500))
        self.assertEqual(prepare_write('create_workbook', valid).operation, 'create_workbook')
        outside = self.folder/'different-folder'
        outside.mkdir()
        excel.OUTPUT.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'output folder'):
            prepare_write('create_workbook', self.arguments)
