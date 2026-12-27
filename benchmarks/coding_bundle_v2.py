"""Freeze and validate host-side version-two fixtures before any inference."""

import argparse
import hashlib
import inspect
import json
import os
from pathlib import Path
from uuid import uuid4

from benchmarks.coding_cases_v2 import fixtures
from benchmarks.coding_eval_v2 import evaluate
import importlib.util

# Load the fixed trusted fixture module without tests/__init__ and web-app setup.
_reference_path = Path(__file__).resolve().parents[1]/'tests/coding_v2_references.py'
_reference_spec = importlib.util.spec_from_file_location('coding_v2_references', _reference_path)
references = importlib.util.module_from_spec(_reference_spec)
_reference_spec.loader.exec_module(references)

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ('public.json', 'heldout.json', 'references.json', 'seeds.json', 'preflight.json')
SOURCES = ('benchmarks/coding_eval_v2.py', 'benchmarks/coding_cases_v2.py',
           'benchmarks/coding_bundle_v2.py', 'benchmarks/coding_trial_v2.py',
           'tests/coding_v2_references.py', 'benchmarks/coding_eval.py', 'tool_arguments.py')


def digest(path):
    checksum = hashlib.sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(1024*1024):
            checksum.update(chunk)
    return checksum.hexdigest()


def private_json(path, value):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())


def freeze(directory, checker=evaluate):
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    public, heldout = fixtures('withheld_'+uuid4().hex)
    sources = {case['id']: inspect.getsource(getattr(references, case['function'])) for case in public}
    seeds = dict(sources)
    seeds['config-v2'] = seeds['config-v2'].replace('values.copy() for section', 'values for section', 1)
    seeds['tools-v2'] = seeds['tools-v2'].replace('return [by_id[identifier] for identifier in ids]',
                                               'return [item.copy() for item in results]', 1)
    seeds['context-v2'] = seeds['context-v2'].replace('            break', '            continue', 1)
    for name, value in (('public.json', public), ('heldout.json', heldout),
                        ('references.json', sources), ('seeds.json', seeds)):
        private_json(directory/name, value)
    outcomes = []
    for case in public:
        identifier = case['id']
        outcomes.append({'id': identifier,
            'reference_public': checker(sources[identifier], case),
            'reference_heldout': checker(sources[identifier], dict(case, tests=heldout[identifier])),
            'seed_public': checker(seeds[identifier], case)})
    private_json(directory/'preflight.json', outcomes)
    passed = all(row['reference_public']['passed'] is True and row['reference_heldout']['passed'] is True
                 and row['seed_public']['status'] == 'complete' and row['seed_public']['passed'] is False
                 for row in outcomes)
    manifest = {'version': 2, 'status': 'frozen' if passed else 'preflight_failed',
                'preflight_checker': 'sandbox-v2' if checker is evaluate else 'test-double',
                'hashes': {name: digest(directory/name) for name in ARTIFACTS},
                'source_hashes': {name: digest(ROOT/name) for name in SOURCES}}
    private_json(directory/'manifest.json', manifest)
    if not passed:
        raise ValueError('Reference or seeded-defect preflight failed; preserve this bundle')
    return load(directory)


def load(directory):
    directory = Path(directory)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise ValueError('Bundle directory must be private and not a symlink')
    def read(name):
        import stat
        path = directory/name
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or not 0 < info.st_size <= 256*1024:
                raise ValueError('Invalid private bundle artifact')
            raw = stream.read(256*1024+1)
        if not 0 < len(raw) <= 256*1024:
            raise ValueError('Invalid artifact byte budget')
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError('Duplicate artifact key')
                result[key] = value
            return result
        def invalid_constant(value):
            raise ValueError('Non-finite artifact value')
        return (json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant),
                hashlib.sha256(raw).hexdigest())
    manifest, _ = read('manifest.json')
    if (type(manifest) is not dict or set(manifest) != {'version', 'status', 'preflight_checker', 'hashes', 'source_hashes'}
            or type(manifest['version']) is not int or manifest['version'] != 2
            or manifest['status'] != 'frozen' or manifest['preflight_checker'] not in ('sandbox-v2', 'test-double')
            or type(manifest['hashes']) is not dict
            or set(manifest['hashes']) != set(ARTIFACTS)
            or type(manifest['source_hashes']) is not dict or set(manifest['source_hashes']) != set(SOURCES)):
        raise ValueError('Invalid frozen-bundle manifest')
    data = {}
    for name in ARTIFACTS:
        value, fingerprint = read(name)
        if fingerprint != manifest['hashes'][name]:
            raise ValueError('Frozen fixture changed; create a new bundle')
        data[name.removesuffix('.json')] = value
    if any(digest(ROOT/name) != expected for name, expected in manifest['source_hashes'].items()):
        raise ValueError('Harness/reference revision changed; create a new bundle')
    return dict(data, manifest=manifest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze', type=Path, required=True)
    arguments = parser.parse_args()
    if not arguments.freeze.resolve().is_relative_to(ROOT/'.native-runtime'):
        parser.error('Use a fresh private directory under .native-runtime')
    bundle = freeze(arguments.freeze)
    print('Version 2 frozen: verified references, public failures and held-out hashes; no inference started.')
