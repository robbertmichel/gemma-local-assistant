"""Preregister fresh, counterbalanced raw/schema pairs without changing prior scores."""

import json
from pathlib import Path

from benchmarks.coding_bundle_v2 import digest, private_json
from benchmarks.coding_eval_v2 import equal
from benchmarks.role_bundle import ROOT, SOURCES as CORE
from benchmarks.role_cases import assess
from benchmarks.role_schema_cases import fixtures
from benchmarks.role_sdk_payload import payload
from inference_backends.litert_constraints import validate_result, schema
from tool_arguments import copy_object

SOURCES = (*CORE, 'benchmarks/role_schema_cases.py', 'benchmarks/role_schema_bundle.py',
           'benchmarks/role_sdk_payload.py', 'benchmarks/role_sdk_runtime.py',
           'inference_backends/litert_requests.py', 'inference_backends/litert_protocol.py',
           'inference_backends/litert_constraints.py')


def freeze(directory, seed):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    cases = fixtures(seed)
    checks = []
    for case in cases:
        answer = json.dumps(case['expected_json'], allow_nan=False)
        score = assess(case, answer)
        payload(case, 'configured-model', 'none', 1024)
        if case['arm'] == 'schema':
            validate_result(answer, schema(case['response_format']))
        checks.append(dict(id=case['id'], reference_correct=score['correct'], sdk_request_valid=True))
    if len(cases) != 60 or not all(row['reference_correct'] for row in checks):
        raise ValueError('Paired reference/API preflight failed')
    import os
    fd = os.open(directory/'cases.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump({'cases': cases}, stream, separators=(',', ':'), allow_nan=False)
        stream.write('\n')
    private_json(directory/'preflight.json', {'checks': checks})
    private_json(directory/'manifest.json', dict(version=1, phase='raw_schema_pairs', seed=seed,
        files={name: digest(directory/name) for name in ('cases.json', 'preflight.json')},
        sources={name: digest(ROOT/name) for name in SOURCES},
        policy='30 fresh paired inputs; alternating raw/schema order; no feedback; no answer constants/enums; explicit connection identifiers.'))
    return load(directory)


def load(directory):
    directory = Path(directory)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise ValueError('Private real directory required')
    def read(name):
        path = directory/name
        if path.is_symlink() or path.stat().st_mode & 0o077 or path.stat().st_size > 128*1024:
            raise ValueError('Invalid private schema artifact')
        raw = path.read_text()
        # Reuse the duplicate/nonfinite checker; the paired artifact is below its 64 KiB limit.
        return copy_object(raw)
    m = read('manifest.json')
    if set(m) != {'version','phase','seed','files','sources','policy'} \
            or type(m['version']) is not int or m['version'] != 1 or m['phase'] != 'raw_schema_pairs' \
            or set(m['sources']) != set(SOURCES) or set(m['files']) != {'cases.json','preflight.json'}:
        raise ValueError('Invalid paired manifest')
    if any(digest(ROOT/name) != value for name, value in m['sources'].items()) \
            or any(digest(directory/name) != value for name, value in m['files'].items()):
        raise ValueError('Frozen schema comparison changed')
    data = read('cases.json')
    if set(data) != {'cases'} or not equal(data['cases'], fixtures(m['seed'])):
        raise ValueError('Paired references changed')
    return dict(cases=data['cases'], manifest=m)
