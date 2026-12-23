"""Excel MCP file boundaries and workbook operations."""

import json
import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openpyxl import Workbook, load_workbook
from local_gemma import _ChatResponse, _messages_for_api

from web import excel_mcp_server as excel
from web.excel_mcp_client import _limit_answer, allowed_tools, run_excel, wants_excel
from web.bookkeeping_skill import review_instructions


class ExcelMCPTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        patcher = patch.object(excel, "FOLDER", self.folder)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(excel, "OUTPUT", self.folder / "excel-output")
        patcher.start()
        self.addCleanup(patcher.stop)
        book = Workbook()
        book.active.title = "Sales"
        book.active.append(["Region", "Revenue"])
        book.active.append(["North", 120])
        book.save(self.folder / "sales.xlsx")

    def test_reads_real_cells_and_rejects_outside_path(self):
        self.assertEqual(excel.read_range("sales.xlsx", "Sales", "A1:B2")["values"],
                         [["Region", "Revenue"], ["North", 120]])
        with self.assertRaises(ValueError):
            excel.workbook_path("../sales.xlsx")
        with self.assertRaises(ValueError):
            excel.read_range("sales.xlsx", "Sales", "A1:Z101")

    def test_filter_table_counts_all_matches_and_cites_exact_rows(self):
        book = load_workbook(self.folder / "sales.xlsx")
        sheet = book["Sales"]
        sheet.append(["South", 50])
        sheet.append(["North", 175])
        sheet.append(["North", 200])
        book.save(self.folder / "sales.xlsx")
        book.close()
        result = excel.filter_table("sales.xlsx", "Sales", "Region", "equals", "North", 1)
        self.assertEqual(result["matching_count"], 3)
        self.assertEqual(result["returned_count"], 1)
        self.assertEqual(result["rows"], [{"row": 2, "cells": {"A2": "North", "B2": 120}}])
        numeric = excel.filter_table("sales.xlsx", "Sales", "Revenue", "greater_than", "150", 5)
        self.assertEqual([row["row"] for row in numeric["rows"]], [4, 5])

    def test_filter_table_rejects_ambiguous_headers_and_bad_limits(self):
        with self.assertRaisesRegex(ValueError, "exactly one"):
            excel.filter_table("sales.xlsx", "Sales", "Missing", "equals", "x", 5)
        with self.assertRaisesRegex(ValueError, "numeric"):
            excel.filter_table("sales.xlsx", "Sales", "Revenue", "greater_than", "many", 5)
        with self.assertRaisesRegex(ValueError, "result_limit"):
            excel.filter_table("sales.xlsx", "Sales", "Region", "equals", "North", 51)
        book = load_workbook(self.folder / "sales.xlsx")
        book["Sales"]["C1"] = "Region"
        book.save(self.folder / "sales.xlsx")
        book.close()
        with self.assertRaisesRegex(ValueError, "exactly one"):
            excel.filter_table("sales.xlsx", "Sales", "Region", "equals", "North", 5)

    def test_filter_table_reports_formula_and_missing_cache(self):
        book = load_workbook(self.folder / "sales.xlsx")
        book["Sales"]["B2"] = "=SUM(B3:B4)"
        book.save(self.folder / "sales.xlsx")
        book.close()
        result = excel.filter_table("sales.xlsx", "Sales", "Region", "equals", "North", 5)
        self.assertEqual(result["rows"][0]["formula_cells"]["B2"],
                         {"formula": "=SUM(B3:B4)", "cached_result": None})

    def test_write_saves_copy_and_preserves_original(self):
        changes = json.dumps({"B2": 145})
        preview = excel.preview_write_cells("sales.xlsx", "Sales", changes)
        self.assertEqual(preview["changes"], [{"cell": "B2", "current": 120,
                                               "proposed": 145, "overwrites_existing": True}])
        result = excel.write_cells("sales.xlsx", "Sales", changes, preview["preview_token"])
        self.assertTrue(result["verified"])
        edited = load_workbook(self.folder / result["saved_as"])
        original = load_workbook(self.folder / "sales.xlsx")
        self.assertEqual(edited["Sales"]["B2"].value, 145)
        self.assertEqual(original["Sales"]["B2"].value, 120)
        edited.close(); original.close()

    def test_write_requires_matching_fresh_preview(self):
        changes = json.dumps({"B2": 145})
        with self.assertRaisesRegex(ValueError, "Preview"):
            excel.write_cells("sales.xlsx", "Sales", changes, "invalid")
        token = excel.preview_write_cells("sales.xlsx", "Sales", changes)["preview_token"]
        with self.assertRaisesRegex(ValueError, "Preview"):
            excel.write_cells("sales.xlsx", "Sales", json.dumps({"B2": 146}), token)
        book = load_workbook(self.folder / "sales.xlsx")
        book["Sales"]["B2"] = 130
        book.save(self.folder / "sales.xlsx")
        book.close()
        with self.assertRaisesRegex(ValueError, "stale"):
            excel.write_cells("sales.xlsx", "Sales", changes, token)

    def test_create_and_intent(self):
        result = excel.create_workbook("plan.xlsx", "Plan", json.dumps([["Task", "Hours"], ["Draw", 4]]))
        self.assertTrue((self.folder / result["saved_as"]).is_file())
        self.assertTrue(result["verified"])
        self.assertTrue(wants_excel("Summarise this spreadsheet"))
        self.assertTrue(wants_excel("What are the totals?", "/tmp/sales.xlsx"))
        self.assertFalse(wants_excel("Explain graphs"))

    def test_read_only_request_does_not_offer_write_tools(self):
        tools = [SimpleNamespace(name=name) for name in ("inspect_workbook", "read_range", "preview_write_cells", "write_cells", "create_workbook")]
        prompt = "check this file for discrepancies; don't alter the file, just report"
        self.assertEqual([tool.name for tool in allowed_tools(prompt, tools)],
                         ["inspect_workbook", "read_range"])
        self.assertEqual(len(allowed_tools("edit the workbook", tools)), 5)
        self.assertTrue(review_instructions("Reconcile this bank statement"))
        self.assertFalse(review_instructions("Show the workbook sheets"))
        self.assertEqual([tool.name for tool in allowed_tools("Correct this bookkeeping ledger", tools)],
                         ["inspect_workbook", "read_range"])

    def test_limit_returns_partial_answer_without_tools(self):
        events = []
        messages = [{"role": "tool", "tool_name": "inspect_cell", "content": "cached result missing"}]
        with patch("web.excel_mcp_client.ollama.chat",
                   return_value=SimpleNamespace(message=SimpleNamespace(content="I checked A1; B1 remains unverified."))) as chat:
            answer = _limit_answer(messages, events.append)
        self.assertIn("remains unverified", answer)
        self.assertEqual(events, [{"type": "token", "text": answer}])
        self.assertEqual(chat.call_args.kwargs["tools"], [])
        self.assertIn("limit has been reached", messages[-1]["content"])

    def test_excess_model_calls_get_matching_tool_results(self):
        calls = [{"id": f"call_{index}", "type": "function", "function": {
            "name": "list_workbooks", "arguments": "{}"}} for index in range(5)]
        first = _ChatResponse({"message": {"content": "", "tool_calls": calls}})
        final = _ChatResponse({"message": {"content": "Done"}})
        events = []
        with patch("web.excel_mcp_client.ollama.chat", side_effect=[first, final]) as model:
            from web.generated_reply import UNVERIFIED
            self.assertEqual(run_excel("list Excel workbooks", [], events.append), UNVERIFIED)
        messages = model.call_args.kwargs["messages"]
        tool_messages = [item for item in messages if item.get("role") == "tool"]
        self.assertEqual(len(tool_messages), 5)
        self.assertIn("skipped", tool_messages[-1]["content"])
        self.assertEqual(len(_messages_for_api(messages)), len(messages))

    def test_audit_reports_cells_and_preserves_workbook(self):
        book = Workbook()
        sheet = book.active
        sheet.title = "Bank"
        sheet.append(["Volgnr", "Datum", "Bedrag", "Saldo na trn", "IBAN"])
        sheet.append([1, "2026-01-02", 10, 110, "account"])
        sheet.append([1, "2026-01-03", 5, 120, "account"])
        sheet["F4"] = "=#REF!+1"
        path = self.folder / "audit.xlsx"
        book.save(path)
        before = hashlib.sha256(path.read_bytes()).digest()
        result = excel.audit_workbook("audit.xlsx")
        after = hashlib.sha256(path.read_bytes()).digest()
        self.assertEqual(before, after)
        self.assertTrue(result["read_only"])
        self.assertEqual(result["finding_counts"]["duplicate_transaction_id"], 1)
        self.assertEqual(result["finding_counts"]["running_balance_mismatch"], 1)
        self.assertEqual(result["finding_counts"]["broken_formula_reference"], 1)
        self.assertIn(("running_balance_mismatch", "D3"),
                      {(finding["type"], finding["cell"]) for finding in result["findings"]})

    def test_inspect_cell_shows_formula_and_cached_result(self):
        book = Workbook()
        sheet = book.active
        sheet["E55"] = 0
        sheet["E56"] = 0
        sheet["E57"] = "=SUM(E55:E56)"
        book.save(self.folder / "cells.xlsx")
        result = excel.inspect_cell("cells.xlsx", "Sheet", "E57")
        self.assertEqual(result["stored"], "=SUM(E55:E56)")
        self.assertIsNone(result["cached_result"])
        self.assertFalse(result["recalculated"])
        self.assertEqual(result["arithmetic_check"]["status"], "unverifiable")

    def test_targeted_sum_detects_cached_mismatch(self):
        book = Workbook()
        sheet = book.active
        sheet["A1"] = 2
        sheet["A2"] = 3
        sheet["A3"] = "=SUM(A1:A2)"
        book.save(self.folder / "totals.xlsx")
        book.close()
        from zipfile import ZIP_DEFLATED, ZipFile
        path = self.folder / "totals.xlsx"
        with ZipFile(path) as source:
            parts = {item.filename: source.read(item.filename) for item in source.infolist()}
        parts["xl/worksheets/sheet1.xml"] = parts["xl/worksheets/sheet1.xml"].replace(
            b"<f>SUM(A1:A2)</f><v />", b"<f>SUM(A1:A2)</f><v>4</v>")
        with ZipFile(path, "w", ZIP_DEFLATED) as output:
            for name, content in parts.items():
                output.writestr(name, content)
        result = excel.inspect_cell("totals.xlsx", "Sheet", "A3")
        self.assertEqual(result["stored"], "=SUM(A1:A2)")
        self.assertEqual(result["cached_result"], 4)
        self.assertEqual(result["arithmetic_check"]["status"], "mismatch")
        self.assertEqual(result["arithmetic_check"]["calculated_total"], "5")


if __name__ == "__main__":
    unittest.main()
