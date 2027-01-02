"""Allowlisted results only; never archive raw attempts, logs or private settings."""
import copy
import json
import math
from pathlib import Path
import re
import zipfile

REASONS={None,'apple_silicon_required','memory_below_32_gib','hardware_query_failed',
    'fresh_checkout_required','toolchain_unavailable','disk_insufficient',
    'setup_failed','assets_unavailable','unowned_worker','trial_failed'}
CHECKS={'cleanup_confirmed','original_state_restored','private_settings_preserved',
        'owned_worker_only','stop_passed','recovery_passed','first_correct','final_correct'}
METRICS={'load_seconds','task_seconds','first_content_ms','cpu_core_seconds',
    'peak_rss_bytes','peak_charged_bytes','minimum_host_available_bytes',
    'host_swap_growth_bytes','peak_host_used_bytes','completion_tokens','reasoning_characters'}
TASKS={'strict-eur-v1','dependency-order-v1','two-file-ledger-v1'}
VARIANTS={'gemma26b-native','qwen4-splash'}
LIMITS={'no_physical_voice','no_energy_measurement','no_large_default_adoption',
        'qwen_hardware_unsupported','no_automatic_upload','background_uncontrolled',
        'source_setup_only','different_model_and_reasoning_policies'}
HASHES={'gemma_target','gemma_draft','gemma_projector','qwen_weight_1','qwen_weight_2',
        'qwen_draft','native_executable','splash_executable','ggml_archive',
        'source_manifest','fixture_manifest'}
SAFETY={'cleanup_confirmed','original_state_restored','private_settings_preserved'}


def fields(value,required,optional=()):
    if type(value) is not dict or not set(required)<=value.keys() or set(value)-set(required)-set(optional):
        raise ValueError('Missing or unknown result field')


def metrics(value):
    fields(value,(),METRICS)
    for key,number in value.items():
        if number is None:continue
        if type(number) not in (int,float) or not math.isfinite(number) or not 0<=number<=2**63:
            raise ValueError('Invalid numeric result metric')
        if key.endswith('_bytes') or key.endswith('_tokens') or key=='reasoning_characters':
            if type(number) is not int:raise ValueError('Exact integer count required')


def validate(value):
    fields(value,{'version','status','blocked_reason','hardware','variants','checks','hashes','limitations'})
    if type(value['version']) is not int or value['version']!=1:
        raise ValueError('Unknown result version')
    if value['status'] not in ('complete','blocked','failed') or value['blocked_reason'] not in REASONS:
        raise ValueError('Unknown result status/reason')
    if ((value['status']=='complete' and value['blocked_reason'] is not None)
            or value['status']=='blocked' and value['blocked_reason'] is None):
        raise ValueError('Result status and blocking reason disagree')
    hardware=value['hardware'];fields(hardware,{'architecture','chip','memory_bytes','cores','os_version'})
    if hardware['architecture'] not in ('arm64','x86_64','unknown'):
        raise ValueError('Unsupported exported architecture')
    if (type(hardware['chip']) is not str or hardware['chip']!='unknown' and
            not re.fullmatch(r'Apple M\d+(?: Pro| Max| Ultra)?',hardware['chip'])):
        raise ValueError('No arbitrary hardware names in exports')
    if type(hardware['os_version']) is not str or not re.fullmatch(r'(?:\d+(?:\.\d+){0,3}|unknown)',hardware['os_version']):
        raise ValueError('No arbitrary OS/path string in exports')
    for key in ('memory_bytes','cores'):
        if type(hardware[key]) is not int or not 0<=hardware[key]<=2**63:
            raise ValueError('Invalid hardware count')
    if type(value['checks']) is not dict or set(value['checks'])-CHECKS or any(type(v) is not bool for v in value['checks'].values()):
        raise ValueError('Invalid result checks')
    if type(value['hashes']) is not dict or set(value['hashes'])-HASHES or any(type(v) is not str or not re.fullmatch(r'[a-f0-9]{64}',v) for v in value['hashes'].values()):
        raise ValueError('No paths or arbitrary strings in exported hashes')
    if type(value['limitations']) is not list or any(type(v) is not str or v not in LIMITS for v in value['limitations']) or len(set(value['limitations']))!=len(value['limitations']):
        raise ValueError('Unknown/duplicate result limitation')
    variants=value['variants']
    if type(variants) is not list or len(variants)>8:raise ValueError('Bounded variant list required')
    seen=set()
    for row in variants:
        fields(row,{'name','repetition','status','thinking','context','metrics','tasks','checks'})
        if row['name'] not in VARIANTS or row['status'] not in ('passed','failed','unsupported','not_run') or row['thinking'] not in ('off','low'):
            raise ValueError('Unknown variant field')
        if type(row['repetition']) is not int or not 0<=row['repetition']<4 or type(row['context']) is not int or row['context']!=16384:
            raise ValueError('Unqualified variant dimensions')
        identity=(row['name'],row['repetition'])
        if identity in seen:raise ValueError('Duplicate variant result')
        seen.add(identity)
        metrics(row['metrics']);fields(row['checks'],(),CHECKS)
        if any(type(v) is not bool for v in row['checks'].values()):raise ValueError('Exact check booleans required')
        if type(row['tasks']) is not list or len(row['tasks'])>3:raise ValueError('Bounded task list required')
        task_ids=set()
        for task in row['tasks']:
            fields(task,{'id','first_correct','final_correct','proposals','metrics'})
            if task['id'] not in TASKS or any(type(task[k]) is not bool for k in ('first_correct','final_correct')):
                raise ValueError('Unknown task or check type')
            if type(task['proposals']) is not int or not 0<=task['proposals']<=3:raise ValueError('Repair limit exceeded')
            if (task['first_correct'] and not task['final_correct']
                    or task['final_correct'] and task['proposals']==0
                    or task['first_correct'] and task['proposals']!=1):
                raise ValueError('Correctness requires actual proposal evidence')
            if task['id'] in task_ids:raise ValueError('Duplicate task result')
            task_ids.add(task['id'])
            metrics(task['metrics'])
        if row['status']=='passed' and (not SAFETY|{'stop_passed','recovery_passed'}<=row['checks'].keys()
                or not all(row['checks'][k] for k in SAFETY|{'stop_passed','recovery_passed'})
                or task_ids!=TASKS or not all(t['final_correct'] for t in row['tasks'])):
            raise ValueError('Passed variant lacks complete safe evidence')
        if row['status']=='passed':
            required={'task_seconds','peak_rss_bytes','peak_charged_bytes',
                      'minimum_host_available_bytes','host_swap_growth_bytes'}
            if (not required<=row['metrics'].keys()
                    or any(row['metrics'][key] is None for key in required)
                    or row['metrics']['host_swap_growth_bytes']>256*1024**2):
                raise ValueError('Passed variant lacks guarded resource evidence')
    if value['status']=='complete' and (not SAFETY<=value['checks'].keys()
            or not all(value['checks'][k] for k in SAFETY)):
        raise ValueError('Completed trial lacks restoration evidence')
    if value['status']=='complete':
        expected={(name,rep) for name in VARIANTS for rep in (0,1)}
        if seen!=expected or any(row['status']=='not_run' for row in variants):
            raise ValueError('Completed trial requires all declared repetitions')
    if 'no_large_default_adoption' not in value['limitations']:
        raise ValueError('Untested hardware cannot enable a production default')
    return copy.deepcopy(value)


def export(path,value):
    import os
    result=validate(value);path=Path(path)
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(descriptor,'wb') as stream,zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('summary.json',json.dumps(result,indent=2,allow_nan=False)+'\n')
        archive.writestr('README.txt','Sanitised hardware test results. Transfer this ZIP manually. '
            'Raw attempts, logs and private settings remain on the tester computer. No production default is adopted. '
            'Peak RSS/charged are worker footprints; minimum_host_available_bytes is remaining host memory, '
            'peak_host_used_bytes is whole-host used memory. CPU seconds cover coding server work, not GPU work. '
            'Variant task_seconds includes loading/Stop controls; each task has its own coding time. '
            'Null counters are unavailable. A complete trial can contain failed variants.\n')
    return path
