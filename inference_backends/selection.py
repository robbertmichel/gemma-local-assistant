"""Select an optional worker without importing its vendor SDK into the app."""

import dataclasses
import json
from pathlib import Path
import shlex

from gemma_config import cpu_only, path_setting, setting

ROOT = Path(__file__).resolve().parents[1]
MODULE = 'inference_backends.litert_http'


def target():
    return path_setting('litert', 'model')


def pinned_model():
    data = json.loads((ROOT/'benchmarks/litert-provenance.json').read_text())
    return next(row for row in data['larger_models'] if row['file'] == 'gemma-4-12B-it-gpu.litertlm')


def profile(native, backend=None):
    backend = setting('chat', 'backend') if backend is None else backend
    if backend not in {'llama', 'litert'}:
        raise ValueError('Unknown inference backend')
    if backend != 'litert':
        return native
    if cpu_only():
        raise ValueError('LiteRT GPU selection conflicts with CPU-only mode; select Native')
    asset = target()
    pinned = pinned_model()
    if asset.name != pinned['file']:
        raise ValueError('Select the qualified LiteRT 12B asset')
    return dataclasses.replace(native, repo='litert-community/gemma-4-12B-it-litert-lm',
        directory=asset.parent, files=(asset.name,), draft=None, projector=asset.name,
        checksums=(pinned['sha256'],), draft_build='', draft_checksum='')


def command():
    interpreter = path_setting('litert', 'python')
    asset = target()
    if not interpreter.is_file() or not asset.is_file():
        raise RuntimeError('Qualified LiteRT runtime/model missing; reinstall it or run configure_chat_backend.py --backend llama')
    return [str(interpreter), '-m', MODULE, '--model', str(asset), '--context', '16384',
            '--port', '18082', '--mmproj', str(asset), '--ringbuffers-local-attention']


def owns(command_text, asset, *, port=18082):
    """Recognise the exact configured worker; never signal an unrelated PID."""
    try:
        parts = shlex.split(command_text)
        interpreter = path_setting('litert', 'python').resolve()
        executables = {interpreter}
        framework = interpreter.parent.parent
        if interpreter.parent.name == 'bin' and framework.parent.name == 'Versions' and framework.parent.parent.name == 'Python.framework':
            executables.add((framework/'Resources/Python.app/Contents/MacOS/Python').resolve())
        return (Path(asset) == target() and len(parts) >= 3
            and Path(parts[0]).resolve() in executables
            and parts[1:3] == ['-m', MODULE]
            and all(parts.count(flag) == 1 for flag in ('--model','--port','--context'))
            and parts[parts.index('--model')+1] == str(asset)
            and parts[parts.index('--port')+1] == str(port)
            and parts[parts.index('--context')+1] == '16384'
            and '--ringbuffers-local-attention' in parts)
    except (ValueError, IndexError, OSError):
        return False
