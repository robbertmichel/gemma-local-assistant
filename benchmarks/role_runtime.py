"""One explicitly configured experimental runtime, owned by a guarded caller."""

from contextlib import contextmanager, nullcontext
import os
from pathlib import Path
import subprocess
import time

import local_gemma as gemma
from benchmarks.inference_runtime import Runtime
from benchmarks.splash_worker import get, quiet


@contextmanager
def running(config, output):
    variant = config['variant']
    if variant in ('mistral', 'qwen'):
        with splash(config, output) as runtime:
            yield runtime
        return
    from benchmarks.dory_coding_trial import configured
    from benchmarks.coding_comparison_v2 import coding_configured
    if variant == 'dory2':
        scope = configured('q5-last_loop')
    elif variant == 'gemma-litert':
        scope = coding_configured('litert')
    elif variant == 'gemma-native':
        scope = nullcontext()
    else:
        raise ValueError('Unknown declared comparison stack')
    with scope, Runtime(http_timeout=30, deadline_seconds=3500) as engine:
        start = engine.start()
        listing = engine.get('/v1/models')
        model = listing['data'][0]['id']
        def settle():
            deadline = time.monotonic()+15
            while time.monotonic() < deadline:
                slots = engine.get('/slots')
                if type(slots) is list and all(not row['is_processing'] for row in slots):
                    return
                time.sleep(.1)
            raise RuntimeError('Native/SDK request failed to settle')
        yield dict(base=engine.base, key='', model=model, effort='none',
                   load_seconds=start['ready_ms']/1000,
                   pid=engine.snapshot()['pid'], settle=settle,
                   busy=lambda: any(row['is_processing'] for row in engine.get('/slots')),
                   context=gemma.PROFILE.context, engine=engine)


@contextmanager
def splash(config, output):
    package = Path(config['package']); key = os.environ['SPLASH_API_KEY']
    import socket
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    base = 'http://127.0.0.1:'+str(port)
    command = [str(package/'python/bin/python3'), str(package/'install/launcher.py'),
        'serve', '--model', config['model'], '--revision', config['revision'],
        '--draft-model', config['draft_repo'], '--draft-revision', config['draft_revision'],
        '--offline', '--language-only', '--host', '127.0.0.1', '--port', str(port),
        '--no-webui', '--max-memory', str(9*1024**3), '--max-context', '8192',
        '--max-concurrent-requests', '1', '--max-cache-disk', '0', '--idle-release', 'off',
        '--request-timeout', '600', '--reasoning-effort', config['effort'], '--verify-rows', 'auto']
    child = None; began = time.monotonic()
    try:
        with (output/'server.log').open('x') as log:
            child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic()+240
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise RuntimeError('Splash startup failed; retain server.log')
            try:
                get(base, '/ready', key)
                break
            except (OSError, ValueError):
                time.sleep(.25)
        else:
            raise RuntimeError('Splash startup deadline')
        yield dict(base=base, key=key, model=config['model'], effort=config['effort'],
                   load_seconds=time.monotonic()-began, pid=child.pid,
                   context=8192, settle=lambda: quiet(base, key),
                   busy=lambda: bool(get(base, '/status', key)['active_requests']), engine=None)
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill(); child.wait(timeout=5)
