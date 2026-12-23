"""Plan or run the focused M5 thinking-off comparison; archived overnight is separate."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
from uuid import uuid4

import local_gemma as gemma
from benchmarks.coding_bundle_v2 import load, private_json
from benchmarks.coding_comparison_v2 import ORDER, BLOCK_SECONDS
from benchmarks.litert_app_runtime import ASSET, SDK_PYTHON
from overnight_coding import restore, stop_child

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def protected():
    paths = [ROOT/'gemma.ini', ROOT/'models/gemma-profile', ROOT/'.codex/config.toml']
    paths += [path for path in (ROOT/'.vscode').rglob('*') if path.is_file()]
    return {str(path.relative_to(ROOT)): sha(path) for path in paths if path.is_file()}


def plan(bundle_directory):
    bundle = load(bundle_directory)
    if bundle['manifest']['preflight_checker'] != 'sandbox-v2':
        raise ValueError('Real sandbox reference/seed preflight required')
    if (gemma.PROFILE.context != 16384 or gemma.CPU_ONLY
            or gemma.TARGET.name != gemma.PROFILES['medium'].files[0]):
        raise ValueError('Select the installed M5 12B 16K GPU profile')
    for path in (gemma.TARGET, gemma.DRAFT, ASSET, SDK_PYTHON):
        if path is None or not path.is_file():
            raise ValueError('Required pinned model/runtime missing')
    provenance = json.loads((ROOT/'benchmarks/litert-provenance.json').read_text())
    pinned = next(row for row in provenance['larger_models'] if row['file'] == ASSET.name)
    if ASSET.stat().st_size != pinned['bytes']:
        raise ValueError('Pinned SDK model size changed')
    names = ('litert-lm-nightly', 'coreai-core', 'litert-lm-api-nightly')
    command = 'import importlib.metadata as m,json; print(json.dumps({n:m.version(n) for n in '+repr(names)+'}))'
    actual = json.loads(subprocess.check_output([str(SDK_PYTHON), '-c', command], text=True, timeout=30))
    expected = {row['name']: row['version'] for row in provenance['packages'] if row['name'] in names}
    if actual != expected:
        raise ValueError('Pinned SDK package version changed')
    code = ('benchmarks/coding_compare_control.py', 'benchmarks/coding_comparison_v2.py',
            'benchmarks/coding_generation_v2.py', 'benchmarks/litert_guard.py',
            'benchmarks/inference_runtime.py', 'benchmarks/litert_protocol.py',
            'benchmarks/litert_http.py', 'benchmarks/litert_app_runtime.py', 'local_gemma.py',
            'benchmarks/litert-provenance.json', 'overnight_coding.py', 'model_profiles.py', 'model_transport.py')
    return {'version': 2, 'order': ORDER, 'thinking': False, 'context': 16384,
            'tasks_per_block': len(bundle['public'])*2, 'block_seconds': BLOCK_SECONDS,
            'native_model': gemma.TARGET.name, 'native_sha256': gemma.PROFILES['medium'].checksums[0],
            'sdk_model': ASSET.name, 'sdk_sha256': pinned['sha256'], 'sdk_packages': actual,
            'fixture_hashes': bundle['manifest']['hashes'],
            'code_hashes': {name: sha(ROOT/name) for name in code},
            'limits': 'Two repeats per backend in ABBA order; same frozen fixture/repair budgets. Comparing installed quantized stacks, not identical weight tensors. No production default switch.'}


def blocks(bundle_directory, directory, approved, record):
    for index in range(len(ORDER)):
        if any(sha(ROOT/name) != expected for name, expected in approved['code_hashes'].items()):
            raise ValueError('Trial code changed; do not continue a frozen comparison')
        load(bundle_directory)
        prefix = directory/f'observer-{index}'
        command = [str(SDK_PYTHON), '-m', 'benchmarks.litert_guard', '--prefix', str(prefix),
            '--deadline-seconds', str(BLOCK_SECONDS+30), '--', sys.executable,
            '-m', 'benchmarks.coding_comparison_v2', '--bundle', str(Path(bundle_directory).resolve()),
            '--output', str(directory/f'block-{index}'), '--block', str(index)]
        with (directory/f'observer-controller-{index}.log').open('x') as log:
            child = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log,
                                     stderr=subprocess.STDOUT, start_new_session=True)
            try:
                result = child.wait(timeout=BLOCK_SECONDS+90)
            finally:
                try:
                    stop_child(child)
                finally:
                    if not prefix.with_suffix('.json').is_file():
                        record['cleanup_uncertain'] = True
        guard_path = prefix.with_suffix('.json')
        if not guard_path.is_file():
            record['cleanup_uncertain'] = True
            raise RuntimeError('Observer did not confirm cleanup; refuse overlapping model restoration')
        guard = json.loads(guard_path.read_text())
        record['blocks'].append({'index': index, 'observer': guard})
        if result or guard['exitcode'] or guard['stop_reason'] is not None:
            raise RuntimeError('Observer/worker guard failed; preserve this trial')
        data = json.loads((directory/f'block-{index}/result.json').read_text())
        if data['status'] != 'complete':
            raise RuntimeError('Backend block incomplete')
        print('Block', index, ORDER[index], sum(row['passed'] for row in data['cases']),
              '/', len(data['cases']), 'tasks correct', flush=True)


def run(bundle_directory):
    os.umask(0o077)
    approved = plan(bundle_directory)
    directory = ROOT/'.native-runtime/coding-v2'/('comparison-'+uuid4().hex)
    directory.mkdir(mode=0o700, parents=True)
    private_json(directory/'plan.json', approved)
    record = {'status': 'running', 'blocks': [], 'cleanup_uncertain': False}
    before = protected(); was_running = stopped = False
    cafe = None; waiting = threading.Event(); timer = threading.Timer(10, waiting.set)
    try:
        timer.start()
        with gemma.exclusive_model_runtime(cancelled=waiting):
            timer.cancel()
            if gemma._managed_pid(vision=True):
                raise ValueError('Leave the selected model in text mode before this comparison')
            was_running = gemma._managed_pid(vision=False) is not None
            if gemma._healthy() and not was_running:
                raise ValueError('Unmanaged model state; no model is stopped or loaded')
            stopped = True
            gemma.stop_server()
            cafe = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-w', str(os.getpid())],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print('Private comparison:', directory, flush=True)
            blocks(bundle_directory, directory, approved, record)
            record['status'] = 'complete'
    except BaseException as error:
        record.update(status='interrupted' if isinstance(error, KeyboardInterrupt) else 'failed',
                      error_type=type(error).__name__)
    finally:
        timer.cancel()
        if cafe is not None:
            try:
                cafe.terminate(); cafe.wait(timeout=5)
            except (OSError, subprocess.SubprocessError) as error:
                record['caffeinate_cleanup_error'] = type(error).__name__
        if stopped and not record['cleanup_uncertain']:
            try:
                record['restored_original_state'] = restore(gemma, was_running, directory)
            except Exception as error:
                record['restored_original_state'] = False
                record['restoration_error'] = type(error).__name__
        else:
            record['restored_original_state'] = not stopped
        record['private_settings_preserved'] = protected() == before
        if not record['restored_original_state'] or not record['private_settings_preserved']:
            record['status'] = 'failed'
        private_json(directory/'controller.json', record)
    print(record['status'], 'restored', record['restored_original_state'], flush=True)
    return directory


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--run', action='store_true', help='Run this focused comparison; default only verifies the plan')
    arguments = parser.parse_args()
    if not arguments.run:
        print(json.dumps(plan(arguments.bundle), indent=2))
    else:
        def interrupted(signum, frame):
            raise KeyboardInterrupt('Owner stopped focused comparison')
        signal.signal(signal.SIGTERM, interrupted)
        directory = run(arguments.bundle)
        result = json.loads((directory/'controller.json').read_text())
        raise SystemExit(0 if result['status'] == 'complete' else 1)
