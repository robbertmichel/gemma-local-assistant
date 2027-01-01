"""Unified INI settings for explicit, locally qualified Qwen proposal jobs."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEYS = {'enabled', 'package', 'cache', 'data', 'model', 'revision', 'draft',
        'draft_revision', 'context', 'metal_bytes', 'response_seconds', 'output_tokens', 'reasoning_effort'}


def pinned():
    manifest = json.loads((ROOT/'benchmarks/splash-provenance.json').read_text())
    return next(row for row in manifest['models'] if row['name'] == 'qwen4-35b-a3b')


def validate(config):
    row = config['programmer']
    if set(row) != KEYS:
        raise ValueError('Unknown or missing programmer setting')
    enabled = config.getboolean('programmer', 'enabled')
    if row['reasoning_effort'] not in ('none', 'low'):
        raise ValueError('Programmer reasoning_effort must be none or low')
    for key, low, high in [('context', 16384, 16384), ('metal_bytes', 9*1024**3, 9*1024**3),
                            ('response_seconds', 1, 600), ('output_tokens', 32, 4096)]:
        if not low <= config.getint('programmer', key) <= high:
            raise ValueError('Unqualified programmer '+key)
    for key in ('package', 'cache', 'data'):
        if not row[key].strip() or any(c in row[key] for c in '\0\n\r'):
            raise ValueError('Invalid programmer path')
    model = pinned()
    expected = dict(model=model['weights']['repository']+':UD-Q4_K_M',
                    revision=model['weights']['revision'], draft=model['draft']['repository'],
                    draft_revision=model['draft']['revision'])
    if any(row[key] != value for key, value in expected.items()):
        raise ValueError('Programmer model pins differ from qualification')
    if enabled and (config['installation']['profile'] != 'medium'
                    or config['hardware']['architecture'] != 'arm64'
                    or config['hardware']['cpu'] != 'Apple M5'
                    or config.getint('hardware', 'memory_bytes') != 24*1024**3
                    or config.getboolean('chat', 'cpu_only')):
        raise ValueError('Qwen jobs require qualified M5/24 GiB Medium; Large qualification is pending')


def settings(config=None):
    from gemma_config import load, config_path, resolve_path
    if config is None:
        load.cache_clear()
        config = load(config_path())
    validate(config)
    if not config.getboolean('programmer', 'enabled'):
        raise ValueError('Qwen programmer is disabled on this computer')
    row = dict(config['programmer'])
    for key in ('package', 'cache', 'data'):
        row[key] = resolve_path(row[key])
    for key in ('context', 'metal_bytes', 'response_seconds', 'output_tokens'):
        row[key] = int(row[key])
    for path in (row['package']/'python/bin/python3', row['package']/'install/launcher.py',
                 row['package']/'engine/splash'):
        if not path.is_file():
            raise ValueError('Prepared Splash package missing; no model was switched')
    for source in (pinned()['weights'], pinned()['draft']):
        snapshot = row['cache']/'hub'/('models--'+source['repository'].replace('/', '--'))/'snapshots'/source['revision']
        for file in source['files']:
            path = snapshot/file['file']
            if not path.is_file() or path.stat().st_size != file['bytes']:
                raise ValueError('Pinned Qwen asset missing or wrong size; no download attempted')
    return row
