"""Focused checks for the model-to-MCP boundary."""

import asyncio
import unittest

from local_gemma import _Message, _messages_for_api
from web.excel_mcp_server import mcp
from web.tool_checks import lint_tools, validate_call


class ToolChecksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = asyncio.run(mcp.list_tools())
        cls.schemas = {tool.name: tool.inputSchema for tool in cls.tools}

    def test_excel_manifest_is_clear_and_valid(self):
        self.assertEqual(lint_tools(self.tools), [])

    def test_valid_call(self):
        arguments = {"name": "sample.xlsx", "sheet": "Sheet1", "cell_range": "A1:B2"}
        self.assertEqual(validate_call("read_range", arguments, self.schemas), (arguments, None))

    def test_rejects_bad_calls_before_execution(self):
        cases = [
            ("missing", {}, "Unknown tool"),
            ("read_range", {"name": "sample.xlsx"}, "required property"),
            ("inspect_workbook", {"name": "sample.xlsx", "extra": 1}, "Unknown argument"),
            ("inspect_workbook", {"name": 42}, "not of type"),
            ("inspect_workbook", "{bad", "Invalid JSON"),
        ]
        for name, arguments, expected in cases:
            with self.subTest(name=name, arguments=arguments):
                parsed, error = validate_call(name, arguments, self.schemas)
                self.assertIsNone(parsed)
                self.assertIn(expected, error)

    def test_bad_model_json_reaches_tool_validator(self):
        message = _Message({"tool_calls": [{"id": "call_1", "function": {
            "name": "inspect_workbook", "arguments": "{bad"}}]})
        _, error = validate_call(message.tool_calls[0].function.name,
                                 message.tool_calls[0].function.arguments, self.schemas)
        self.assertIn("Invalid JSON", error)

    def test_every_requested_call_has_a_corresponding_result(self):
        calls = [{"id": f"call_{index}", "function": {"name": "list_workbooks", "arguments": {}}}
                 for index in range(5)]
        messages = [{"role": "assistant", "content": "", "tool_calls": calls}]
        messages.extend({"role": "tool", "tool_name": "list_workbooks", "content": "skipped"}
                        for _ in calls)
        converted = _messages_for_api(messages)
        self.assertEqual([item["tool_call_id"] for item in converted[1:]],
                         [call["id"] for call in calls])

    def test_malformed_names_never_crash_the_validator(self):
        for name in (None, True, 1, [], {}):
            with self.subTest(name=name):
                parsed, error = validate_call(name, {}, self.schemas)
                self.assertIsNone(parsed)
                self.assertTrue(error)

    def test_duplicate_keys_survive_transport_until_rejected(self):
        arguments = '{"name":"first.xlsx","name":"second.xlsx"}'
        message = _Message({'tool_calls': [{'function': {
            'name': 'inspect_workbook', 'arguments': arguments}}]})
        parsed, error = validate_call('inspect_workbook', message.tool_calls[0].function.arguments, self.schemas)
        self.assertIsNone(parsed)
        self.assertIn('Duplicate', error)

    def test_non_json_and_nonfinite_values_are_rejected(self):
        schemas = {'sample': {'type': 'object', 'properties': {'value': {'type': 'number'}}}}
        for arguments in ('{"value":NaN}', '{"value":1e309}', {'value': float('inf')},
                          {'value': (1, 2)}, False, None, {1: 'bad'}):
            with self.subTest(arguments=arguments):
                parsed, error = validate_call('sample', arguments, schemas)
                self.assertIsNone(parsed)
                self.assertTrue(error)

    def test_successful_arguments_have_no_nested_aliases(self):
        original = {'items': [{'value': 17}]}
        schema = {'sample': {'type': 'object', 'properties': {'items': {
            'type': 'array', 'items': {'type': 'object', 'properties': {'value': {'type': 'integer'}}}}}}}
        parsed, error = validate_call('sample', original, schema)
        self.assertIsNone(error)
        parsed['items'][0]['value'] = 40
        self.assertEqual(original['items'][0]['value'], 17)

    def test_false_and_null_arguments_are_not_converted_to_empty_objects(self):
        for value in (False, None, [], 0):
            message = _Message({'tool_calls': [{'function': {
                'name': 'list_workbooks', 'arguments': value}}]})
            parsed, error = validate_call('list_workbooks', message.tool_calls[0].function.arguments, self.schemas)
            self.assertIsNone(parsed)
            self.assertTrue(error)
        valid = _Message({'tool_calls': [{'function': {'name': 'list_workbooks'}}]})
        self.assertEqual(valid.tool_calls[0].function.arguments, {})

    def test_bad_tool_batches_are_rejected_before_any_call_can_run(self):
        from local_gemma import RequestError
        def call(identifier):
            return {'id': identifier, 'function': {'name': 'list_workbooks', 'arguments': {}}}
        for calls in ([call('same'), call('same')], [call(True)], [call('')],
                      [call(str(i)) for i in range(41)], {}, [None]):
            with self.subTest(calls=calls), self.assertRaises(RequestError):
                _Message({'tool_calls': calls})

    def test_argument_size_depth_cycle_and_boolean_integer_boundaries(self):
        import json
        from tool_arguments import copy_object, MAX_BYTES
        value = {'value': 'x'*(MAX_BYTES-len(json.dumps({'value': ''})))}
        self.assertEqual(len(json.dumps(copy_object(value))), MAX_BYTES)
        with self.assertRaises(ValueError):
            copy_object({'value': value['value']+'x'})
        cycle = {}; cycle['value'] = cycle
        for arguments in (cycle, '{"value":'+'['*2000+'0'+']'*2000+'}'):
            with self.subTest(kind=type(arguments)), self.assertRaises(ValueError):
                copy_object(arguments)
        self.assertIs(cycle['value'], cycle)
        schema = {'sample': {'type': 'object', 'properties': {'value': {'type': 'integer'}}}}
        self.assertIsNotNone(validate_call('sample', {'value': True}, schema)[1])

    def test_three_invalid_calls_stop_without_invoking_mcp_tools(self):
        from unittest.mock import patch, AsyncMock
        from local_gemma import _ChatResponse
        from web.excel_mcp_client import run_excel
        response = _ChatResponse({'message': {'tool_calls': [{'id': 'invalid', 'function': {
            'name': 'list_workbooks', 'arguments': False}}]}})
        events = []
        with (patch('web.excel_mcp_client.ollama.chat', return_value=response) as model,
              patch('web.excel_mcp_client.ClientSession.call_tool', new_callable=AsyncMock) as tool):
            answer = run_excel('List Excel workbooks.', [], events.append)
        self.assertEqual(model.call_count, 3)
        tool.assert_not_awaited()
        self.assertIn('three invalid tool calls', answer)
        self.assertEqual(events[-1], {'type': 'token', 'text': answer})


if __name__ == "__main__":
    unittest.main()
