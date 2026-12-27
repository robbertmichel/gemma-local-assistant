"""Run the owner-authorised Dory version trial with restoration and provenance."""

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
from benchmarks.coding_bundle_v2 import ROOT, SOURCES, digest, private_json, load
from benchmarks.coding_compare_control import protected
from benchmarks.dory_version_trial import ORDER, BLOCK_SECONDS, configuration, freeze
from overnight_coding import restore, stop_child

CODE = tuple(dict.fromkeys(SOURCES+(
    'benchmarks/dory_version_cases.py', 'benchmarks/dory_version_trial.py',
    'benchmarks/dory_version_control.py', 'benchmarks/coding_generation_v2.py',
    'benchmarks/inference_runtime.py', 'benchmarks/litert_guard.py',
    'benchmarks/inference_cases.py', 'benchmarks/programming_trial.py',
    'benchmarks/dory_trial.py', 'benchmarks/quality-release-gates.json',
    'benchmarks/dory-provenance.json', 'benchmarks/dory2-provenance.json',
    'local_gemma.py', 'model_transport.py', 'overnight_coding.py')))
OBSERVER = ROOT/'.native-runtime/litert-qualification/venv/bin/python'


def plan(directory):
    models = {}
    for version in ('dory1', 'dory2'):
        asset, expected, command = configuration(version)
        if digest(asset) != expected:
            raise ValueError('Pinned asset changed')
        models[version] = dict(file=asset.name, sha256=expected, bytes=asset.stat().st_size,
            executable_sha256=digest(Path(command[0])), command=command)
    template = ROOT/'.native-runtime/dory-bf16/inputs/chat_template.jinja'
    return dict(order=list(ORDER), thinking=False, context=4096, loops=4, cache='last_loop',
        models=models, old_template_sha256=digest(template),
        code_hashes={n: digest(ROOT/n) for n in CODE},
        manifest_sha256=digest(directory/'bundle/manifest.json'),
        text_sha256=digest(directory/'bundle/text.json'), machine=platform.platform(),
        hardware=subprocess.check_output(['sysctl', '-n', 'hw.memsize'], text=True).strip(),
        budgets=dict(attempts=3, task_seconds=300, response_seconds=300, coding_tokens=2048,
                     text_seconds=30, text_tokens=96, block_seconds=BLOCK_SECONDS),
        adoption=dict(scope='Dory experiment only; preserve daily Gemma routing',
            tied_results='Prefer Dory 2.0 as requested by owner',
            required=['All four blocks/Stop/recovery/cleanup/restoration complete without guards',
                'Dory 2 has no lost paired text case; at least 29/30 per repetition',
                'All number/negation/action-honesty/source-boundary controls correct',
                'All five JSON controls exactly formatted per repetition',
                'No lost paired final coding case; aggregate first/final scores no lower per arm',
                'At least 4/6 final coding outcomes correct per repetition'],
            performance='Report latency/CPU/memory regressions; no time-only rejection within budgets',
            unqualified=['Speech/speaker/ASR policy gates: text-only trial',
                         'Energy, full repository edits, other-machine qualification']),
        limits='Whole version/runtime stacks: distinct official forks and weight architectures. '
               'Q5 matches quantization class, not tensors or exact effective precision. '
               'ABBA fresh processes; warm filesystem; one model; no hidden-test feedback.')


def unchanged(directory, approved):
    load(directory/'bundle')
    if any(digest(ROOT/n) != h for n, h in approved['code_hashes'].items()):
        raise ValueError('Frozen source changed')
    if (digest(directory/'bundle/manifest.json') != approved['manifest_sha256']
            or digest(directory/'bundle/text.json') != approved['text_sha256']):
        raise ValueError('Frozen fixtures changed')


def continuation(prior):
    prior = Path(prior).resolve()
    if not prior.is_relative_to(ROOT/'.native-runtime/dory2'):
        raise ValueError('Continuation needs the private interrupted comparison')
    load(prior/'bundle')
    old = json.loads((prior/'plan.json').read_text())
    controller = json.loads((prior/'controller.json').read_text())
    guard = json.loads((prior/'observer-0.json').read_text())
    if (controller['restored_original_state'] is not True
            or controller['private_settings_preserved'] is not True
            or controller['cleanup_uncertain'] is not False
            or guard['cleanup_confirmed'] is not True or guard['stop_reason'] is not None):
        raise ValueError('Original failure needs verified cleanup/restoration')
    if any((prior/f'block-{i}').exists() for i in (1, 2, 3)):
        raise ValueError('Do not reset an already attempted later condition')
    allowed = {'benchmarks/dory_version_trial.py', 'benchmarks/dory_version_control.py'}
    if set(old['code_hashes']) != set(CODE) or any(digest(ROOT/n) != h
            for n, h in old['code_hashes'].items() if n not in allowed):
        raise ValueError('Only cancellation/continuation transport may change')
    return prior, old


def run(prior=None):
    os.umask(0o077)
    if platform.machine() != 'arm64' or gemma.CPU_ONLY or gemma.PROFILE.context != 16384:
        raise ValueError('This first trial requires the selected M5 16K GPU profile')
    inherited = continuation(prior) if prior else None
    directory = ROOT/'.native-runtime/dory2'/('comparison-'+uuid4().hex)
    directory.mkdir(mode=0o700, parents=True)
    if inherited:
        import shutil
        shutil.copytree(inherited[0]/'bundle', directory/'bundle')
        shutil.copy2(inherited[0]/'block-0/result.json', directory/'inherited-work.json')
        shutil.copy2(inherited[0]/'observer-0.json', directory/'inherited-observer.json')
    else:
        freeze(directory/'bundle')
    approved = plan(directory)
    if inherited:
        from benchmarks.coding_eval_v2 import equal
        for key in ('order', 'thinking', 'context', 'loops', 'cache', 'models',
                    'old_template_sha256', 'manifest_sha256', 'text_sha256', 'budgets', 'adoption'):
            if not equal(inherited[1][key], approved[key]):
                raise ValueError('Original comparison invariant changed')
        approved['continuation'] = dict(original_plan_sha256=digest(inherited[0]/'plan.json'),
            original_work_sha256=digest(directory/'inherited-work.json'),
            original_observer_sha256=digest(directory/'inherited-observer.json'),
            no_coding_proposals_replayed=True,
            limitation='Interrupted ABBA. First block coding/text retained; Stop/recovery alone rerun in a separate process.')
    private_json(directory/'plan.json', approved)
    record = dict(status='running', blocks=[], cleanup_uncertain=False)
    before = protected()
    stopped = was_running = False
    timer = threading.Timer(10, (waiting := threading.Event()).set)
    cafe = None
    try:
        timer.start()
        with gemma.exclusive_model_runtime(cancelled=waiting):
            timer.cancel()
            if gemma._managed_pid(vision=True):
                raise ValueError('Normal model must be in text mode')
            was_running = gemma._managed_pid(vision=False) is not None
            if gemma._healthy() and not was_running:
                raise ValueError('Unmanaged normal runtime')
            stopped = True
            gemma.stop_server()
            cafe = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-w', str(os.getpid())],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
            print('Private comparison:', directory, flush=True)
            for index, variant in enumerate(ORDER):
                unchanged(directory, approved)
                prefix = directory/f'observer-{index}'
                command = [str(OBSERVER), '-m', 'benchmarks.litert_guard', '--prefix', str(prefix),
                    '--deadline-seconds', str(BLOCK_SECONDS), '--', sys.executable,
                    '-m', 'benchmarks.dory_version_trial', '--bundle', str(directory/'bundle'),
                    '--output', str(directory/f'block-{index}'), '--block', str(index)]
                if inherited and index == 0:
                    command += ['--control-only-from', str(directory/'inherited-work.json')]
                print('Starting block', index, variant, flush=True)
                child = None
                try:
                    with (directory/f'controller-{index}.log').open('x') as log:
                        child = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                        code = child.wait(timeout=BLOCK_SECONDS+45)
                finally:
                    if child is not None:
                        stop_child(child)
                    try:
                        guard = json.loads(prefix.with_suffix('.json').read_text())
                    except (OSError, ValueError):
                        guard = {}
                    if guard.get('cleanup_confirmed') is not True:
                        record['cleanup_uncertain'] = True
                record['blocks'].append(dict(index=index, variant=variant, observer=guard))
                private_json(directory/f'progress-{index}.json', record)
                if (record['cleanup_uncertain'] or code or guard.get('exitcode') != 0
                        or guard.get('stop_reason') is not None):
                    raise RuntimeError('Worker/guard failed; preserve this trial')
                result = json.loads((directory/f'block-{index}/result.json').read_text())
                if result['status'] != 'complete':
                    raise RuntimeError('Incomplete block')
                print('Completed block', index, variant, 'text', sum(r['passed'] for r in result['text']),
                      '/30 coding', sum(r['passed'] for r in result['cases']), '/6', flush=True)
            unchanged(directory, approved)
            record['status'] = 'complete'
    except BaseException as error:
        record.update(status='failed', error_type=type(error).__name__, error=str(error)[:300])
    finally:
        timer.cancel()
        if cafe is not None:
            stop_child(cafe)
        record['restored_original_state'] = (restore(gemma, was_running, directory)
            if stopped and not record['cleanup_uncertain'] else not stopped)
        record['private_settings_preserved'] = protected() == before
        if not record['restored_original_state'] or not record['private_settings_preserved']:
            record['status'] = 'failed'
        private_json(directory/'controller.json', record)
    print(record['status'], 'restored', record['restored_original_state'], flush=True)
    return directory


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--continue-from', type=Path)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    result = run(args.continue_from)
    raise SystemExit(0 if json.loads((result/'controller.json').read_text())['status'] == 'complete' else 1)
