"""Focused Dory portability/resource checks on the two existing peer Macs."""

import argparse
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import threading
from uuid import uuid4

import local_gemma as gemma
from benchmarks.coding_bundle_v2 import ROOT, digest, private_json
from benchmarks.coding_compare_control import protected
from benchmarks.dory_version_control import plan as version_plan, unchanged
from benchmarks.dory_version_trial import freeze, BLOCK_SECONDS, ORDER
from benchmarks.build_dory2 import REVISION
from overnight_coding import restore, stop_child
from tool_arguments import copy_object


def device(architecture, cpu_only, memory):
    if type(architecture) is not str or type(cpu_only) is not bool or type(memory) is not int:
        raise ValueError('Exact hardware facts required')
    if architecture == 'arm64' and cpu_only is False and memory == 8*1024**3:
        return 'Small', [1]
    if architecture == 'x86_64' and cpu_only is True and memory == 32*1024**3:
        return 'Intel', [0, 1]
    raise ValueError('This focused runner is for the current 8 GiB Small and 32 GiB Intel')


def guarded(observer, command, prefix, record):
    child = None
    try:
        with prefix.with_suffix('.controller.log').open('x') as out:
            child = subprocess.Popen([str(observer), '-m', 'benchmarks.litert_guard',
                '--prefix', str(prefix), '--deadline-seconds', str(BLOCK_SECONDS), '--', *command],
                cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                start_new_session=True)
            code = child.wait(timeout=BLOCK_SECONDS+45)
    finally:
        if child is not None:
            stop_child(child)
        try:
            guard = copy_object(prefix.with_suffix('.json').read_text())
        except (OSError, ValueError):
            guard = {}
        record['cleanup_uncertain'] = record.get('cleanup_uncertain', False) or (
            child is not None and guard.get('cleanup_confirmed') is not True)
    record['blocks'].append(dict(observer=guard))
    if (code or record['cleanup_uncertain'] or type(guard.get('exitcode')) is not int
            or guard['exitcode'] != 0 or 'stop_reason' not in guard or guard['stop_reason'] is not None):
        raise RuntimeError('Peer worker/guard failed; no retry or next group')
    return guard


def make_plan(directory, observer):
    if platform.system() != 'Darwin':
        raise ValueError('Run on the actual destination Mac')
    memory = int(subprocess.check_output(['sysctl', '-n', 'hw.memsize'], text=True).strip())
    role, indices = device(platform.machine(), gemma.CPU_ONLY, memory)
    if gemma.PROFILE.context != 8192 or gemma.TARGET.name != gemma.PROFILES['small'].files[0]:
        raise ValueError('Keep the peer on its existing E2B/8K profile')
    observer = Path(observer).absolute()  # Keep the venv launcher, not its resolved base Python.
    if not observer.is_file():
        raise ValueError('Prepare a separate psutil observer; do not change app dependencies')
    builds = json.loads((ROOT/'.native-runtime/builds.json').read_text())
    binary = ROOT/'.native-runtime/dory2/build/bin/llama-server'
    receipt = builds.get('dory2-llama-server', {})
    if (receipt.get('architecture') != platform.machine() or receipt.get('revision') != REVISION
            or receipt.get('artifact_sha256') != digest(binary)):
        raise ValueError('Pinned destination-native build receipt required')
    plan = version_plan(directory)
    plan.update(device=role, executed_block_indices=indices,
        observer=str(observer), observer_psutil_version=subprocess.check_output(
            [str(observer), '-c', 'import psutil; print(psutil.__version__)'], text=True, timeout=15).strip(),
        scope='Fixed-case portability/resources only; reused M5 task schema, not a new held-out quality release.',
        design=('Candidate fit only; historical Dory 1 swap rejection is not a matched speed baseline.' if role == 'Small'
                else 'One fresh process/version, baseline then candidate. Single-pair CPU pilot, no variance or causal speed guarantee.'))
    plan['code_hashes']['benchmarks/dory_peer_control.py'] = digest(Path(__file__))
    plan['order'] = [ORDER[index] for index in indices]
    plan['adoption'] = dict(quality_release_qualified=False,
        scope='Device fit only; preserve daily E2B and owner-selected Dory 2 proposal policy.',
        resource_fit_requires='Every requested group/Stop/recovery/cleanup succeeds within unchanged guards, settings and original-state restoration.')
    return plan


def check_result(result, index, text_ids, case_keys, model=None):
    if (type(result) is not dict or result.get('status') != 'complete'
            or type(result.get('block')) is not int or result['block'] != index
            or result.get('variant') != ORDER[index] or result.get('thinking') is not False
            or type(result.get('context')) is not int or result['context'] != 4096
            or type(result.get('loops')) is not int or result['loops'] != 4
            or result.get('cache') != 'last_loop'):
        raise ValueError('Peer condition/completion mismatch')
    text, cases = result.get('text'), result.get('cases')
    if type(text) is not list or type(cases) is not list:
        raise ValueError('Missing actual peer results')
    if (any(type(r) is not dict or type(r.get('id')) is not str or type(r.get('passed')) is not bool
            for r in text+cases) or any(type(r.get('arm')) is not str for r in cases)):
        raise ValueError('Invalid result identity/score type')
    if (len(text) != len(text_ids) or {r['id'] for r in text} != text_ids
            or len(cases) != len(case_keys) or {(r['id'], r.get('arm')) for r in cases} != case_keys):
        raise ValueError('Missing/duplicate task coverage')
    if model is not None:
        from benchmarks.coding_eval_v2 import equal
        if (result.get('weight_sha256') != model['sha256']
                or not equal(result.get('runtime_command'), model['command'])):
            raise ValueError('Actual model/runtime command differs from the frozen plan')


def run(directory, observer):
    os.umask(0o077)
    directory = Path(directory).resolve()
    if not directory.is_relative_to((ROOT/'.native-runtime/dory2').resolve()):
        raise ValueError('Use a fresh private Dory 2 result directory')
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    bundle = freeze(directory/'bundle')
    text_ids = {row['id'] for row in json.loads((directory/'bundle/text.json').read_text())}
    case_keys = {(c['id'], arm) for c in bundle['public'] for arm in ('implementation', 'seeded_repair')}
    approved = make_plan(directory, observer)
    private_json(directory/'plan.json', approved)
    record = dict(status='failed', blocks=[], cleanup_uncertain=False,
                  device=approved['device'], requested_blocks=approved['executed_block_indices'])
    before = protected()
    stopped = was_running = False
    timer = threading.Timer(10, (waiting := threading.Event()).set)
    cafe = None
    try:
        timer.start()
        with gemma.exclusive_model_runtime(cancelled=waiting):
            timer.cancel()
            if gemma._managed_pid(vision=True):
                raise ValueError('Original model must be in text mode')
            was_running = gemma._managed_pid(vision=False) is not None
            record['original_model_running'] = was_running
            if gemma._healthy() and not was_running:
                raise ValueError('Unmanaged normal server; no model changed')
            stopped = True
            gemma.stop_server()
            cafe = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-w', str(os.getpid())],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
            for index in approved['executed_block_indices']:
                unchanged(directory, approved)
                print(approved['device'], 'starting block', index, ORDER[index], flush=True)
                command = [sys.executable, '-m', 'benchmarks.dory_version_trial',
                    '--bundle', str(directory/'bundle'), '--output', str(directory/f'block-{index}'),
                    '--block', str(index)]
                guarded(Path(approved['observer']), command, directory/f'observer-{index}', record)
                result = json.loads((directory/f'block-{index}/result.json').read_text())
                check_result(result, index, text_ids, case_keys, approved['models'][ORDER[index]])
                print(approved['device'], ORDER[index], 'text', sum(r['passed'] for r in result['text']),
                      '/30 coding', sum(r['passed'] for r in result['cases']), '/6', flush=True)
            unchanged(directory, approved)
            record['status'] = 'complete'
    except BaseException as error:
        record.update(status='failed', error_type=type(error).__name__, error=str(error)[:250])
    finally:
        timer.cancel()
        if cafe is not None:
            try:
                stop_child(cafe)
            except Exception as error:
                record['caffeinate_cleanup_error'] = type(error).__name__
        if stopped and not record['cleanup_uncertain']:
            try:
                record['restored_original_state'] = restore(gemma, was_running, directory)
            except Exception as error:
                record.update(restored_original_state=False, restoration_error=type(error).__name__)
        else:
            record['restored_original_state'] = not stopped
        record['private_settings_preserved'] = protected() == before
        if not record['restored_original_state'] or not record['private_settings_preserved']:
            record['status'] = 'failed'
        private_json(directory/'controller.json', record)
    print(approved['device'], record['status'], 'restored', record['restored_original_state'], flush=True)
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observer', type=Path, required=True)
    parser.add_argument('--output', type=Path,
                        default=ROOT/'.native-runtime/dory2'/('peer-trial-'+uuid4().hex))
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    def interrupted(*_):
        raise KeyboardInterrupt('Peer trial interrupted')
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    if args.run:
        result = run(args.output, args.observer)
        raise SystemExit(0 if result['status'] == 'complete' else 1)
    print('No models started. Add --run for the focused guarded peer trial.')
