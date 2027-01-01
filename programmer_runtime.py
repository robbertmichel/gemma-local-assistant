"""One owned loopback Splash worker; no code execution or permanent model switch."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import threading
import time

from benchmarks.inference_runtime import swap_bytes
from benchmarks.splash_worker import cpu_tree
from model_transport import open_cancellable, cancellable_response
from programmer_config import pinned, ROOT


def json_request(base, path, key, cancelled, payload=None):
    from urllib.request import Request
    body = None if payload is None else json.dumps(payload).encode()
    request = Request(base+path, data=body, headers={
        'Authorization': 'Bearer '+key, 'Content-Type': 'application/json'})
    with open_cancellable(request, timeout=5, cancelled=cancelled) as response, \
            cancellable_response(response, cancelled):
        raw = response.read(2*1024**2+1)
    if len(raw) > 2*1024**2:
        raise ValueError('Programmer API response too large')
    return json.loads(raw)


def verify_assets(config, cancelled):
    """Full bytes once per unchanged file identity; cache stays private."""
    from programmer_jobs import atomic
    cache = ROOT/'.native-runtime/programmer/verified-assets.json'
    try:
        previous = json.loads(cache.read_text())
    except (OSError, ValueError):
        previous = {}
    verified = {}
    for source in (pinned()['weights'], pinned()['draft']):
        snapshot = config['cache']/'hub'/('models--'+source['repository'].replace('/', '--'))/'snapshots'/source['revision']
        for item in source['files']:
            path = snapshot/item['file']; stat = path.stat()
            signature = [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, item['sha256']]
            if stat.st_size != item['bytes']:
                raise ValueError('Qwen asset size changed')
            if previous.get(str(path)) != signature:
                digest = hashlib.sha256()
                with path.open('rb') as stream:
                    # Avoid retaining a second model's pages just for verification.
                    import fcntl
                    fcntl.fcntl(stream.fileno(), 48, 1)  # macOS F_NOCACHE
                    while block := stream.read(8*1024**2):
                        if cancelled.is_set():
                            raise InterruptedError('Asset verification cancelled')
                        digest.update(block)
                after = path.stat()
                current = [after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
                           after.st_ctime_ns, item['sha256']]
                if digest.hexdigest() != item['sha256'] or current != signature:
                    raise ValueError('Qwen asset checksum/identity changed')
            verified[str(path)] = signature
    atomic(cache, verified)


def stop_owned(child):
    """Clean the owned process group even if its launcher has already exited."""
    def alive():
        listing = subprocess.check_output(['/bin/ps', '-ax', '-o', 'pgid=,stat='], text=True)
        return any(int(parts[0]) == child.pid and not parts[1].startswith('Z')
                   for line in listing.splitlines() if len(parts := line.split()) == 2)
    for signum, seconds in ((signal.SIGTERM, 5), (signal.SIGKILL, 5)):
        try:
            os.killpg(child.pid, signum)
        except ProcessLookupError:
            pass
        end = time.monotonic()+seconds
        while alive() and time.monotonic() < end:
            time.sleep(.05)
        if not alive():
            child.wait(timeout=2)
            return
    raise RuntimeError('Owned programmer cleanup uncertain; normal model not restored')


class Worker:
    def __init__(self, config, directory, cancelled):
        self.config = config; self.directory = directory; self.cancelled = cancelled
        self.child = None; self.finished = threading.Event(); self.reason = None
        self.key = secrets.token_urlsafe(32)
        self.resources = dict(peak_tree_rss_bytes=0, peak_tree_charged_bytes=0,
                              sampled_tree_cpu_seconds=0)
        self.cleaned = False

    def guard(self):
        while not self.finished.wait(.1):
            try:
                swap = swap_bytes()
                self.resources['host_swap_peak'] = max(self.resources['host_swap_peak'], swap)
                if swap-self.resources['host_swap_before'] > 256*1024**2:
                    raise RuntimeError('Host swap grew >256 MiB')
                if self.child.poll() is None:
                    row = cpu_tree(self.child.pid)
                    for kind in ('rss', 'charged'):
                        name = 'peak_tree_'+kind+'_bytes'
                        self.resources[name] = max(self.resources[name], sum(
                            p.get(kind+'_bytes', 0) for p in row['processes'].values()))
                    self.resources['sampled_tree_cpu_seconds'] = max(
                        self.resources['sampled_tree_cpu_seconds'], row['cpu_seconds'])
            except Exception as error:
                self.reason = str(error)
                self.cancelled.set()
                return

    def start(self):
        c = self.config
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        self.base = 'http://127.0.0.1:'+str(port)
        package = c['package']
        command = [str(package/'python/bin/python3'), str(package/'install/launcher.py'),
            'serve', '--model', c['model'], '--revision', c['revision'],
            '--draft-model', c['draft'], '--draft-revision', c['draft_revision'],
            '--offline', '--language-only', '--host', '127.0.0.1', '--port', str(port),
            '--no-webui', '--max-memory', str(c['metal_bytes']), '--max-context', str(c['context']),
            '--max-concurrent-requests', '1', '--max-cache-disk', '0', '--idle-release', 'off',
            '--request-timeout', str(c['response_seconds']), '--reasoning-effort', c.get('reasoning_effort', 'none'),
            '--verify-rows', 'auto']
        env = os.environ.copy()
        env.update(HF_HOME=str(c['cache']), SPLASH_DATA_DIR=str(c['data']),
                   HF_HUB_OFFLINE='1', SPLASH_API_KEY=self.key)
        swap = swap_bytes()
        self.resources.update(host_swap_before=swap, host_swap_peak=swap)
        began = time.monotonic()
        with (self.directory/'server.log').open('x') as log:
            self.child = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT,
                                           stdin=subprocess.DEVNULL, start_new_session=True)
        self.thread = threading.Thread(target=self.guard, daemon=True); self.thread.start()
        while time.monotonic()-began < 240:
            if self.cancelled.is_set():
                raise InterruptedError('Programmer startup cancelled')
            if self.child.poll() is not None:
                raise RuntimeError('Splash startup failed; inspect private server log')
            try:
                self.get('/ready')
                listing = self.get('/v1/models')['data']
                if len(listing) != 1 or type(listing[0].get('context_length')) is not int \
                        or listing[0]['context_length'] != c['context']:
                    raise ValueError('Splash advertised a different context')
                self.model = listing[0]['id']
                if type(self.model) is not str or not self.model.strip() or len(self.model) > 200:
                    raise ValueError('Invalid Splash model identity')
                from urllib.error import HTTPError
                try:
                    json_request(self.base, '/v1/models', '', self.cancelled)
                except HTTPError as error:
                    try:
                        if error.code not in (401, 403):
                            raise
                    finally:
                        error.close()
                else:
                    raise ValueError('Splash accepted an unauthenticated model request')
                return time.monotonic()-began
            except OSError:
                self.cancelled.wait(.25)
        raise RuntimeError('Splash readiness deadline')

    def get(self, path, payload=None):
        return json_request(self.base, path, self.key, self.cancelled, payload)

    def close(self):
        try:
            if self.child is not None:
                stop_owned(self.child)
            self.cleaned = True
        finally:
            self.finished.set()
            if hasattr(self, 'thread'):
                self.thread.join(2)
            self.resources.update(host_swap_after=swap_bytes(), guard_stop_reason=self.reason)
