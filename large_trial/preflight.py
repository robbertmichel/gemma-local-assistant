"""Read-only hardware admission, safe blocked receipts and isolated entry state."""
import json
import os
from pathlib import Path
import subprocess

from large_trial.core import ROOT,admission,facts,sha256
from large_trial.results import export


def workers_present():
    raw=subprocess.check_output(['/bin/ps','-ax','-o','comm='],text=True,timeout=10)
    return any(Path(line.strip()).name in {'llama-server','splash'} for line in raw.splitlines())


def result(hardware,reason):
    return dict(version=1,status='blocked',blocked_reason=reason,
        hardware={key:value for key,value in hardware.items() if key!='system'},
        variants=[],checks={},hashes={},limitations=['no_large_default_adoption',
            'no_automatic_upload','no_physical_voice','no_energy_measurement'])


def inspect(*,output=None):
    hardware=facts();reason=admission(hardware)
    print(json.dumps(dict(hardware=hardware,eligible=reason is None,blocked_reason=reason),indent=2))
    if output is not None:
        if reason is None:raise ValueError('Eligible preflight is not a completed model trial')
        export(output,result(hardware,reason))
    return reason


def prepare_run():
    hardware=facts();reason=admission(hardware)
    if reason is not None:raise ValueError(reason)
    # Bind local config before importing any runtime module. Never inherit another INI.
    expected=ROOT/'gemma.ini'
    marker=ROOT/'.native-runtime/large-test-owned.json'
    if not expected.is_file() or expected.is_symlink() or not marker.is_file() or marker.is_symlink():
        raise ValueError('fresh_checkout_required')
    owned=json.loads(marker.read_text())
    if owned!=dict(version=1,large_test_only=True,config_sha256=sha256(expected),
                   pins_sha256=sha256(ROOT/'benchmarks/large-provenance.json')):
        raise ValueError('fresh_checkout_required')
    if workers_present():raise ValueError('unowned_worker')
    os.environ['GEMMA_CONFIG']=str(expected)
    return hardware


def verify_models(profile):
    from large_trial.core import pins
    spec=pins()['gemma'];names={'gemma-4-26B-A4B-it-UD-Q4_K_M.gguf':'gemma_target',
        'mmproj-BF16.gguf':'gemma_projector','mtp-gemma-4-26B-A4B-it.gguf':'gemma_draft'}
    if set(profile.files)!=set(names) or profile.context!=16384:
        raise ValueError('Prepared Large profile differs from pinned trial')
    hashes={}
    for row in spec['files']:
        path=profile.directory/row['file']
        if not path.is_file() or path.stat().st_size!=row['bytes'] or sha256(path)!=row['sha256']:
            raise ValueError('Pinned Gemma asset changed')
        hashes[names[row['file']]]=row['sha256']
    return hashes
