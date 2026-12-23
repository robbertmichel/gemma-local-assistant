"""Request-local write evidence, verified from saved files rather than prose."""

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path

from openpyxl import load_workbook

WRITE_TOOLS = frozenset({'write_cells', 'create_workbook'})


def _digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON keys are not write evidence')
        result[key] = value
    return result


def result_payload(result):
    """Decode the direct MCP result, including SDKs returning JSON text only."""
    if result.isError is not False:
        raise ValueError('Tool did not report success')
    if result.structuredContent is not None:
        return result.structuredContent
    blocks = result.content
    if (len(blocks) != 1 or blocks[0].type != 'text'
            or type(blocks[0].text) is not str or not 0 < len(blocks[0].text) <= 16000):
        raise ValueError('Missing direct MCP JSON result')
    return json.loads(blocks[0].text, object_pairs_hook=_unique)


def _values(text):
    value = json.loads(text, object_pairs_hook=_unique)
    if type(value) is dict:
        scalars = value.values()
    elif type(value) is list and all(type(row) is list for row in value):
        scalars = (cell for row in value for cell in row)
    else:
        raise ValueError('Provide cell values or rows')
    for cell in scalars:
        if (type(cell) not in (str, int, float, bool, type(None))
                or isinstance(cell, float) and not math.isfinite(cell)):
            raise ValueError('Use finite scalar cell values')
    return value


def _equal(left, right):
    if type(left) is bool or type(right) is bool:
        return type(left) is type(right) and left == right
    return left == right


@dataclass(frozen=True)
class WriteRequest:
    operation: str
    arguments_json: str
    source: Path | None
    source_sha256: str | None
    existing_outputs: frozenset[str]


@dataclass(frozen=True)
class WriteReceipt:
    request: WriteRequest
    saved_as: str
    output_sha256: str
    count: int


def prepare_write(operation, arguments):
    from web import excel_mcp_server as excel

    expected = ({'name', 'sheet', 'cells_json', 'preview_token'} if operation == 'write_cells'
                else {'name', 'sheet', 'rows_json'})
    if (type(operation) is not str or operation not in WRITE_TOOLS or type(arguments) is not dict
            or set(arguments) != expected or any(type(v) is not str for v in arguments.values())):
        raise ValueError('Unrecognised write operation or arguments')
    values = _values(arguments.get('cells_json', arguments.get('rows_json')))
    if operation == 'write_cells':
        excel._checked_cells(arguments['cells_json'])
        source = excel.workbook_path(arguments['name'])
    else:
        if (type(values) is not list or not 0 < len(values) <= 500
                or any(type(row) is not list or not 0 < len(row) <= 30 for row in values)):
            raise ValueError('Provide nonempty bounded rows')
        source = None
    if excel.OUTPUT.is_symlink() or not excel.OUTPUT.resolve().is_relative_to(excel.FOLDER.resolve()):
        raise ValueError('Excel output folder is unavailable')
    existing = frozenset(p.name for p in excel.OUTPUT.iterdir()) if excel.OUTPUT.is_dir() else frozenset()
    return WriteRequest(operation, json.dumps(arguments, sort_keys=True), source,
                        _digest(source) if source else None, existing)


def verify_write(request, result):
    """Consume only a direct successful MCP result for this exact write call."""
    from web import excel_mcp_server as excel

    fields = ({'saved_as', 'sheet', 'cells_written', 'verified'} if request.operation == 'write_cells'
              else {'saved_as', 'rows', 'verified'})
    if type(result) is not dict or set(result) != fields or result.get('verified') is not True:
        raise ValueError('Missing or malformed saved-workbook evidence')
    name = result.get('saved_as')
    if type(name) is not str:
        raise ValueError('Missing saved filename')
    relative = Path(name)
    if (relative.parts[:1] != ('excel-output',) or len(relative.parts) != 2
            or relative.suffix.lower() != '.xlsx' or relative.name in request.existing_outputs):
        raise ValueError('Saved output is not new to this request')
    output = excel.FOLDER / relative
    if (output.is_symlink() or excel.OUTPUT.is_symlink() or not output.is_file()
            or not output.resolve().is_relative_to(excel.OUTPUT.resolve())
            or not 0 < output.stat().st_size <= excel.MAX_BYTES):
        raise ValueError('Saved output is unavailable')
    if request.source and _digest(request.source) != request.source_sha256:
        raise ValueError('Source changed during the write')
    arguments = json.loads(request.arguments_json)
    before = _digest(output)
    book = load_workbook(output, read_only=True, data_only=False)
    try:
        if request.operation == 'write_cells':
            cells = excel._checked_cells(arguments['cells_json'])
            sheet = arguments['sheet']
            count = result.get('cells_written')
            valid = (result.get('sheet') == sheet and type(count) is int and count == len(cells)
                     and sheet in book and all(_equal(book[sheet][cell].value, value)
                                               for cell, value in cells.items()))
        else:
            rows = _values(arguments['rows_json'])
            sheet = arguments['sheet'][:31] or 'Sheet1'
            count = result.get('rows')
            valid = (type(count) is int and count == len(rows) and sheet in book
                     and all(_equal(book[sheet].cell(i+1, j+1).value, value)
                             for i, row in enumerate(rows) for j, value in enumerate(row)))
    finally:
        book.close()
    if not valid or _digest(output) != before:
        raise ValueError('Saved workbook values could not be verified')
    return WriteReceipt(request, relative.as_posix(), before, count)


class WriteLedger:
    """One chat turn; no assistant history or model-provided receipts are accepted."""

    def __init__(self):
        from web.execution_scope import current_execution

        self.execution = current_execution()
        self.execution.begin()
        self._attempts = {}
        self._sequences = {}
        self._receipts = []
        self.failed = False

    def prepare(self, operation, arguments):
        request = prepare_write(operation, arguments)
        key = (operation, request.arguments_json)
        if key in self._attempts:
            self.failed = True
            raise ValueError('This write was already attempted; no automatic retry')
        from web import execution_store as store

        self.execution.check_cancelled()
        arguments_sha256 = hashlib.sha256(request.arguments_json.encode('utf-8')).hexdigest()
        sequence = store.start_attempt(self.execution.id, operation, arguments_sha256,
            json.loads(request.arguments_json)['name'] if request.source else None, request.source_sha256)
        self._attempts[key] = request
        self._sequences[key] = sequence
        return request

    def accept(self, request, result):
        key = (request.operation, request.arguments_json)
        if self._attempts.get(key) is not request or any(r.request == request for r in self._receipts):
            self.failed = True
            raise ValueError('Missing or duplicate current-request write')
        try:
            receipt = verify_write(request, result)
        except Exception:
            self.failed = True
            from web import execution_store as store
            store.invalidate(self.execution.id, self._sequences[key])
            raise
        from web import execution_store as store
        store.verify_attempt(self.execution.id, self._sequences[key], receipt.saved_as,
                             receipt.output_sha256, receipt.count)
        self._receipts.append(receipt)

    def answer(self):
        from web import excel_mcp_server as excel
        from web import execution_store as store

        lines = []
        stale = False
        for receipt in self._receipts:
            try:
                path = excel.FOLDER / receipt.saved_as
                if (path.is_symlink() or excel.OUTPUT.is_symlink()
                        or not 0 < path.stat().st_size <= excel.MAX_BYTES
                        or not path.resolve().is_relative_to(excel.OUTPUT.resolve())
                        or _digest(path) != receipt.output_sha256
                        or receipt.request.source and _digest(receipt.request.source) != receipt.request.source_sha256):
                    raise ValueError('Stale write evidence')
            except (OSError, ValueError):
                stale = True
                key = (receipt.request.operation, receipt.request.arguments_json)
                try:
                    store.invalidate(self.execution.id, self._sequences[key], stale=True)
                except store.EvidenceError:
                    self.execution.storage_failed = True
                continue
            unit = 'cell' if receipt.request.operation == 'write_cells' else 'row'
            if receipt.count != 1:
                unit += 's'
            lines.append(f'Saved a new workbook copy: {receipt.saved_as}. '
                         f'Reopened and verified {receipt.count} {unit}.')
        try:
            if self.execution.storage_failed:
                raise store.EvidenceError('Execution evidence unavailable')
            self.execution.finish(failed=self.failed or stale)
        except store.EvidenceError:
            self.execution.storage_failed = True
            return ("I couldn't persist or read execution evidence. Saved files may exist; "
                    "inspect the output folder before retrying. I have not confirmed completion.")
        if not lines:
            return ('There is no verified saved workbook from this request. '
                    'Any proposed changes remain unverified; I have not confirmed completion.')
        if self.failed or stale:
            lines.append('Other requested changes remain unverified or unfinished.')
        lines.append('Formulas are stored, not recalculated. This does not change any payment account, calendar or scheduled reminder.')
        return '\n'.join(lines)
