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
from benchmarks.coding_comparison_v2 import ORDER, BLOCK_SECONDS, SDK_OPTIONS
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
    return {'version': 2, 'order': ORDER, 'thinking': False, 'context': 16384, 'sdk_options': SDK_OPTIONS,
            'tasks_per_block': len(bundle['public'])*2, 'block_seconds': BLOCK_SECONDS,
            'native_model': gemma.TARGET.name, 'native_sha256': gemma.PROFILES['medium'].checksums[0],
            'sdk_model': ASSET.name, 'sdk_sha256': pinned['sha256'], 'sdk_packages': actual,
            'fixture_hashes': bundle['manifest']['hashes'],
            'code_hashes': {name: sha(ROOT/name) for name in code},
            'limits': 'Two repeats per backend in ABBA order; same frozen fixture/repair budgets. Comparing installed quantized stacks, not identical weight tensors. No production default switch.'}


def blocks(bundle_directory, directory, approved, record, start_index=0):
    for index in range(start_index, len(ORDER)):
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
                    try:
                        cleanup = json.loads(prefix.with_suffix('.json').read_text())
                    except (OSError, ValueError):
                        cleanup = {}
                    if cleanup.get('cleanup_confirmed') is not True:
                        record['cleanup_uncertain'] = True
        guard_path = prefix.with_suffix('.json')
        if not guard_path.is_file():
            record['cleanup_uncertain'] = True
            raise RuntimeError('Observer did not confirm cleanup; refuse overlapping model restoration')
        guard = json.loads(guard_path.read_text())
        if guard.get('cleanup_confirmed') is not True:
            record['cleanup_uncertain'] = True
            raise RuntimeError('Observer could not confirm owned-group cleanup')
        record['blocks'].append({'index': index, 'observer': guard})
        if result or guard['exitcode'] or guard['stop_reason'] is not None:
            raise RuntimeError('Observer/worker guard failed; preserve this trial')
        data = json.loads((directory/f'block-{index}/result.json').read_text())
        if data['status'] != 'complete':
            raise RuntimeError('Backend block incomplete')
        print('Block', index, ORDER[index], sum(row['passed'] for row in data['cases']),
              '/', len(data['cases']), 'tasks correct', flush=True)


def validate_continuation(prior, bundle_directory, approved):
    prior = Path(prior).resolve()
    if not prior.is_relative_to(ROOT/'.native-runtime/coding-v2'):
        raise ValueError('Continuation must use an existing private comparison')
    old = json.loads((prior/'plan.json').read_text())
    recovery = json.loads((prior/'recovery-v1.json').read_text())
    if (recovery.get('restored') is not True or recovery.get('experiment_processes_absent_before_restore') is not True
            or recovery.get('normal_ready') is not True or recovery.get('native_model') != approved['native_model']):
        raise ValueError('Prior experiment needs independently verified recovery')
    for key in ('context', 'thinking', 'native_model', 'native_sha256', 'sdk_model', 'sdk_sha256',
                'sdk_packages', 'fixture_hashes', 'tasks_per_block'):
        from benchmarks.coding_eval_v2 import equal
        if not equal(old.get(key), approved.get(key)):
            raise ValueError('Scoring, model or fixture invariants changed')
    if tuple(old.get('order', [])) != ORDER or tuple(approved.get('order', [])) != ORDER:
        raise ValueError('Counterbalanced condition order changed')
    allowed = {'benchmarks/litert_guard.py', 'benchmarks/coding_compare_control.py',
               'benchmarks/coding_comparison_v2.py', 'benchmarks/litert_http.py'}
    if set(old['code_hashes']) != set(approved['code_hashes']):
        raise ValueError('Dependency set changed')
    if any(old['code_hashes'][name] != value for name, value in approved['code_hashes'].items() if name not in allowed):
        raise ValueError('Generation/scoring implementation changed')
    for index in (1, 2, 3):
        if list((prior/f'block-{index}').glob('**/attempt-*.json')):
            raise ValueError('Do not reset proposals from an already attempted condition')
    data = json.loads((prior/'block-0/result.json').read_text())
    guard = json.loads((prior/'observer-0.json').read_text())
    expected = {(case['id'], arm) for case in load(bundle_directory)['public']
                for arm in ('implementation', 'seeded_repair')}
    if (data['status'] != 'complete' or data['variant'] != 'installed'
            or {(row['id'], row['arm']) for row in data['cases']} != expected
            or len(data['cases']) != len(expected) or type(guard.get('exitcode')) is not int
            or guard['exitcode'] != 0 or guard['stop_reason'] is not None):
        raise ValueError('Only a complete untouched native reference block can be inherited')
    if data.get('weight_sha256') != approved['native_sha256']:
        raise ValueError('Native reference used a different model')
    budgets = {'context': 16384, 'max_tokens': 3072, 'case_budget_seconds': 300,
               'response_seconds': 120, 'attempts': 3}
    if data['thinking'] is not False or any(type(data.get(key)) is not int or data[key] != value for key, value in budgets.items()):
        raise ValueError('Original native budgets differ')
    from benchmarks.coding_generation_v2 import SAMPLING
    if not equal(data['sampling'], SAMPLING):
        raise ValueError('Original native sampler differs')
    def normalized(command):
        result = [value for value in command if value not in ('--metrics', '--slots')]
        result[result.index('--port')+1] = '<private-port>'
        return result
    if normalized(data['runtime_command']) != normalized(gemma._server_command(vision=False)):
        raise ValueError('Native runtime configuration changed during interruption')
    return prior, guard


def run(bundle_directory, prior_directory=None):
    os.umask(0o077)
    approved = plan(bundle_directory)
    inherited = validate_continuation(prior_directory, bundle_directory, approved) if prior_directory else None
    directory = ROOT/'.native-runtime/coding-v2'/('comparison-'+uuid4().hex)
    directory.mkdir(mode=0o700, parents=True)
    private_json(directory/'plan.json', approved)
    record = {'status': 'running', 'blocks': [], 'cleanup_uncertain': False}
    if inherited:
        import shutil
        prior, guard = inherited
        shutil.copytree(prior/'block-0', directory/'block-0')
        record['blocks'].append({'index': 0, 'observer': guard, 'inherited': True})
        private_json(directory/'continuation.json', {'prior': str(prior.relative_to(ROOT)),
            'native_block_preserved_without_replay': True, 'sdk_coding_proposals_before_change': 0,
            'changes': ['observer cleanup receipt repair', 'SDK local-attention ring-buffer cache'],
            'limits': 'Interrupted counterbalance; earlier native reference retained, not a continuous uninterrupted measurement.'})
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
            if inherited:
                blocks(bundle_directory, directory, approved, record, start_index=1)
            else:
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
    parser.add_argument('--continue-from', type=Path, help='Retain a recovered native reference block without replaying proposals')
    arguments = parser.parse_args()
    if not arguments.run:
        approved = plan(arguments.bundle)
        if arguments.continue_from:
            prior, _ = validate_continuation(arguments.continue_from, arguments.bundle, approved)
            approved['continue_from'] = str(prior.relative_to(ROOT))
        print(json.dumps(approved, indent=2))
    else:
        def interrupted(signum, frame):
            raise KeyboardInterrupt('Owner stopped focused comparison')
        signal.signal(signal.SIGTERM, interrupted)
        directory = run(arguments.bundle, arguments.continue_from)
        result = json.loads((directory/'controller.json').read_text())
        raise SystemExit(0 if result['status'] == 'complete' else 1)
