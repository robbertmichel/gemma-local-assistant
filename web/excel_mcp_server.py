"""MCP tools for Excel workbooks deliberately placed in Gemma Files."""

import json
import hashlib
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from typing import Annotated, Literal
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from openpyxl import Workbook, load_workbook
from openpyxl.utils.cell import range_boundaries
from openpyxl.utils import get_column_letter

from web.library import FOLDER
from web.storage import uploaded_path
from web.workbook_audit import MONEY_TOLERANCE, SIMPLE_SUM, audit_path


mcp = FastMCP("Gemma Excel")
OUTPUT = FOLDER / "excel-output"
MAX_BYTES = 50 * 1024 * 1024


def _checked_cells(cells_json: str) -> dict:
    try:
        cells = json.loads(cells_json)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Provide a JSON object of cell values") from exc
    if not isinstance(cells, dict) or not 0 < len(cells) <= 200:
        raise ValueError("Provide 1 to 200 cell values")
    checked = {}
    for address, value in cells.items():
        if (not isinstance(address, str) or not re.fullmatch(r"[A-Za-z]{1,3}[1-9][0-9]{0,6}", address)
                or not isinstance(value, (str, int, float, bool, type(None)))):
            raise ValueError("Use cell addresses and scalar values")
        normalized = address.upper()
        if normalized in checked or int(re.search(r"[0-9]+", normalized).group()) > 1_000_000:
            raise ValueError("Duplicate or invalid cell address")
        checked[normalized] = value
    return checked


def _preview_token(path: Path, sheet: str, cells: dict) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    payload = json.dumps([digest, sheet, cells], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def workbook_path(name: str) -> Path:
    if isinstance(name, str) and name.startswith("@upload/"):
        path = uploaded_path(name.removeprefix("@upload/"))
        if path.suffix.lower() != ".xlsx":
            raise ValueError("Attached file is not an Excel workbook")
        return path
    if not isinstance(name, str) or not name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError("Choose a workbook in Gemma Files")
    path = FOLDER / name
    if (path.suffix.lower() != ".xlsx" or path.is_symlink() or not path.is_file()
            or not path.resolve().is_relative_to(FOLDER.resolve())
            or not 0 < path.stat().st_size <= MAX_BYTES):
        raise ValueError("Workbook is not available in Gemma Files")
    return path


def safe_value(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _check_simple_sum(formula: str, cached, value_sheet, coordinate: str) -> dict:
    match = SIMPLE_SUM.fullmatch(formula)
    if not match:
        return {"status": "unsupported", "reason": "Only simple same-sheet SUM ranges are checked"}
    bounds = range_boundaries(formula[5:-1].replace("$", ""))
    min_col, min_row, max_col, max_row = bounds
    from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
    own_column, own_row = coordinate_from_string(coordinate)
    if min_row <= own_row <= max_row and min_col <= column_index_from_string(own_column) <= max_col:
        return {"status": "unsupported", "reason": "SUM range includes its own formula cell"}
    if max_row - min_row > 10_000 or max_col - min_col > 100:
        return {"status": "unsupported", "reason": "SUM range exceeds check limit"}
    try:
        cached_number = Decimal(str(cached)) if isinstance(cached, (int, float, Decimal)) and not isinstance(cached, bool) else None
    except InvalidOperation:
        cached_number = None
    if cached_number is None or not cached_number.is_finite():
        return {"status": "unverifiable", "reason": "Cached result is missing or nonnumeric"}
    total = Decimal(0)
    for row in value_sheet.iter_rows(min_row=min_row, max_row=max_row,
                                    min_col=min_col, max_col=max_col, values_only=True):
        for item in row:
            if isinstance(item, str) and item.startswith("#"):
                return {"status": "unverifiable", "reason": "SUM range contains a spreadsheet error"}
            if isinstance(item, (int, float, Decimal)) and not isinstance(item, bool):
                try:
                    number = Decimal(str(item))
                except InvalidOperation:
                    return {"status": "unverifiable", "reason": "SUM range contains a nonfinite number"}
                if not number.is_finite():
                    return {"status": "unverifiable", "reason": "SUM range contains a nonfinite number"}
                total += number
    return {"status": "match" if abs(total - cached_number) <= MONEY_TOLERANCE else "mismatch",
            "range": formula[5:-1], "calculated_total": str(total),
            "cached_result": safe_value(cached), "uses_cached_operand_values": True,
            "recalculated_workbook": False}


def output_path(filename: str) -> Path:
    OUTPUT.mkdir(exist_ok=True)
    if OUTPUT.is_symlink() or not OUTPUT.resolve().is_relative_to(FOLDER.resolve()):
        raise ValueError("Excel output folder is unavailable")
    return OUTPUT / filename


@mcp.tool()
def list_workbooks() -> dict:
    """List available .xlsx workbooks in Gemma Files."""
    FOLDER.mkdir(exist_ok=True)
    names = []
    for path in FOLDER.rglob("*.xlsx"):
        relative = path.relative_to(FOLDER)
        if (not path.is_symlink() and path.is_file()
                and not any(part.startswith(".") for part in relative.parts)
                and 0 < path.stat().st_size <= MAX_BYTES):
            names.append(relative.as_posix())
    return {"workbooks": sorted(names, key=str.casefold)}


@mcp.tool()
def inspect_workbook(name: Annotated[str, Field(description="Workbook filename or relative path in Gemma Files")]) -> dict:
    """Show workbook sheets, dimensions, and a small sample of each sheet.

    Args:
        name: Workbook filename or relative path in Gemma Files.
    """
    path = workbook_path(name)
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheets = []
        for sheet in book.worksheets:
            rows, columns = sheet.max_row or 0, sheet.max_column or 0
            sample = ([[safe_value(cell) for cell in row] for row in
                       sheet.iter_rows(min_row=1, max_row=min(rows, 5),
                                       max_col=min(columns, 12), values_only=True)]
                      if rows and columns else [])
            sheets.append({"name": sheet.title, "rows": sheet.max_row,
                           "columns": sheet.max_column, "sample": sample})
        return {"workbook": name, "sheets": sheets}
    finally:
        book.close()


@mcp.tool()
def read_range(name: Annotated[str, Field(description="Workbook filename or relative path in Gemma Files")],
               sheet: Annotated[str, Field(description="Exact worksheet name")],
               cell_range: Annotated[str, Field(description="Bounded Excel range such as A1:D20")]) -> dict:
    """Read up to 100 rows and 20 columns from an Excel range such as A1:D20.

    Args:
        name: Workbook filename or relative path in Gemma Files.
        sheet: Exact worksheet name.
        cell_range: Bounded Excel range such as A1:D20.
    """
    path = workbook_path(name)
    try:
        min_col, min_row, max_col, max_row = range_boundaries(cell_range)
    except (TypeError, ValueError) as exc:
        raise ValueError("Use a range such as A1:D20") from exc
    if not all(isinstance(value, int) and value > 0 for value in (min_col, min_row, max_col, max_row)):
        raise ValueError("Use a bounded range such as A1:D20")
    if max_row - min_row >= 100 or max_col - min_col >= 20:
        raise ValueError("Read at most 100 rows and 20 columns at a time")
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet not in book:
            raise ValueError("Sheet not found")
        values = [[safe_value(cell) for cell in row] for row in
                  book[sheet].iter_rows(min_row=min_row, max_row=max_row,
                                        min_col=min_col, max_col=max_col, values_only=True)]
        return {"workbook": name, "sheet": sheet, "range": cell_range, "values": values}
    finally:
        book.close()


@mcp.tool()
def filter_table(name: Annotated[str, Field(description="Workbook filename or relative path in Gemma Files")],
                 sheet: Annotated[str, Field(description="Exact worksheet name")],
                 column: Annotated[str, Field(description="Exact column header in the table's header row")],
                 condition: Annotated[Literal["equals", "contains", "greater_than", "greater_or_equal", "less_than", "less_or_equal"],
                                      Field(description="Comparison to apply to the selected column")],
                 value: Annotated[str, Field(description="Text to match, or number for ordered comparisons")],
                 result_limit: Annotated[int, Field(description="Maximum matching rows to return, from 1 to 50")],
                 header_row: Annotated[int, Field(description="Row containing column names; defaults to row 1")] = 1) -> dict:
    """Filter an Excel table in Python and return matching rows with exact cell addresses and a full match count. Reads cached formula results without recalculating."""
    if not 1 <= result_limit <= 50 or not 1 <= header_row <= 1000:
        raise ValueError("Use result_limit 1 to 50 and header_row 1 to 1000")
    path = workbook_path(name)
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet not in book:
            raise ValueError("Sheet not found")
        target = book[sheet]
        if (target.max_row or 0) > 100_000 or (target.max_column or 0) > 50:
            raise ValueError("Table exceeds the 100,000-row or 50-column filter limit")
        if header_row > (target.max_row or 0):
            raise ValueError("Header row is outside the worksheet")
        headers = [cell.value for cell in target[header_row]]
        matches = [index for index, header in enumerate(headers) if header == column]
        if len(matches) != 1:
            raise ValueError("Column header must match exactly one column in the header row")
        column_index = matches[0]
        numeric = condition not in {"equals", "contains"}
        if numeric:
            try:
                threshold = Decimal(value)
            except InvalidOperation as exc:
                raise ValueError("Ordered comparisons require a numeric value") from exc
            if not threshold.is_finite():
                raise ValueError("Ordered comparisons require a finite number")
        found = 0
        rows = []
        for row_number, row in enumerate(target.iter_rows(min_row=header_row + 1, values_only=True), header_row + 1):
            actual = row[column_index] if column_index < len(row) else None
            if numeric:
                try:
                    number = Decimal(str(actual)) if isinstance(actual, (int, float, Decimal)) and not isinstance(actual, bool) else None
                except InvalidOperation:
                    number = None
                if number is not None and not number.is_finite():
                    number = None
                match = number is not None and {
                    "greater_than": lambda: number > threshold,
                    "greater_or_equal": lambda: number >= threshold,
                    "less_than": lambda: number < threshold,
                    "less_or_equal": lambda: number <= threshold,
                }[condition]()
            else:
                text = str(actual).casefold() if actual is not None else ""
                wanted = value.casefold()
                match = text == wanted if condition == "equals" else wanted in text
            if not match:
                continue
            found += 1
            if len(rows) < result_limit:
                rows.append({"row": row_number, "cells": {
                    f"{get_column_letter(index)}{row_number}": safe_value(cell)
                    for index, cell in enumerate(row, 1) if cell is not None}})
        formula_book = load_workbook(path, read_only=True, data_only=False)
        try:
            formula_sheet = formula_book[sheet]
            for matched in rows:
                formula_cells = {}
                for index in range(1, len(headers) + 1):
                    address = f"{get_column_letter(index)}{matched['row']}"
                    stored = formula_sheet[address]
                    if stored.data_type == "f":
                        formula_cells[address] = {"formula": stored.value,
                                                  "cached_result": matched["cells"].get(address)}
                if formula_cells:
                    matched["formula_cells"] = formula_cells
        finally:
            formula_book.close()
        return {"workbook": name, "sheet": sheet, "header_row": header_row,
                "headers": {get_column_letter(index): safe_value(header)
                            for index, header in enumerate(headers, 1) if header is not None},
                "filter": {"column": column, "condition": condition, "value": value},
                "matching_count": found, "returned_count": len(rows), "rows": rows,
                "uses_cached_formula_values": True, "recalculated": False}
    finally:
        book.close()


@mcp.tool()
def inspect_cell(name: Annotated[str, Field(description="Workbook filename or relative path in Gemma Files")],
                 sheet: Annotated[str, Field(description="Exact worksheet name")],
                 cell: Annotated[str, Field(description="Cell address such as E67")]) -> dict:
    """Inspect one exact cell, including its stored formula and cached result; this does not recalculate it.

    Args:
        name: Workbook filename or relative path in Gemma Files.
        sheet: Exact worksheet name.
        cell: Cell address such as E67.
    """
    if not isinstance(cell, str) or not re.fullmatch(r"[A-Za-z]{1,3}[1-9][0-9]{0,6}", cell):
        raise ValueError("Use a cell address such as E67")
    path = workbook_path(name)
    formula_book = load_workbook(path, read_only=True, data_only=False)
    value_book = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet not in formula_book:
            raise ValueError("Sheet not found; specify one of the workbook's sheets")
        formula_cell = formula_book[sheet][cell.upper()]
        value_cell = value_book[sheet][cell.upper()]
        arithmetic = (_check_simple_sum(str(formula_cell.value), value_cell.value, value_book[sheet], cell.upper())
                      if formula_cell.data_type == "f" else {"status": "not_formula"})
        return {"workbook": name, "sheet": sheet, "cell": cell.upper(),
                "stored": safe_value(formula_cell.value), "cached_result": safe_value(value_cell.value),
                "is_formula": formula_cell.data_type == "f", "arithmetic_check": arithmetic,
                "recalculated": False}
    finally:
        formula_book.close()
        value_book.close()


@mcp.tool()
def audit_workbook(name: Annotated[str, Field(description="Workbook filename or relative path in Gemma Files")]) -> dict:
    """Audit every sheet without changing the workbook; report formula errors, duplicate transaction IDs, and bank running-balance mismatches with cell references.

    Args:
        name: Workbook filename or relative path in Gemma Files.
    """
    return audit_path(workbook_path(name))


@mcp.tool()
def preview_write_cells(name: Annotated[str, Field(description="Source workbook filename or relative path in Gemma Files")],
                        sheet: Annotated[str, Field(description="Exact worksheet name to edit")],
                        cells_json: Annotated[str, Field(description="JSON object mapping cell addresses to proposed scalar values")]) -> dict:
    """Show exact current and proposed cell values before editing; returns a token required by write_cells."""
    path = workbook_path(name)
    cells = _checked_cells(cells_json)
    book = load_workbook(path, read_only=True, data_only=False)
    try:
        if sheet not in book:
            raise ValueError("Sheet not found")
        target = book[sheet]
        changes = []
        for address, proposed in cells.items():
            cell = target[address]
            if cell.column > 16_384:
                raise ValueError("Invalid cell address")
            changes.append({"cell": address, "current": safe_value(cell.value),
                            "proposed": proposed, "overwrites_existing": cell.value is not None})
        return {"workbook": name, "sheet": sheet, "changes": changes,
                "preview_token": _preview_token(path, sheet, cells), "source_unchanged": True}
    finally:
        book.close()


@mcp.tool()
def write_cells(name: Annotated[str, Field(description="Source workbook filename or relative path in Gemma Files")],
                sheet: Annotated[str, Field(description="Exact worksheet name to edit")],
                cells_json: Annotated[str, Field(description="JSON object mapping cell addresses to scalar values")],
                preview_token: Annotated[str, Field(description="Token returned by preview_write_cells for these exact changes")]) -> dict:
    """Write previewed cells to a NEW workbook copy and verify saved values. Rejected if the source changed.

    Args:
        name: Source workbook filename or relative path in Gemma Files.
        sheet: Exact worksheet name to edit.
        cells_json: JSON object mapping cell addresses to scalar values.
        preview_token: Token from preview_write_cells.
    """
    path = workbook_path(name)
    cells = _checked_cells(cells_json)
    if preview_token != _preview_token(path, sheet, cells):
        raise ValueError("Preview is missing or stale; preview these exact changes again")
    book = load_workbook(path)
    try:
        if sheet not in book:
            raise ValueError("Sheet not found")
        target = book[sheet]
        for address, value in cells.items():
            cell = target[address]
            if cell.column > 16_384:
                raise ValueError("Invalid cell address")
            cell.value = value
        output = output_path(f"{path.stem}-edited-{uuid4().hex[:8]}.xlsx")
        book.save(output)
        verified = load_workbook(output, read_only=True, data_only=False)
        try:
            mismatches = [address for address, value in cells.items()
                          if verified[sheet][address].value != value]
        finally:
            verified.close()
        if mismatches:
            output.unlink()
            raise ValueError("Saved workbook verification failed for: " + ", ".join(mismatches))
        return {"saved_as": output.relative_to(FOLDER).as_posix(),
                "sheet": sheet, "cells_written": len(cells), "verified": True}
    finally:
        book.close()


@mcp.tool()
def create_workbook(name: Annotated[str, Field(description="New .xlsx filename without folders")],
                    sheet: Annotated[str, Field(description="Worksheet name for the new workbook")],
                    rows_json: Annotated[str, Field(description="JSON array of rows with scalar values")]) -> dict:
    """Create a NEW .xlsx workbook in Gemma Files/excel-output from JSON rows (maximum 500 rows, 30 columns).

    Args:
        name: New .xlsx filename without folders.
        sheet: Worksheet name for the new workbook.
        rows_json: JSON array of rows with scalar values.
    """
    if not isinstance(name, str) or not name or Path(name).name != name or not name.lower().endswith(".xlsx"):
        raise ValueError("Use an .xlsx filename without folders")
    rows = json.loads(rows_json)
    if (not isinstance(rows, list) or not 0 < len(rows) <= 500
            or any(not isinstance(row, list) or len(row) > 30 for row in rows)):
        raise ValueError("Provide up to 500 rows and 30 columns")
    if any(not isinstance(value, (str, int, float, bool, type(None))) for row in rows for value in row):
        raise ValueError("Rows must contain scalar values")
    book = Workbook()
    target = book.active
    target.title = sheet[:31] if sheet else "Sheet1"
    for row in rows:
        target.append(row)
    output = output_path(f"{Path(name).stem}-{uuid4().hex[:8]}.xlsx")
    book.save(output)
    verified = load_workbook(output, read_only=True, data_only=False)
    try:
        actual = list(verified[target.title].values)
        if any(list(actual[index][:len(row)]) != row for index, row in enumerate(rows)):
            output.unlink()
            raise ValueError("Saved workbook verification failed")
    finally:
        verified.close()
    return {"saved_as": output.relative_to(FOLDER).as_posix(), "rows": len(rows), "verified": True}


if __name__ == "__main__":
    mcp.run(transport="stdio")
