"""Freeze a text phase before inference; reject changed fixtures or sources."""

import json
from pathlib import Path

from benchmarks.coding_bundle_v2 import digest, private_json
from benchmarks.role_cases import assess, fixtures
from benchmarks.coding_eval_v2 import equal
from tool_arguments import copy_object

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('benchmarks/role-comparison-plan.json', 'benchmarks/role_cases.py',
           'benchmarks/role_probe.py', 'benchmarks/role_runtime.py',
           'benchmarks/role_worker.py', 'benchmarks/role_bundle.py', 'tool_arguments.py',
           'benchmarks/coding_eval_v2.py', 'benchmarks/quality-release-gates.json',
           'local_gemma.py', 'model_profiles.py', 'model_transport.py',
           'benchmarks/inference_runtime.py', 'benchmarks/dory_coding_trial.py',
           'benchmarks/dory_precision_probe.py', 'benchmarks/coding_comparison_v2.py',
           'benchmarks/litert_app_runtime.py', 'inference_backends/routing.py',
           'inference_backends/selection.py')


def freeze(directory, seed):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    cases = fixtures(seed)
    references = [assess(case, json.dumps(case['expected_json'])) for case in cases]
    if len(cases) != 30 or not all(row['correct'] and row['format_valid'] for row in references):
        raise ValueError('Reference preflight failed')
    private_json(directory/'cases.json', {'cases': cases})
    private_json(directory/'preflight.json', {'reference_checks': references})
    private_json(directory/'manifest.json', dict(version=1, phase='text', seed=seed,
        files={name: digest(directory/name) for name in ('cases.json', 'preflight.json')},
        sources={name: digest(ROOT/name) for name in SOURCES},
        normalization='Raw JSON syntax and exact recursive types/values; no repairs or fences removed.',
        feedback='No reference answers or correctness feedback sent to models.'))
    return load(directory)


def load(directory):
    directory = Path(directory)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise ValueError('Use a private real bundle directory')
    def read(name):
        path = directory/name
        if path.is_symlink() or path.stat().st_mode & 0o077 or path.stat().st_size > 65536:
            raise ValueError('Invalid private bundle artifact')
        return copy_object(path.read_text())
    manifest = read('manifest.json')
    if set(manifest) != {'version', 'phase', 'seed', 'files', 'sources', 'normalization', 'feedback'} \
            or manifest.get('version') != 1 or type(manifest.get('version')) is not int \
            or manifest.get('phase') != 'text' or set(manifest.get('files', {})) != {'cases.json', 'preflight.json'} \
            or set(manifest.get('sources', {})) != set(SOURCES):
        raise ValueError('Invalid text bundle manifest')
    if any(digest(ROOT/name) != checksum for name, checksum in manifest['sources'].items()) \
            or any(digest(directory/name) != checksum for name, checksum in manifest['files'].items()):
        raise ValueError('Frozen text phase changed; do not inherit results')
    data = read('cases.json')
    if set(data) != {'cases'}:
        raise ValueError('Unknown text artifact fields')
    cases = data['cases']
    if not equal(cases, fixtures(manifest['seed'])):
        raise ValueError('Fixture/reference generation mismatch')
    return dict(cases=cases, manifest=manifest)
