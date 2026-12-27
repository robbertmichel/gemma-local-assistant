"""Isolated E4B CoreAI portability probe; never changes the selected model."""

import argparse
import importlib.metadata
import json
from pathlib import Path
import time

from benchmarks.coding_bundle_v2 import digest
from benchmarks.litert_qualification import (
    FIXTURE, infer, near_capacity, parallel_tools, voice_overlap,
)

MODEL = 'gemma-4-E4B-it_coreai_8k_vision.litertlm'
BYTES = 4008323792
SHA256 = '3862afc9a59a1e826a26548f4af3bf245a054be44bf59b27b6e1c68ec3c5e3e9'
PACKAGES = {
    'litert-lm-nightly': '0.22.0.dev20261225',
    'litert-lm-api-nightly': '0.22.0.dev20261225',
    'ai-edge-litert-sdk-apple-coreai-nightly': '2.6.0.dev20261225',
    'coreai-core': '1.0.0',
}


def verify(model):
    if model.name != MODEL or model.is_symlink() or model.stat().st_size != BYTES:
        raise ValueError('Pinned E4B file required')
    if digest(model) != SHA256:
        raise ValueError('Pinned E4B checksum differs')
    actual = {name: importlib.metadata.version(name) for name in PACKAGES}
    if actual != PACKAGES:
        raise ValueError('Pinned isolated runtime required')
    return actual


def run(model, output, cache, *, warm=False):
    import litert_lm as lm
    from benchmarks.litert_e2b import Memory
    if output.exists():
        raise ValueError('Preserve earlier trial')
    packages = verify(model)
    cache.mkdir(parents=True, exist_ok=True)
    report = dict(status='starting', model=MODEL, sha256=SHA256,
                  packages=packages, context=8192, thinking=False, mtp=True,
                  warm_cache_requested=warm, rows=[],
                  scope='Reused synthetic component probes, not a held-out release; '
                        'CPU excludes external ANE services. No energy or browser qualification.')
    def save():
        output.write_text(json.dumps(report, indent=2, default=str)+'\n')
    save()
    memory = Memory()
    began = time.perf_counter()
    try:
        with lm.Engine(str(model), backend=lm.Backend.NPU(), max_num_tokens=8192,
                       vision_backend=lm.Backend.GPU(), audio_backend=None,
                       cache_dir=str(cache.resolve()), enable_benchmark=True,
                       enable_speculative_decoding=True) as engine:
            report.update(status='running', ready_ms=(time.perf_counter()-began)*1000)
            save()
            cases = json.loads(FIXTURE.read_text())['cases']
            if warm:
                cases = [case for case in cases if not case.get('vision')
                         and not case.get('long_context') and not case.get('tool')]
                cases = cases * 2
            else:
                cases += parallel_tools()+[near_capacity(engine, 8192)]
            for index, case in enumerate(cases):
                try:
                    row = infer(lm, engine, case, long_rows=200)
                except Exception as error:
                    row = dict(id=case['id'], passed=False,
                               error_type=type(error).__name__, error=str(error))
                row['sequence'] = index
                report['rows'].append(row)
                save()
                print(case['id'], row['passed'], flush=True)
            cancel = dict(id='cancel', messages=[dict(role='user', content=
                          'Count from 1 to 500, one number per line.')])
            report['cancel'] = infer(lm, engine, cancel, cancel_first=True)
            ready = dict(id='recovery', expected_text='READY', messages=[dict(
                         role='user', content='Reply with only READY.')])
            report['recovery'] = infer(lm, engine, ready)
            save()
            if not warm:
                report['voice'] = voice_overlap(lm, engine, 200)
                save()
        report['status'] = 'complete'
    except BaseException as error:
        report.update(status='failed', error_type=type(error).__name__, error=str(error))
        raise
    finally:
        report['memory'] = memory.finish()
        report['elapsed_seconds'] = time.perf_counter()-began
        save()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--warm', action='store_true')
    args = parser.parse_args()
    run(args.model, args.output, args.cache, warm=args.warm)
