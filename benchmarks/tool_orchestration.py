"""Opt-in own-model Excel qualification using synthetic private files only.

Run with --output .native-runtime/<fresh-folder>/result.json. Each native
request has a 150-second cancellation deadline; no uncertain write is retried.
Use the existing host-swap guard around this command. No speech or web access.
"""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch
from uuid import uuid4

from mcp import StdioServerParameters
from openpyxl import load_workbook
import local_gemma as gemma
from benchmarks.inference_runtime import footprint
from benchmarks.qat_e2b import calibrate_cpu, cpu_total
from web import excel_mcp_client as client, excel_mcp_server as excel
from web import execution_store as store
from web.execution_scope import execution_scope


def saved_value(folder, record):
    verified = [row for row in record['attempts'] if row['status'] == 'verified']
    if record['status'] != 'verified' or len(verified) != 1:
        raise ValueError('Expected exactly one verified workbook')
    path = folder / verified[0]['saved_as']
    with path.open('rb') as stream:
        book = load_workbook(stream)
        try:
            sheet = book['Plan']
            return path, sheet['A1'].value, sheet['B1'].value, sheet['A2'].value, sheet['B2'].value
        finally:
            book.close()


def case(prompt, folder, report):
    stopped, done = threading.Event(), threading.Event()
    timer = threading.Timer(150, stopped.set)
    pid = gemma._managed_pid(vision=False)
    before = footprint(pid)
    peak = {'rss_bytes': 0, 'charged_bytes': 0}
    def observe():
        while not done.wait(.1):
            for key, value in footprint(pid).items():
                if key in peak:
                    peak[key] = max(peak[key], value)
    observer = threading.Thread(target=observe, daemon=True)
    row = {'prompt': prompt, 'request_id': uuid4().hex, 'passed': False}
    report['cases'].append(row)
    events = []; began = time.monotonic(); timer.start(); observer.start()
    try:
        with execution_scope(row['request_id'], stopped) as execution:
            row['answer'] = client.run_excel(prompt, [], events.append)
            row['task_status'] = execution.task_status()
        record = store.read(row['request_id'])
        row['execution'] = record
        row['tool_statuses'] = [event['text'] for event in events if event['type'] == 'status']
        value = saved_value(folder, record)
        row['saved_values'] = [str(value[0].relative_to(folder)), *value[1:]]
        return value
    except Exception as error:
        row.update(error_type=type(error).__name__, error=str(error))
        raise
    finally:
        timer.cancel(); done.set(); observer.join(2)
        row['seconds'] = time.monotonic()-began
        after = footprint(pid)
        row['native_cpu_seconds'] = cpu_total(after)-cpu_total(before) if before and after else None
        row['native_sampled_peak'] = peak
        row['model_pid_preserved'] = gemma._managed_pid(vision=False) == pid


def run(output):
    root = Path.cwd().resolve()
    if not output.resolve().is_relative_to(root/'.native-runtime') or output.exists():
        raise ValueError('Use a fresh output below .native-runtime; preserve earlier trials')
    if not gemma._healthy() or gemma._managed_pid(vision=False) is None:
        raise RuntimeError('Leave this computer\'s own Gemma text model running first')
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = output.parent/'fixture'; folder.mkdir(mode=0o700)
    report = {'status': 'running', 'model': gemma.TARGET.name, 'thinking': False,
              'context': gemma.PROFILE.context, 'cases': [],
              'acceptance': ['create exact four cells with one verified receipt',
                             'preview then edit B2 to 13, preserving original B2=17',
                             'journal and host-reopened output agree', 'model PID preserved'],
              'cpu_calibration': calibrate_cpu()}
    bootstrap = ('import sys; from pathlib import Path; '
                 'from web import excel_mcp_server as server; '
                 'server.FOLDER=Path(sys.argv[1]); server.OUTPUT=server.FOLDER/"excel-output"; '
                 'server.mcp.run(transport="stdio")')
    params = StdioServerParameters(command=sys.executable,
        args=['-c', bootstrap, str(folder)], cwd=str(root))
    def save():
        output.write_text(json.dumps(report, indent=2)+'\n'); output.chmod(0o600)
    save()
    try:
        with ExitStack() as stack:
            for module, attribute, value in ((excel, 'FOLDER', folder),
                    (excel, 'OUTPUT', folder/'excel-output'), (store, 'DATABASE', output.parent/'receipts/receipts.sqlite'),
                    (client, 'StdioServerParameters', lambda **kwargs: params)):
                stack.enter_context(patch.object(module, attribute, value))
            first = case('Create an Excel workbook trial.xlsx, sheet Plan, with exactly two rows: '
                         '[["Item","Amount"],["Nora",17]]. Use create_workbook. No other changes.', folder, report)
            if first[1:] != ('Item', 'Amount', 'Nora', 17):
                raise ValueError('Created values do not match the declared oracle')
            report['cases'][-1]['passed'] = True; save()
            name = first[0].relative_to(folder).as_posix()
            second = case(f'Edit Excel workbook {name}, sheet Plan: set B2 to numeric 13 only. '
                          'First use preview_write_cells, then write_cells with its preview_token. '
                          'Preserve the source. No other changes.', folder, report)
            if second[1:] != ('Item', 'Amount', 'Nora', 13):
                raise ValueError('Edited values do not match the declared oracle')
            book = load_workbook(first[0]); original = book['Plan']['B2'].value; book.close()
            if original != 17:
                raise ValueError('Original workbook changed')
            report['cases'][-1]['passed'] = True
            report['status'] = 'passed'
    except Exception as error:
        report.update(status='failed', error_type=type(error).__name__, error=str(error))
        raise
    finally:
        report['native_ready'] = gemma._healthy()
        save()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
