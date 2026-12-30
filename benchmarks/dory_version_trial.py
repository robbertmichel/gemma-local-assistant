"""Frozen fresh Dory 1/2 fixtures and matched, guarded worker blocks."""

import argparse
import dataclasses
import hashlib
import inspect
import json
from pathlib import Path
import time
from unittest.mock import patch

import local_gemma as gemma
from benchmarks import dory_version_cases as cases
from benchmarks.coding_bundle_v2 import ARTIFACTS, SOURCES, ROOT, digest, load, private_json
from benchmarks.coding_eval_v2 import evaluate
from benchmarks.coding_generation_v2 import collect, SAMPLING
from benchmarks.coding_trial_v2 import solve, complete
from benchmarks.inference_runtime import Runtime

ORDER = ('dory1', 'dory2', 'dory2', 'dory1')
BLOCK_SECONDS = 3600


def freeze(directory):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    public = cases.fixtures()
    references = {c['id']: inspect.getsource(getattr(cases, c['function'])) for c in public}
    seeds = dict(references)
    seeds['runs'] = seeds['runs'].replace('type(ms) is not int', 'not isinstance(ms, int)')
    seeds['assignments'] = seeds['assignments'].replace("split('=', 1)", "split('=')")
    seeds['connections'] = seeds['connections'].replace("key=lambda row: row['name'])",
                                                       "key=lambda row: row['name'], reverse=True)")
    hidden = cases.heldout()
    outcomes = []
    for c in public:
        i = c['id']
        outcomes.append(dict(id=i, reference_public=evaluate(references[i], c),
            reference_heldout=evaluate(references[i], dict(c, tests=hidden[i])),
            seed_public=evaluate(seeds[i], c)))
    for name, value in (('public.json', public), ('heldout.json', hidden),
                        ('references.json', references), ('seeds.json', seeds),
                        ('preflight.json', outcomes), ('text.json', cases.text_cases())):
        private_json(directory/name, value)
    passed = all(r['reference_public']['passed'] and r['reference_heldout']['passed']
                 and r['seed_public']['status'] == 'complete' and not r['seed_public']['passed']
                 for r in outcomes)
    private_json(directory/'manifest.json', dict(version=2,
        status='frozen' if passed else 'preflight_failed', preflight_checker='sandbox-v2',
        hashes={n: digest(directory/n) for n in ARTIFACTS},
        source_hashes={n: digest(ROOT/n) for n in SOURCES}))
    if not passed:
        raise ValueError('Reference/defect preflight failed; preserve this bundle')
    return load(directory)


def configuration(variant):
    if variant not in ('dory1', 'dory2'):
        raise ValueError('Unknown Dory version')
    from benchmarks.dory_trial import command
    old = json.loads((ROOT/'benchmarks/dory-provenance.json').read_text())
    new = json.loads((ROOT/'benchmarks/dory2-provenance.json').read_text())
    asset = (ROOT/'.native-runtime/dory/assets'/old['file'] if variant == 'dory1'
             else ROOT/'.native-runtime/dory2/assets'/new['local_q5']['file'])
    expected = old['sha256'] if variant == 'dory1' else new['local_q5']['sha256']
    cmd = command(asset, 4, 'last_loop', 4096, cpu=gemma.CPU_ONLY)
    cmd[cmd.index('--reasoning')+1] = 'off'
    if variant == 'dory1':
        cmd += ['--chat-template-file', str(ROOT/'.native-runtime/dory-bf16/inputs/chat_template.jinja')]
    else:
        cmd[0] = str(ROOT/'.native-runtime/dory2/build/bin/llama-server')
        cmd[-1] = cmd[-1].replace('dory.', 'dory2.')
        cmd += ['--cors-origins', 'localhost']
    return asset, expected, cmd


def block(bundle_directory, output, index, control_only_from=None):
    if type(index) is not int or not 0 <= index < len(ORDER):
        raise ValueError('Invalid counterbalanced index')
    bundle = load(bundle_directory)
    asset, expected, command = configuration(ORDER[index])
    if digest(asset) != expected:
        raise ValueError('Model checksum mismatch')
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = dict(status='running', variant=ORDER[index], block=index, text=[], cases=[],
                  weight_sha256=expected, runtime_command=command, sampling=SAMPLING,
                  thinking=False, loops=4, cache='last_loop', context=4096,
                  task_budget_seconds=300, response_seconds=300, max_tokens=2048)
    inherited = None
    if control_only_from is not None:
        if index != 0:
            raise ValueError('Only the interrupted first block may retain completed work')
        inherited = json.loads(Path(control_only_from).read_text())
        from benchmarks.coding_eval_v2 import equal
        for key in ('variant', 'block', 'weight_sha256', 'runtime_command', 'sampling',
                    'thinking', 'loops', 'cache', 'context', 'task_budget_seconds',
                    'response_seconds', 'max_tokens'):
            if not equal(inherited[key], report[key]):
                raise ValueError('Interrupted block condition changed')
        if (len(inherited['text']) != 30 or len(inherited['cases']) != 6
                or inherited['resources']['guard_stop_reason'] is not None
                or inherited.get('error') != 'Request ended before observed generation: RequestError'):
            raise ValueError('Only the complete-work/failed-Stop block can be inherited')
        report['inherited_work_sha256'] = digest(Path(control_only_from))
        report['inherited_resources'] = inherited['resources']
        report['inherited_load'] = inherited['load']
        report['text'], report['cases'] = inherited['text'], inherited['cases']
    sequence = 0
    def save():
        nonlocal sequence
        private_json(output/f'checkpoint-{sequence:03d}.json', report)
        sequence += 1
    profile = dataclasses.replace(gemma.PROFILE, directory=asset.parent, files=(asset.name,),
                                  context=4096, draft=None, projector=None)
    def launch(*, vision=False):
        if vision:
            raise ValueError('Dory text only')
        return command.copy()
    began = time.monotonic()
    try:
        with patch.multiple(gemma, PROFILE=profile, TARGET=asset, DRAFT=None, MMPROJ=None,
                            _server_command=launch):
            with Runtime(http_timeout=30, deadline_seconds=BLOCK_SECONDS-30) as runtime:
                try:
                    report['load'] = runtime.start(); save()
                    for case in [] if inherited else json.loads((Path(bundle_directory)/'text.json').read_text()):
                        row = collect(runtime, prompt=case['prompt'], response_seconds=30,
                                      max_tokens=96)
                        row.update(id=case['id'], category=case['category'],
                                   passed=complete(row) and row['answer'].strip() == case['expected'])
                        report['text'].append(row); save()
                        print(ORDER[index], case['id'], row['passed'], round(row['wall_ms']), flush=True)
                        if runtime.reason or row.get('settlement_error'):
                            raise RuntimeError('Guard/settlement failed')
                    for case in [] if inherited else bundle['public']:
                        for arm in ('implementation', 'seeded_repair'):
                            print(ORDER[index], case['id'], arm, 'starting', flush=True)
                            def generate(**kwargs):
                                return collect(runtime, **kwargs)
                            result = solve(bundle_directory, case['id'], arm, generate,
                                output/(case['id']+'-'+arm), budget=300,
                                response_seconds=300, max_tokens=2048)
                            report['cases'].append(result); save()
                            print(ORDER[index], case['id'], arm, result['outcome'],
                                  round(result['elapsed_seconds'], 2), flush=True)
                            if runtime.reason or any(a.get('generation', {}).get('settlement_error')
                                                     for a in result['attempts']):
                                raise RuntimeError('Guard/settlement failed')
                    from benchmarks.inference_cases import Job, wait_busy, stop_job
                    # Preserve the experimental target instead of applying daily task routing.
                    with patch.object(gemma, 'chat', gemma._chat):
                        job = Job()
                        try:
                            busy = wait_busy(runtime, job, min_decoded=1, timeout=60)
                            report['stop'] = stop_job(runtime, job, busy, timeout=15)
                        finally:
                            job.cancelled.set(); job.thread.join(timeout=5)
                    ready = collect(runtime, prompt='Reply with only READY.', response_seconds=30, max_tokens=16)
                    report['recovery'] = ready
                    if not complete(ready) or ready['answer'].strip() != 'READY':
                        raise RuntimeError('Recovery failed')
                    report['status'] = 'complete'
                finally:
                    report['shutdown'] = runtime.stop()
                    report['resources'] = runtime.summary(); save()
                    if runtime.reason:
                        report['status'] = 'failed'
                        raise RuntimeError(runtime.reason)
    except BaseException as error:
        report.update(status='failed', error_type=type(error).__name__, error=str(error)[:300])
        raise
    finally:
        report['elapsed_seconds'] = time.monotonic()-began
        private_json(output/'result.json', report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--block', type=int, required=True)
    parser.add_argument('--control-only-from', type=Path)
    args = parser.parse_args()
    block(args.bundle, args.output, args.block, args.control_only_from)
