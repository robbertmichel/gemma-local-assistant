"""M5 thinking-off native/LiteRT repeated blocks using one frozen coding bundle."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import resource
import time
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.coding_bundle_v2 import load, private_json
from benchmarks.coding_generation_v2 import collect, SAMPLING
from benchmarks.coding_trial_v2 import solve, complete
from benchmarks.inference_runtime import Runtime
from benchmarks.overnight_trial import configured
from benchmarks.qat_e2b import calibrate_cpu, cpu_total

ORDER = ('installed', 'litert', 'litert', 'installed')
BLOCK_SECONDS = 2100
SDK_OPTIONS = {'use_ringbuffers_local_attention': True}


@contextmanager
def coding_configured(variant):
    with configured(variant):
        if variant != 'litert':
            yield
            return
        original = gemma._server_command
        def command(*, vision=False):
            return original(vision=vision)+['--ringbuffers-local-attention']
        with patch.object(gemma, '_server_command', command):
            yield


def children_cpu():
    value = resource.getrusage(resource.RUSAGE_CHILDREN)
    return value.ru_utime+value.ru_stime


def run_block(bundle_directory, output, index):
    if type(index) is not int or not 0 <= index < len(ORDER):
        raise ValueError('Use a declared counterbalanced block index')
    bundle = load(bundle_directory)
    if bundle['manifest']['preflight_checker'] != 'sandbox-v2':
        raise ValueError('Real sandbox preflight required')
    if gemma.PROFILE.context != 16384 or gemma.CPU_ONLY:
        raise ValueError('This comparison requires the selected M5 16K GPU profile')
    if any(gemma._managed_pid(profile.target) for profile in gemma.PROFILES.values()):
        raise ValueError('Controller must exclusively release normal models first')
    output = Path(output); output.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {'status': 'running', 'block': index, 'variant': ORDER[index], 'thinking': False,
              'context': 16384, 'sampling': SAMPLING, 'sdk_options': SDK_OPTIONS if ORDER[index]=='litert' else None,
              'cases': [], 'cpu_calibration': calibrate_cpu(),
              'prompt_byte_cap': 10000, 'case_budget_seconds': 300, 'response_seconds': 120,
              'max_tokens': 3072, 'attempts': 3,
              'limits': 'Fresh backend process, warm filesystem; new conversations, no tool execution or app edits. Different quantized model packages; this compares installed stacks, not isolated backend causality.'}
    sequence = 0
    def save():
        nonlocal sequence
        private_json(output/f'checkpoint-{sequence:03d}.json', report); sequence += 1
    began = time.monotonic(); save()
    try:
        with coding_configured(ORDER[index]):
            with Runtime(http_timeout=30, deadline_seconds=BLOCK_SECONDS) as runtime:
                try:
                    import hashlib
                    expected = (gemma.PROFILES['medium'].checksums[0] if ORDER[index] == 'installed' else
                        next(item['sha256'] for item in json.loads((Path(__file__).parent/'litert-provenance.json').read_text())['larger_models']
                             if item['file'] == gemma.TARGET.name))
                    verified_at = time.monotonic()
                    with gemma.TARGET.open('rb') as stream:
                        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
                    if actual != expected:
                        raise ValueError('Pinned model checksum changed')
                    report['weight_sha256'] = actual
                    if gemma.DRAFT is not None:
                        with gemma.DRAFT.open('rb') as stream:
                            report['draft_sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
                    import shutil
                    command = gemma._server_command(vision=False)
                    executable = shutil.which(command[0])
                    if executable is None:
                        raise ValueError('Selected runtime executable missing')
                    with open(executable, 'rb') as stream:
                        report['executable_sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
                    report['runtime_command'] = command
                    report['weight_check_seconds'] = time.monotonic()-verified_at
                    report['load'] = runtime.start(); save()
                    ready = collect(runtime, prompt='Reply with only READY.', response_seconds=30, max_tokens=16)
                    report['warmup'] = ready; save()
                    if not complete(ready) or ready['answer'].strip() != 'READY':
                        raise RuntimeError('Warmup/readiness failed')
                    for case in bundle['public']:
                        for arm in ('implementation', 'seeded_repair'):
                            if runtime.reason:
                                raise RuntimeError(runtime.reason)
                            label = case['id']+'-'+arm
                            print(ORDER[index], label, 'starting', flush=True)
                            before = runtime.snapshot()['process']
                            parent_cpu, child_cpu = time.process_time(), children_cpu()
                            generation = 0
                            def generate(**kwargs):
                                nonlocal generation
                                import os
                                descriptor = os.open(output/f'{label}-stream-{generation}.jsonl',
                                                     os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                                with os.fdopen(descriptor, 'w') as stream:
                                    def fragment(value):
                                        stream.write(json.dumps(value)+'\n'); stream.flush()
                                    row = collect(runtime, on_fragment=fragment, **kwargs)
                                private_json(output/f'{label}-generation-{generation}.json', row)
                                generation += 1
                                return row
                            result = solve(bundle_directory, case['id'], arm, generate, output/label)
                            after = runtime.snapshot()['process']
                            result['native_cpu_seconds'] = cpu_total(after)-cpu_total(before) if after and before else None
                            result['client_cpu_seconds'] = time.process_time()-parent_cpu
                            result['verification_cpu_seconds'] = children_cpu()-child_cpu if after and before else None
                            report['cases'].append(result); save()
                            print(ORDER[index], label, result['outcome'], round(result['elapsed_seconds'], 2), flush=True)
                            if runtime.reason or any(attempt.get('generation', {}).get('settlement_error') for attempt in result['attempts']):
                                raise RuntimeError('Resource guard or cancellation settlement failed')
                    report['status'] = 'complete'
                finally:
                    report['shutdown'] = runtime.stop()
                    report['resources'] = runtime.summary(); save()
                    if runtime.reason:
                        report['status'] = 'failed'
                        raise RuntimeError(runtime.reason)
    except BaseException as error:
        report.update(status='interrupted' if isinstance(error, KeyboardInterrupt) else 'failed', error_type=type(error).__name__)
        raise
    finally:
        report['elapsed_seconds'] = time.monotonic()-began
        private_json(output/'result.json', report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--block', type=int, required=True)
    arguments = parser.parse_args()
    run_block(arguments.bundle, arguments.output, arguments.block)
