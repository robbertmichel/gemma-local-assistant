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


if __name__ == "__main__":
    unittest.main()
