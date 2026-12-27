"""Guarded current-Dory proposals for coding/long tasks; host validation is required."""

import argparse
import dataclasses
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import threading
from unittest.mock import patch
from uuid import uuid4

import local_gemma as gemma
from benchmarks.coding_bundle_v2 import ROOT, digest, private_json
from benchmarks.coding_compare_control import protected
from benchmarks.coding_generation_v2 import collect
from benchmarks.dory_version_trial import configuration
from benchmarks.inference_runtime import Runtime
from overnight_coding import restore, stop_child

POLICY = ROOT/'benchmarks/dory-current.json'
OBSERVER = ROOT/'.native-runtime/litert-qualification/venv/bin/python'


def execution_device(architecture, cpu_only, memory):
    if type(architecture) is not str or type(cpu_only) is not bool or type(memory) is not int:
        raise ValueError('Exact destination hardware facts required')
    if architecture == 'arm64' and cpu_only is False and memory >= 24*1024**3:
        return 'M5', OBSERVER
    from benchmarks.dory_peer_control import device
    role, _ = device(architecture, cpu_only, memory)
    from tool_arguments import copy_object
    summary = copy_object((ROOT/f'benchmarks/dory2-{role.lower()}-summary.json').read_text())
    if (summary.get('status') != 'complete' or summary.get('quality_release_qualified') is not False
            or summary.get('architecture') != architecture
            or summary.get('cpu_only') is not cpu_only
            or type(summary.get('memory_bytes')) is not int or summary['memory_bytes'] != memory
            or any(summary.get(key) is not True for key in ('resource_fit_passed',
                'original_state_restored', 'private_settings_preserved', 'cleanup_confirmed'))
            or summary.get('thinking') is not False
            or type(summary.get('loops')) is not int or summary['loops'] != 4
            or type(summary.get('context')) is not int or summary['context'] != 4096
            or summary.get('cache') != 'last_loop'):
        raise ValueError('Peer resource qualification missing or changed; no model switched')
    selected = summary if role == 'Small' else summary.get('variants', {}).get('dory2', {})
    provenance = copy_object((ROOT/'benchmarks/dory2-provenance.json').read_text())
    if (selected.get('model_sha256') != provenance['local_q5']['sha256']
            or selected.get('resources', {}).get('guard_stop_reason', 'missing') is not None):
        raise ValueError('Peer evidence model/guard mismatch')
    observer = (OBSERVER if role == 'Small' else
                ROOT/'.native-runtime/dory2/observer/bin/python')
    if not observer.is_file():
        raise ValueError('Prepared destination observer missing; app environment is unchanged')
    return role, observer


def request(prompt, seconds):
    if type(prompt) is not str or not prompt.strip() or len(prompt.encode('utf-8')) > 10000:
        raise ValueError('Prompt must contain 1–10000 UTF-8 bytes; no truncation')
    if type(seconds) is not int or not 1 <= seconds <= 600:
        raise ValueError('Use an exact integer response budget of 1–600 seconds')
    from tool_arguments import copy_object
    policy = copy_object(POLICY.read_text())
    expected = dict(version=1, selected='dory2', thinking=False, loops=4, cache='last_loop',
                    context=4096, max_response_seconds=600, max_output_tokens=2048,
                    validation_required=True, quality_release_qualified=False)
    from benchmarks.coding_eval_v2 import equal
    labels = {'scope', 'decision', 'evidence'}
    if (set(policy) != set(expected) | labels | {'known_limits'}
            or any(type(policy[k]) is not str or not policy[k] for k in labels)
            or type(policy['known_limits']) is not list or not policy['known_limits']
            or any(type(v) is not str or not v for v in policy['known_limits'])
            or any(not equal(policy.get(k), v) for k, v in expected.items())):
        raise ValueError('Current Dory policy requires review; no silent model change')
    return dict(prompt=prompt, response_seconds=seconds, max_tokens=2048,
                thinking=False, policy_sha256=digest(POLICY), source_sha256=digest(Path(__file__)))


def worker(directory):
    from tool_arguments import copy_object
    from benchmarks.coding_eval_v2 import equal
    specification = copy_object((directory/'request.json').read_text())
    approved = request(specification['prompt'], specification['response_seconds'])
    if not equal(specification, approved):
        raise ValueError('Task/policy changed before loading')
    asset, checksum, command = configuration('dory2')
    if digest(asset) != checksum:
        raise ValueError('Dory 2 asset checksum mismatch')
    profile = dataclasses.replace(gemma.PROFILE, directory=asset.parent, files=(asset.name,),
                                  context=4096, draft=None, projector=None)
    def launch(*, vision=False):
        if vision:
            raise ValueError('Dory is text only')
        return command.copy()
    record = dict(status='failed', model=asset.name, validation_required=True)
    try:
        with patch.multiple(gemma, PROFILE=profile, TARGET=asset, DRAFT=None, MMPROJ=None,
                            _server_command=launch):
            with Runtime(http_timeout=30, deadline_seconds=850) as runtime:
                try:
                    record['load'] = runtime.start()
                    record['generation'] = collect(runtime, prompt=approved['prompt'],
                        response_seconds=approved['response_seconds'], max_tokens=2048)
                    from benchmarks.coding_trial_v2 import complete
                    record['status'] = ('unverified_proposal' if complete(record['generation'])
                                        else 'incomplete_proposal')
                finally:
                    record['shutdown'] = runtime.stop()
                    record['resources'] = runtime.summary()
                    if runtime.reason:
                        raise RuntimeError(runtime.reason)
    finally:
        private_json(directory/'proposal.json', record)


def run(prompt, seconds=600):
    specification = request(prompt, seconds)
    memory = int(subprocess.check_output(['sysctl', '-n', 'hw.memsize'], text=True).strip())
    role, observer = execution_device(platform.machine(), gemma.CPU_ONLY, memory)
    os.umask(0o077)
    directory = ROOT/'.native-runtime/dory2/jobs'/uuid4().hex
    directory.mkdir(mode=0o700, parents=True)
    private_json(directory/'request.json', specification)
    record = dict(status='failed', device=role, cleanup_uncertain=False, validation_required=True)
    before = protected()
    stopped = was_running = False
    original_backend = None
    cafe = None
    timer = threading.Timer(10, (waiting := threading.Event()).set)
    try:
        timer.start()
        with gemma.exclusive_model_runtime(cancelled=waiting):
            timer.cancel()
            if gemma._managed_pid(vision=True):
                raise ValueError('Return the normal model to text mode first')
            from inference_backends.routing import resident
            original = resident(gemma)
            was_running = original is not None
            original_backend = original['backend'] if original else None
            record['original_backend'] = original_backend
            if gemma._healthy() and not was_running:
                raise ValueError('Unmanaged model state; no switch attempted')
            stopped = True
            target = gemma.backend_selection.target() if original_backend == 'litert' else gemma.TARGET
            gemma.stop_server(target)
            cafe = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-w', str(os.getpid())],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
            command = [str(observer), '-m', 'benchmarks.litert_guard', '--prefix',
                str(directory/'observer'), '--deadline-seconds', '900', '--',
                sys.executable, str(Path(__file__).resolve()), '--worker', str(directory)]
            child = None
            try:
                with (directory/'controller.log').open('x') as log:
                    child = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                        stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                    code = child.wait(timeout=945)
            finally:
                if child is not None:
                    stop_child(child)
                try:
                    guard = json.loads((directory/'observer.json').read_text())
                except (OSError, ValueError):
                    guard = {}
                record['cleanup_uncertain'] = guard.get('cleanup_confirmed') is not True
            record['observer'] = guard
            if record['cleanup_uncertain'] or code or guard.get('exitcode') != 0 or guard.get('stop_reason'):
                raise RuntimeError('Dory job/guard failed; no replay')
            record['status'] = json.loads((directory/'proposal.json').read_text())['status']
    except BaseException as error:
        record.update(status='failed', error_type=type(error).__name__, error=str(error)[:200])
    finally:
        timer.cancel()
        if cafe is not None:
            try:
                stop_child(cafe)
            except Exception as error:
                record['caffeinate_cleanup_error'] = type(error).__name__
        if stopped and not record['cleanup_uncertain']:
            try:
                record['restored_original_state'] = restore(gemma, was_running, directory,
                                                          backend=original_backend)
            except Exception as error:
                record['restored_original_state'] = False
                record['restoration_error'] = type(error).__name__
        else:
            record['restored_original_state'] = not stopped
        record['private_settings_preserved'] = protected() == before
        if (not record['restored_original_state'] or not record['private_settings_preserved']
                or 'caffeinate_cleanup_error' in record):
            record['status'] = 'failed'
        private_json(directory/'controller.json', record)
    print('Dory 2 job:', directory, record['status'], 'restored:', record['restored_original_state'], flush=True)
    return directory


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prompt-file', type=Path)
    parser.add_argument('--response-seconds', type=int, default=600)
    parser.add_argument('--worker', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    if args.worker:
        worker(args.worker)
    else:
        if not args.prompt_file:
            parser.error('--prompt-file is required')
        result = run(args.prompt_file.read_text(), args.response_seconds)
        status = json.loads((result/'controller.json').read_text())['status']
        raise SystemExit(0 if status == 'unverified_proposal' else 1)
