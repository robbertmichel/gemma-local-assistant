"""One guarded coding task: Dory precision/cache or the M5 LiteRT work stack."""

import argparse
from contextlib import contextmanager
import dataclasses
import json
from pathlib import Path
import time
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.coding_bundle_v2 import ROOT, load, private_json
from benchmarks.coding_eval import SAFE, METHODS
from benchmarks.coding_comparison_v2 import coding_configured, SDK_OPTIONS
from benchmarks.coding_generation_v2 import collect, SAMPLING
from benchmarks.coding_trial_v2 import solve, complete
from benchmarks.dory_precision_probe import configuration
from benchmarks.inference_runtime import Runtime
from benchmarks.litert_app_runtime import ASSET
from model_integrity import model_sha256

VARIANTS = ('q5-last_loop', 'bf16-last_loop', 'q5-per_loop', 'bf16-per_loop', 'litert')
SANDBOX_POLICY = (
    'Return only the requested Python function, optionally in one Python code fence. '
    'No imports, classes, external state or I/O. Nested named helper functions are allowed. '
    'This restricted sandbox allows only these built-in calls: '+', '.join(SAFE)+'. '
    'Only these attribute methods are allowed: '+', '.join(sorted(METHODS))+'. '
    'Do not use other built-ins, including repr, even in exception messages.\n\n')


@contextmanager
def configured(variant):
    if type(variant) is not str or variant not in VARIANTS:
        raise ValueError('Choose an explicit coding stack')
    if variant == 'litert':
        provenance = json.loads((ROOT/'benchmarks/litert-provenance.json').read_text())
        row = next(item for item in provenance['larger_models'] if item['file'] == ASSET.name)
        with coding_configured('litert'):
            yield dict(asset=ASSET, sha256=row['sha256'], bytes=row['bytes'],
                       context=16384, sdk_options=SDK_OPTIONS.copy(), loops=None, cache=None)
        return
    precision, cache = variant.split('-', 1)
    asset, checksum, size, command = configuration(precision, cache)
    profile = dataclasses.replace(gemma.PROFILE, directory=asset.parent, files=(asset.name,),
                                  draft=None, projector=None, context=4096)
    def launch(*, vision=False):
        if vision:
            raise ValueError('Coding trial is text only')
        return command.copy()
    with patch.multiple(gemma, PROFILE=profile, TARGET=asset, DRAFT=None, MMPROJ=None,
                        _server_command=launch):
        yield dict(asset=asset, sha256=checksum, bytes=size, context=4096,
                   sdk_options=None, loops=4, cache=cache)


def run(variant, bundle_directory, identifier, arm, output):
    from inference_backends.routing import resident
    output = Path(output)
    if output.exists():
        raise ValueError('Preserve previous coding evidence')
    bundle = load(bundle_directory)
    if (type(variant) is not str or variant not in VARIANTS
            or type(identifier) is not str or identifier not in {case['id'] for case in bundle['public']}
            or type(arm) is not str or arm not in ('implementation', 'seeded_repair')
            or bundle['manifest']['preflight_checker'] != 'sandbox-v2'):
        raise ValueError('Use a frozen sandbox task and explicit arm/stack')
    if resident(gemma) is not None or gemma._healthy():
        raise RuntimeError('Exclusive controller must release the original worker')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    record = dict(status='failed', variant=variant, identifier=identifier, arm=arm,
                  thinking=False, sampling=SAMPLING.copy(), response_seconds=600,
                  task_budget_seconds=600, max_tokens=6144, attempts=3,
                  prompt_byte_cap=10000, output_character_cap=12000,
                  sandbox_policy=SANDBOX_POLICY)
    began = time.monotonic()
    try:
        with configured(variant) as metadata:
            asset = metadata['asset']
            if asset.stat().st_size != metadata['bytes'] or model_sha256(asset) != metadata['sha256']:
                raise ValueError('Pinned coding asset changed')
            record.update({**metadata, 'asset': asset.name})
            record['runtime_command'] = gemma._server_command(vision=False)
            with Runtime(http_timeout=30, deadline_seconds=730) as runtime:
                try:
                    record['load'] = runtime.start()
                    record['ready'] = collect(runtime, prompt='Reply with only READY.',
                                              response_seconds=60, max_tokens=32)
                    if not complete(record['ready']) or record['ready']['answer'].strip() != 'READY':
                        raise RuntimeError('Readiness control failed')
                    generation = 0
                    def generate(**kwargs):
                        nonlocal generation
                        kwargs['prompt'] = SANDBOX_POLICY+kwargs['prompt']
                        path = output/f'generation-{generation}.jsonl'
                        with path.open('x') as stream:
                            def fragment(value):
                                stream.write(json.dumps(value)+'\n'); stream.flush()
                            row = collect(runtime, on_fragment=fragment, **kwargs)
                        private_json(output/f'generation-{generation}.json', row)
                        generation += 1
                        return row
                    record['coding'] = solve(bundle_directory, identifier, arm, generate,
                        output/'task', budget=600, response_seconds=600, max_tokens=6144)
                    if runtime.reason or any(attempt.get('generation', {}).get('settlement_error')
                                             for attempt in record['coding']['attempts']):
                        raise RuntimeError('Guard or cancellation settlement failed')
                    record['status'] = 'complete'
                finally:
                    record['shutdown'] = runtime.stop()
                    record['resources'] = runtime.summary()
                    if runtime.reason:
                        raise RuntimeError(runtime.reason)
    except BaseException as error:
        record.update(status='failed', error_type=type(error).__name__, error=str(error)[:250])
        raise
    finally:
        record['elapsed_seconds'] = time.monotonic()-began
        private_json(output/'result.json', record)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variant', choices=VARIANTS, required=True)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--identifier', required=True)
    parser.add_argument('--arm', choices=('implementation', 'seeded_repair'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to(ROOT/'.native-runtime'):
        parser.error('Use a fresh private output under .native-runtime')
    run(args.variant, args.bundle, args.identifier, args.arm, args.output)
