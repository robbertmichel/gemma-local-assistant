"""Version-two strict pure-function checks; archived evaluation stays unchanged."""

import builtins
import json
from pathlib import Path
import resource
import sys


def equal(actual, expected):
    if type(actual) is not type(expected):
        return False
    if type(actual) is dict:
        return ({(type(key), key) for key in actual} == {(type(key), key) for key in expected}
                and all(equal(actual[k], expected[k]) for k in actual))
    if type(actual) in (list, tuple):
        return len(actual) == len(expected) and all(equal(a, b) for a, b in zip(actual, expected))
    return actual == expected


def mutable_ids(value):
    found = set()
    pending = [value]
    while pending:
        item = pending.pop()
        if type(item) in (dict, list, set):
            if id(item) in found:
                continue
            found.add(id(item))
            if type(item) is dict:
                pending.extend(item.values())
            else:
                pending.extend(item)
        elif type(item) is tuple:
            pending.extend(item)
    return found


def summary(value, depth=0):
    if type(value) is str:
        return value[:160]
    if type(value) is float:
        import math
        return value if math.isfinite(value) else {'type': 'float', 'nonfinite': True}
    if type(value) is int and value.bit_length() > 512:
        return {'type': 'int', 'bits': value.bit_length()}
    if type(value) in (int, bool, type(None)):
        return value
    result = {'type': type(value).__name__}
    if type(value) in (dict, list, tuple):
        result['length'] = len(value)
        if depth < 2:
            from itertools import islice
            values = islice(value.items(), 3) if type(value) is dict else value[:3]
            result['sample'] = [summary(item, depth+1) for item in values]
    return result


def check(function, test):
    import copy
    args = json.loads(json.dumps(test['args']))
    if 'integer_key_path' in test:
        target = args
        for component in test['integer_key_path']:
            target = target[component]
        first = next(iter(target))
        target[17] = target.pop(first)
    before = copy.deepcopy(args)
    try:
        actual = function(*args)
        reason = ('unexpected_success' if 'error' in test else
                  'wrong_value_or_type' if not equal(actual, test['expected']) else
                  'output_aliases_input' if mutable_ids(actual) & mutable_ids(args) else None)
        observed = summary(actual)
    except Exception as error:
        observed = {'exception': type(error).__name__}
        reason = None if type(error).__name__ == test.get('error') else 'wrong_exception'
    if not equal(args, before):
        reason = 'input_mutated'
    return {'id': test['id'], 'passed': reason is None, 'reason': reason,
            'expected': {'exception': test['error']} if 'error' in test else summary(test['expected']),
            'actual': observed}


def worker(path):
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1024**2, 1024**2))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    payload = json.loads(path.read_text())
    namespace = {'__builtins__': {name: getattr(builtins, name) for name in payload['builtins']}}
    exec(compile(payload['code'], '<candidate-v2>', 'exec'), namespace)
    checks = [check(namespace[payload['function']], test) for test in payload['tests']]
    print(json.dumps({'status': 'complete', 'passed': all(row['passed'] for row in checks), 'checks': checks}))


def evaluate(answer, case):
    import ctypes
    import os
    import struct
    import subprocess
    import tempfile
    import time
    from benchmarks.coding_eval import checked_code, sandbox_policy, SAFE

    try:
        code, _ = checked_code(answer, case['function'])
    except (ValueError, SyntaxError, TypeError) as error:
        return {'status': 'rejected', 'passed': False, 'error': str(error)[:160]}
    with tempfile.TemporaryDirectory(prefix='gemma-code-v2-', dir='/private/tmp') as temporary:
        directory = Path(temporary)
        payload = directory/'payload.json'
        with payload.open('x') as stream:
            os.chmod(payload, 0o600)
            json.dump({'code': code, 'function': case['function'], 'tests': case['tests'],
                       'builtins': SAFE}, stream)
        script = str(Path(__file__).resolve())
        policy = sandbox_policy(directory)+'(allow file-read* (literal '+json.dumps(script)+'))'
        process = subprocess.Popen(['/usr/bin/sandbox-exec', '-p', policy, sys.executable,
            '-I', '-S', '-B', script, '--worker', str(payload)], cwd=directory,
            env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        began, peak, reason = time.monotonic(), 0, None
        import threading
        buffers = [bytearray(), bytearray()]
        overflow = threading.Event()
        def drain(stream, buffer):
            while chunk := stream.read(4096):
                if len(buffer)+len(chunk) > 65536:
                    overflow.set()
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
                    return
                buffer.extend(chunk)
        readers = [threading.Thread(target=drain, args=(stream, buffer), daemon=True)
                   for stream, buffer in zip((process.stdout, process.stderr), buffers)]
        for reader in readers:
            reader.start()
        lib = ctypes.CDLL('/usr/lib/libproc.dylib')
        try:
            while process.poll() is None:
                buffer = ctypes.create_string_buffer(96)
                if lib.proc_pid_rusage(process.pid, 0, buffer) == 0:
                    peak = max(peak, struct.unpack_from('Q', buffer, 64)[0])
                if peak > 192*1024**2:
                    reason = '192 MiB worker RSS limit'
                if time.monotonic()-began > 5:
                    reason = '5-second worker deadline'
                if reason:
                    process.kill(); break
                time.sleep(.01)
            process.wait(timeout=2)
            for reader in readers:
                reader.join(2)
            stdout, stderr = buffers
            if overflow.is_set() or any(reader.is_alive() for reader in readers):
                reason = '64 KiB worker output limit or incomplete transport'
        finally:
            if process.poll() is None:
                process.kill(); process.wait(timeout=2)
            for reader in readers:
                reader.join(2)
            process.stdout.close()
            process.stderr.close()
        if reason or process.returncode:
            return {'status': 'failed', 'passed': False, 'exitcode': process.returncode,
                    'error': reason or stderr.decode(errors='replace')[-300:] or f'Worker exited {process.returncode}; no complete check results',
                    'peak_worker_rss_bytes': peak}
        try:
            result = json.loads(stdout)
        except ValueError:
            return {'status': 'failed', 'passed': False, 'error': 'Invalid worker response'}
        result['peak_worker_rss_bytes'] = peak
        return result


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--worker':
        worker(Path(sys.argv[2]))
    else:
        raise SystemExit('Use evaluate(); candidates never execute in the host')
