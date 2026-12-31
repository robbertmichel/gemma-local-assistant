"""Private-config Splash worker; caller owns the model lease and resource observer."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from benchmarks.coding_bundle_v2 import load, private_json
from benchmarks.splash_coding import collect, complete, solve_task


def get(base, path, key):
    request = Request(base+path, headers={'Authorization': 'Bearer '+key})
    with urlopen(request, timeout=5) as response:
        return json.load(response)


def quiet(base, key):
    deadline = time.monotonic()+15
    while time.monotonic() < deadline:
        row = get(base, '/status', key)
        if type(row.get('active_requests')) is not list:
            raise RuntimeError('Missing active-request settlement evidence')
        if not row['active_requests']:
            return row
        time.sleep(.1)
    raise RuntimeError('Request did not settle after cancellation/completion')


def cpu_tree(pid):
    from benchmarks.inference_runtime import footprint
    listing = subprocess.check_output(['/bin/ps', '-ax', '-o', 'pid=,ppid='], text=True)
    pairs = [tuple(map(int, line.split())) for line in listing.splitlines()]
    members = {pid}
    while True:
        grown = members | {child for child, parent in pairs if parent in members}
        if grown == members:
            break
        members = grown
    rows = {str(member): footprint(member) for member in members}
    return dict(processes=rows, cpu_seconds=sum(row.get('user_cpu_seconds', 0)+
                row.get('system_cpu_seconds', 0) for row in rows.values()))


def run(config_path, output):
    os.umask(0o077)
    config = json.loads(config_path.read_text())
    package = Path(config['package'])
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    bundle = load(config['bundle'])
    key = os.environ['SPLASH_API_KEY']
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    base = 'http://127.0.0.1:'+str(port)
    model = config['model']; effort = config['reasoning_effort']
    command = [str(package/'python/bin/python3'), str(package/'install/launcher.py'),
        'serve', '--model', model, '--revision', config['revision'],
        '--draft-model', config['draft_repo'], '--draft-revision', config['draft_revision'],
        '--language-only', '--offline', '--host', '127.0.0.1', '--port', str(port),
        '--no-webui', '--max-memory', str(config['memory_bytes']), '--max-context', '8192',
        '--max-concurrent-requests', '1', '--max-cache-disk', '0', '--idle-release', 'off',
        '--request-timeout', '600', '--reasoning-effort', effort, '--verify-rows', 'auto']
    report = dict(status='failed', model=model, reasoning_effort=effort,
                  context=8192, memory_policy=config['memory_bytes'],
                  memory_cap_bytes=None if config['memory_bytes'] == 'auto' else config['memory_bytes'], tasks=[],
                  video_concurrent_owner_reported=True, command=command)
    child = None; began = time.monotonic()
    try:
        with (output/'server.log').open('x') as log:
            child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic()+240
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise RuntimeError('Splash startup exited; retain server.log')
            try:
                get(base, '/ready', key)
                break
            except (OSError, ValueError):
                time.sleep(.25)
        else:
            raise RuntimeError('Splash startup deadline')
        report['load_seconds'] = time.monotonic()-began
        private_json(output/'initial-status.json', get(base, '/status', key))
        try:
            with urlopen(base+'/v1/models', timeout=5):
                raise RuntimeError('Unauthenticated model API unexpectedly accepted')
        except HTTPError as error:
            report['unauthenticated_api_status'] = error.code
            if error.code not in (401, 403):
                raise
        generation_number = 0
        def generate(prompt, seconds=600, tokens=4096, cancel=None):
            nonlocal generation_number
            number = generation_number; generation_number += 1
            before = cpu_tree(child.pid)
            row = collect(base, key, model, prompt, effort, seconds=seconds,
                          tokens=tokens, cancel=cancel)
            try:
                quiet(base, key)
                after = cpu_tree(child.pid)
                row['server_tree_cpu_seconds'] = after['cpu_seconds']-before['cpu_seconds']
                if effort == 'none' and row['reasoning_characters']:
                    row.update(error_type='UnexpectedReasoning', finish_reason=None)
            except BaseException as error:
                row.update(settlement_error=type(error).__name__, finish_reason=None)
                raise
            finally:
                private_json(output/f'generation-{number}.json', row)
            return row
        report['ready'] = generate('Reply with only READY.', seconds=120, tokens=256)
        if not complete(report['ready']) or report['ready']['answer'].strip() != 'READY':
            raise RuntimeError('Readiness answer incomplete or incorrect')
        # Five matched components; config implementation excluded like the Dory cohort.
        for case in bundle['public']:
            for arm in ('implementation', 'seeded_repair'):
                if (case['id'], arm) == ('config-v2', 'implementation'):
                    continue
                print('Task', config['name'], case['id'], arm, flush=True)
                result = solve_task(bundle, case['id'], arm,
                                    lambda prompt, seconds: generate(prompt, seconds),
                                    output/(case['id']+'-'+arm))
                report['tasks'].append(result)
                private_json(output/f'progress-{len(report["tasks"])}.json', report)
                print('Public result', result['attempts'][-1]['public']['passed']
                      if result['attempts'] else 'no complete attempt', flush=True)
        cancelled = threading.Event()
        stop_timer = threading.Timer(2, cancelled.set)
        stop_timer.start()
        try:
            report['stop'] = generate('Write a very long numbered list of Python coding tips.',
                                      seconds=60, tokens=4096, cancel=cancelled)
        finally:
            stop_timer.cancel(); stop_timer.join(1)
        report['stop_settled'] = cancelled.is_set() and not quiet(base, key)['active_requests']
        report['recovery'] = generate('Reply with only READY.', seconds=120, tokens=256)
        if not report['stop_settled'] or not complete(report['recovery']) \
                or report['recovery']['answer'].strip() != 'READY':
            raise RuntimeError('Stop/recovery not verified')
        private_json(output/'final-status.json', get(base, '/status', key))
        report['status'] = 'complete'
    except BaseException as error:
        report.update(error_type=type(error).__name__, error=str(error)[:250])
        raise
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill(); child.wait(timeout=10)
        report['elapsed_seconds'] = time.monotonic()-began
        private_json(output/'result.json', report)


if __name__ == '__main__':
    import signal
    def interrupted(*_):
        raise InterruptedError('Resource observer stopped the worker')
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    run(args.config, args.output)
