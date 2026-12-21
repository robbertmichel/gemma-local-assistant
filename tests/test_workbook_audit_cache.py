"""Repeated SUM checks must remain exact, read-only and scoped to one sheet."""

import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import Workbook
from openpyxl.worksheet._read_only import ReadOnlyWorksheet

from benchmarks.workbook_audit_comparison import fixture, NS
from web.workbook_audit import audit_path


def rewrite(path: Path, change) -> None:
    with ZipFile(path) as source:
        parts = [(info, source.read(info.filename)) for info in source.infolist()]
    with ZipFile(path, "w") as target:
        for info, data in parts:
            if info.filename.startswith("xl/worksheets/sheet"):
                root = ET.fromstring(data)
                change(info.filename, root)
                data = ET.tostring(root)
            target.writestr(info, data)


class WorkbookAuditCacheTest(unittest.TestCase):
    def test_repeated_ranges_read_once_and_next_audit_observes_changed_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/"sample.xlsx"
            fixture(path, rows=20, repeats=10)
            before = path.read_bytes()
            calls = []
            original = ReadOnlyWorksheet.iter_rows
            def counted(sheet, *args, **kwargs):
                if kwargs.get("values_only") and kwargs.get("max_row") == 20:
                    calls.append(sheet.title)
                return original(sheet, *args, **kwargs)
            with patch.object(ReadOnlyWorksheet, "iter_rows", new=counted):
                result = audit_path(path)
            self.assertEqual(result["finding_counts"]["sum_mismatch"], 1)
            self.assertEqual(result["sheets"][0]["simple_sums_verified"], 10)
            self.assertLessEqual(len(calls), 1)
            self.assertEqual(path.read_bytes(), before)
            def change(_name, root):
                for cell in root.iter(NS+"c"):
                    if cell.get("r") == "A1":
                        cell.find(NS+"v").text = "11"
            rewrite(path, change)
            changed = path.read_bytes()
            self.assertEqual(audit_path(path)["finding_counts"]["sum_mismatch"], 10)
            self.assertEqual(path.read_bytes(), changed)

    def test_sheet_isolation_and_decimal_arithmetic(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/"sheets.xlsx"
            book = Workbook()
            for sheet, values in ((book.active, (0.1, 0.2)), (book.create_sheet("Second"), (1, 2))):
                sheet.append([values[0], "=SUM(A1:A2)"])
                sheet.append([values[1], "=SUM(A1:A2)"])
            book.save(path)
            book.close()
            def cache(name, root):
                for cell in root.iter(NS+"c"):
                    if cell.find(NS+"f") is not None:
                        cell.find(NS+"v").text = "0.3" if name.endswith("sheet1.xml") else "3"
            rewrite(path, cache)
            before = hashlib.sha256(path.read_bytes()).digest()
            result = audit_path(path)
            self.assertEqual(result["finding_counts"].get("sum_mismatch", 0), 0)
            self.assertEqual([sheet["simple_sums_verified"] for sheet in result["sheets"]], [2, 2])
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)
