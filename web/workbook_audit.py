"""Deterministic, read-only checks over an entire XLSX workbook."""

from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache, partial
from pathlib import Path
import re

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import range_boundaries


MAX_FINDINGS = 120
MONEY_TOLERANCE = Decimal("0.01")
ERRORS = {"#REF!", "#DIV/0!", "#VALUE!", "#NUM!", "#NAME?", "#N/A", "#NULL!"}
SIMPLE_SUM = re.compile(r"^=SUM\(\$?([A-Z]{1,3})\$?([1-9][0-9]*):\$?([A-Z]{1,3})\$?([1-9][0-9]*)\)$", re.I)


def _money(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _label(value):
    return re.sub(r"\s+", " ", str(value or "")).casefold().strip()


def _header(sheet):
    for row_number, row in enumerate(sheet.iter_rows(min_row=1, max_row=min(sheet.max_row or 0, 12)), 1):
        labels = {_label(cell.value): cell.column for cell in row if cell.value is not None}
        amount = next((column for label, column in labels.items() if label == "bedrag" or label == "amount"), None)
        balance = next((column for label, column in labels.items() if "saldo na trn" in label or "balance after" in label), None)
        if amount and balance:
            account = next((column for label, column in labels.items() if "iban" in label or label == "account"), None)
            transaction = next((column for label, column in labels.items() if label in {"volgnr", "transaction id", "transaction number"}), None)
            date_column = next((column for label, column in labels.items() if label in {"datum", "date"}), None)
            return {"row": row_number, "amount": amount, "balance": balance,
                    "account": account, "transaction": transaction, "date": date_column}
    return None


def _range_total(sheet, min_col: int, min_row: int, max_col: int, max_row: int) -> Decimal | None:
    total = Decimal(0)
    for row in sheet.iter_rows(min_row=min_row, max_row=max_row,
                               min_col=min_col, max_col=max_col, values_only=True):
        for item in row:
            if isinstance(item, str) and item.upper() in ERRORS:
                return None
            number = _money(item)
            if number is not None:
                total += number
    return total


def audit_path(path: Path) -> dict:
    """Scan stored formulas, cached results and transaction arithmetic without writing."""
    formulas = load_workbook(path, read_only=True, data_only=False)
    values = load_workbook(path, read_only=True, data_only=True)
    findings = []
    counts = Counter()
    sheets = []

    def add(kind, severity, sheet, cell, detail):
        counts[kind] += 1
        if len(findings) < MAX_FINDINGS:
            findings.append({"type": kind, "severity": severity, "sheet": sheet,
                             "cell": cell, "detail": detail})

    try:
        for formula_sheet, value_sheet in zip(formulas.worksheets, values.worksheets):
            range_total = lru_cache(maxsize=128)(partial(_range_total, value_sheet))
            sheet_name = formula_sheet.title
            scanned = 0
            formula_count = 0
            missing_cache = 0
            dates = []
            header = _header(formula_sheet)
            previous_balance = {}
            transaction_ids = {}
            simple_sums = []
            sums_checked = 0
            for row_number, (formula_row, value_row) in enumerate(zip(formula_sheet.iter_rows(), value_sheet.iter_rows()), 1):
                for formula_cell, value_cell in zip(formula_row, value_row):
                    if formula_cell.value is None:
                        continue
                    scanned += 1
                    value = formula_cell.value
                    cached = value_cell.value
                    if isinstance(value, (date, datetime)):
                        dates.append(value.date() if isinstance(value, datetime) else value)
                    if formula_cell.data_type == "f":
                        formula_count += 1
                        match = SIMPLE_SUM.fullmatch(str(value))
                        if match:
                            simple_sums.append((formula_cell.coordinate, str(value), cached))
                        if "#REF!" in str(value).upper():
                            add("broken_formula_reference", "high", sheet_name, formula_cell.coordinate,
                                "The stored formula contains #REF!.")
                        if cached is None:
                            missing_cache += 1
                        elif value_cell.data_type == "e" or (isinstance(cached, str) and cached.upper() in ERRORS):
                            severity = "high" if str(cached).upper() != "#N/A" else "review"
                            add("formula_error", severity, sheet_name, formula_cell.coordinate,
                                f"Cached Excel result is {cached}.")
                    elif formula_cell.data_type == "e":
                        add("cell_error", "high", sheet_name, formula_cell.coordinate,
                            f"Stored Excel error is {value}.")
                if not header or row_number <= header["row"]:
                    continue
                amount = _money(value_row[header["amount"] - 1].value)
                balance = _money(value_row[header["balance"] - 1].value)
                account = str(value_row[header["account"] - 1].value or "") if header["account"] else "sheet"
                transaction = value_row[header["transaction"] - 1].value if header["transaction"] else None
                if transaction is not None and (amount is not None or balance is not None):
                    key = (account, str(transaction))
                    if key in transaction_ids:
                        add("duplicate_transaction_id", "review", sheet_name,
                            f"{get_column_letter(header['transaction'])}{row_number}",
                            f"Transaction ID also appears on row {transaction_ids[key]} for the same account.")
                    else:
                        transaction_ids[key] = row_number
                if amount is not None and balance is not None:
                    previous = previous_balance.get(account)
                    if previous is not None and abs((previous + amount) - balance) > MONEY_TOLERANCE:
                        add("running_balance_mismatch", "high", sheet_name,
                            f"{get_column_letter(header['balance'])}{row_number}",
                            f"Previous balance + amount = {previous + amount:.2f}; stored balance = {balance:.2f}.")
                    previous_balance[account] = balance
                elif amount is not None:
                    previous_balance.pop(account, None)
                elif balance is not None:
                    previous_balance[account] = balance
            for coordinate, formula, cached in simple_sums:
                expected_cache = _money(cached)
                if expected_cache is None:
                    continue
                address = formula[5:-1].replace("$", "")
                min_col, min_row, max_col, max_row = range_boundaries(address)
                if max_row - min_row > 10000 or max_col - min_col > 100:
                    continue
                total = range_total(min_col, min_row, max_col, max_row)
                if total is None:
                    continue
                sums_checked += 1
                if abs(total - expected_cache) > MONEY_TOLERANCE:
                    add("sum_mismatch", "high", sheet_name, coordinate,
                        f"SUM range totals {total:.2f}; cached result is {expected_cache:.2f}.")
            sheets.append({"name": sheet_name, "rows": formula_sheet.max_row or 0,
                           "nonempty_cells_scanned": scanned, "formulas_scanned": formula_count,
                           "simple_sums_verified": sums_checked,
                           "formulas_without_cached_results": missing_cache,
                           "date_coverage": {"first": min(dates).isoformat(), "last": max(dates).isoformat()} if dates else None,
                           "running_balance_checked": bool(header)})
    finally:
        formulas.close()
        values.close()
    return {"workbook": path.name, "read_only": True, "sheets": sheets,
            "finding_counts": dict(counts), "findings": findings,
            "findings_shown": len(findings), "findings_total": sum(counts.values()),
            "findings_omitted": sum(counts.values()) - len(findings),
            "notes": ["No cells were changed.",
                      "The audit checks stored formula errors, simple SUM totals, duplicate transaction IDs, and running balances where headers identify them.",
                      "It does not recalculate formulas, verify source receipts, or prove accounting completeness.",
                      "Dates describe observed coverage only; future months of an unfinished year are not treated as missing entries."]}
