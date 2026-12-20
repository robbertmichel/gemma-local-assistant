"""Explicit installation-only preparation of the measured QAT MTP draft."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
STORE = ROOT / '.native-runtime/qat12b'


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024**2), b''):
            digest.update(block)
    return digest.hexdigest()


def verified(path: Path, checksum: str) -> bool:
    return path.is_file() and sha256(path) == checksum


def _source(revision: str) -> Path:
    source = ROOT / '.native-runtime/llama.cpp'
    if not source.is_dir():
        source = STORE / 'converter'
        if not source.is_dir():
            subprocess.run(['git', 'clone', '--filter=blob:none', '--no-checkout',
                            'https://github.com/ggml-org/llama.cpp.git', str(source)], check=True)
            subprocess.run(['git', '-C', str(source), 'checkout', '--detach', revision], check=True)
    actual = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if actual != revision:
        raise RuntimeError('QAT converter revision mismatch; preserve existing source and prepare a separate pinned checkout')
    subprocess.run(['git', '-C', str(source), 'diff', '--quiet', 'HEAD'], check=True)
    return source


def _checkpoint(record: dict) -> Path:
    folder = STORE / 'assistant'
    folder.mkdir(parents=True, exist_ok=True)
    for row in record['files']:
        target = folder / row['rfilename']
        checksum = row['verified_sha256']
        if verified(target, checksum):
            continue
        partial = target.with_suffix(target.suffix + '.part')
        subprocess.run(['curl', '--fail', '--location', '--retry', '2',
                        '--output', str(partial),
                        f"https://huggingface.co/{record['repo']}/resolve/{record['revision']}/{row['rfilename']}"], check=True)
        if not verified(partial, checksum):
            raise RuntimeError(f'QAT checkpoint checksum mismatch: {target.name}')
        partial.replace(target)
    return folder


def prepare(profile) -> Path:
    """Never called by app startup or ordinary model-update requests."""
    if profile.draft_build != 'qat12b' or not profile.draft:
        raise ValueError('Unknown derived draft recipe')
    recipe = json.loads((ROOT / 'benchmarks/qat-derived-provenance.json').read_text())
    checksum = recipe['derived'][1]['sha256']
    if profile.draft_checksum != checksum:
        raise ValueError('Configured QAT draft does not match the measured recipe')
    target = profile.directory / profile.draft
    target.parent.mkdir(parents=True, exist_ok=True)
    STORE.mkdir(parents=True, exist_ok=True)
    with (STORE / '.prepare.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if verified(target, checksum):
            return target
        cached = STORE / 'assistant/mtp-qat-q4_0.gguf'
        if not verified(cached, checksum):
            cached = _convert(recipe)
        with tempfile.TemporaryDirectory(prefix='.qat-', dir=target.parent) as temp:
            staged = Path(temp) / target.name
            shutil.copyfile(cached, staged)
            if not verified(staged, checksum):
                raise RuntimeError('QAT draft checksum mismatch; previous installation preserved')
            staged.replace(target)
        return target


def _convert(recipe: dict) -> Path:
    python = shutil.which('python3.12')
    quantizer = shutil.which('llama-quantize')
    if not python or not quantizer:
        raise RuntimeError('QAT preparation needs Python3.12 and llama-quantize; rerun the installer')
    source = _source(recipe['source_revision'])
    records = json.loads((ROOT / 'benchmarks/qat-provenance.json').read_text())
    folder = _checkpoint(records[1])
    environment = STORE / 'venv'
    executable = environment / 'bin/python'
    if not executable.is_file():
        subprocess.run([python, '-m', 'venv', str(environment)], check=True)
    requirements = STORE / 'conversion-requirements.txt'
    requirements.write_text('\n'.join(recipe['dependencies']) + '\n')
    # This environment belongs only to conversion; never install into the app.
    subprocess.run([str(executable), '-m', 'pip', 'install', '-r', str(requirements)], check=True)
    offline = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    with tempfile.TemporaryDirectory(prefix='.convert-', dir=STORE) as temp:
        f16 = Path(temp) / 'assistant-f16.gguf'
        q4 = Path(temp) / 'assistant-q4.gguf'
        subprocess.run([str(executable), str(source / 'convert_hf_to_gguf.py'),
                        str(folder), '--outfile', str(f16), '--outtype', 'f16'],
                       env=offline, check=True)
        if not verified(f16, recipe['derived'][0]['sha256']):
            raise RuntimeError('Converted F16 draft differs from measured artifact; do not adopt without qualification')
        subprocess.run([quantizer, str(f16), str(q4), 'Q4_0'], env=offline, check=True)
        if not verified(q4, recipe['derived'][1]['sha256']):
            raise RuntimeError('Converted Q4 draft differs from measured artifact; previous installation preserved')
        target = folder / 'mtp-qat-q4_0.gguf'
        q4.replace(target)
    (STORE / 'installed-recipe.json').write_text(json.dumps({
        'source_revision': recipe['source_revision'], 'checkpoint': records[1]['revision'],
        'sha256': recipe['derived'][1]['sha256'],
        'quantizer': str(Path(quantizer).resolve()),
        'quantizer_sha256': sha256(Path(quantizer)),
        'dependencies': subprocess.check_output([str(executable), '-m', 'pip', 'freeze'], text=True).splitlines(),
    }, indent=2) + '\n')
    return target
