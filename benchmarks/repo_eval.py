"""Bounded two-file Python staging and tests, separate from the application."""

import ast
import json
from pathlib import Path
import sys

FILES = {'ledger.py', 'report.py'}
FORBIDDEN = {'open', 'input', 'print', 'eval', 'exec', 'compile', '__import__',
             'getattr', 'setattr', 'delattr', 'globals', 'locals', 'vars', 'dir',
             'help', 'breakpoint'}


def checked_files(answer):
    from tool_arguments import copy_object
    raw = copy_object(answer)
    if set(raw) != {'files'} or type(raw['files']) is not dict or set(raw['files']) != FILES:
        raise ValueError('Return exactly the two requested files')
    files = raw['files']
    for name, code in files.items():
        if type(code) is not str or not 0 < len(code.encode()) <= 12000:
            raise ValueError('Invalid source-code byte budget')
        tree = ast.parse(code)
        for node in tree.body:
            if not isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.Assign, ast.AnnAssign)) \
                    and not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                             and type(node.value.value) is str):
                raise ValueError('Only imports, constants and functions at module level')
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                if any(alias.name != 'ledger' for alias in node.names) or name != 'report.py':
                    raise ValueError('Import outside disclosed fixture policy')
            if isinstance(node, ast.ImportFrom):
                allowed = (node.module == 'ledger' and name == 'report.py'
                           and all(alias.name == 'normalize_rows' for alias in node.names))
                allowed = allowed or (node.module == '__future__'
                           and all(alias.name == 'annotations' for alias in node.names))
                if node.level or not allowed:
                    raise ValueError('Import outside disclosed fixture policy')
            if isinstance(node, (ast.ClassDef, ast.Global, ast.Nonlocal, ast.AsyncFunctionDef)):
                raise ValueError('Unsupported fixture construct')
            if isinstance(node, ast.FunctionDef) and (node.decorator_list or node.name.startswith('__')):
                raise ValueError('Decorators and private hooks are disallowed')
            if isinstance(node, ast.Name) and (node.id in FORBIDDEN or node.id.startswith('__')):
                raise ValueError('Dynamic execution or external access disallowed')
            if isinstance(node, ast.Attribute) and node.attr.startswith('_'):
                raise ValueError('Private attributes disallowed')
    return dict(files)


def exact(a, b):
    if type(a) is not type(b):
        return False
    if type(a) is dict:
        return set(a) == set(b) and all(exact(a[k], b[k]) for k in a)
    if type(a) is list:
        return len(a) == len(b) and all(exact(x, y) for x, y in zip(a, b))
    return a == b


def mutable(value):
    found = set(); pending = [value]
    while pending:
        item = pending.pop()
        if type(item) in (dict, list):
            if id(item) in found:
                continue
            found.add(id(item))
            pending.extend(item.values() if type(item) is dict else item)
    return found


def worker(directory):
    import copy
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    resource.setrlimit(resource.RLIMIT_FSIZE, (65536, 65536))
    resource.setrlimit(resource.RLIMIT_NOFILE, (24, 24))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    payload = json.loads((directory/'payload.json').read_text())
    sys.path.insert(0, str(directory))
    import ledger
    import report
    outcomes = []
    for test in payload['tests']:
        rows = copy.deepcopy(test['rows']); before = copy.deepcopy(rows)
        reason = None
        try:
            function = ledger.normalize_rows if test['operation'] == 'normalize' else report.summarize
            actual = function(rows)
            if 'error' in test:
                reason = 'missing_exception'
            elif not exact(actual, test['expected']):
                reason = 'wrong_value_or_type'
            elif mutable(actual) & mutable(rows):
                reason = 'output_aliases_input'
        except Exception as error:
            reason = None if type(error).__name__ == test.get('error') else 'wrong_exception_'+type(error).__name__
        if not exact(rows, before):
            reason = 'input_mutated'
        outcomes.append(dict(id=test['id'], passed=reason is None, reason=reason))
    print(json.dumps(dict(status='complete', passed=all(row['passed'] for row in outcomes), checks=outcomes)))


def evaluate(answer, tests):
    import os
    import subprocess
    import tempfile
    import threading
    import time
    from benchmarks.coding_eval import sandbox_policy
    from benchmarks.inference_runtime import footprint
    try:
        files = checked_files(answer)
    except (ValueError, TypeError, SyntaxError) as error:
        return dict(status='rejected', passed=False, error=str(error)[:160])
    with tempfile.TemporaryDirectory(prefix='gemma-repo-check-', dir='/private/tmp') as temporary:
        directory = Path(temporary)
        for name, code in files.items():
            path = directory/name
            path.write_text(code); path.chmod(0o600)
        payload = directory/'payload.json'
        payload.write_text(json.dumps({'tests': tests}, allow_nan=False)); payload.chmod(0o600)
        script = str(Path(__file__).resolve())
        policy = sandbox_policy(directory)+'(allow file-read* (literal '+json.dumps(script)+'))'
        process = subprocess.Popen(['/usr/bin/sandbox-exec', '-p', policy, sys.executable,
            '-I', '-S', '-B', script, '--worker', str(directory)], cwd=directory,
            env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        buffers = [bytearray(), bytearray()]; overflow = threading.Event()
        def drain(stream, buffer):
            while chunk := stream.read(4096):
                if len(buffer)+len(chunk) > 65536:
                    overflow.set(); return
                buffer.extend(chunk)
        threads = [threading.Thread(target=drain, args=(stream, buffer), daemon=True)
                   for stream, buffer in zip((process.stdout, process.stderr), buffers)]
        for thread in threads:
            thread.start()
        began = time.monotonic(); reason = None
        try:
            while process.poll() is None:
                if time.monotonic()-began > 5:
                    reason = 'test_deadline'; break
                if overflow.is_set():
                    reason = 'output_budget'; break
                if footprint(process.pid).get('rss_bytes', 0) > 192*1024**2:
                    reason = 'rss_budget'; break
                time.sleep(.02)
            if reason:
                process.kill()
            process.wait(timeout=3)
        finally:
            if process.poll() is None:
                process.kill(); process.wait(timeout=3)
            for thread in threads:
                thread.join(1)
            process.stdout.close(); process.stderr.close()
        if reason or overflow.is_set() or process.returncode:
            return dict(status=reason or 'test_process_failed', passed=False,
                        exitcode=process.returncode, stderr=bytes(buffers[1]).decode(errors='replace')[:1000])
        try:
            result = json.loads(buffers[0])
            if (type(result) is not dict or result.get('status') != 'complete'
                    or type(result.get('passed')) is not bool
                    or type(result.get('checks')) is not list):
                raise ValueError('Malformed test receipt')
            return result
        except (ValueError, UnicodeError):
            return dict(status='invalid_test_receipt', passed=False)


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != '--worker':
        raise SystemExit('Internal bounded test worker only')
    worker(Path(sys.argv[2]))
