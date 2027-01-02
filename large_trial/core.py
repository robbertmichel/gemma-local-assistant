"""Standard-library preflight and immutable asset identities for Large trials."""
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
GIB=1024**3


def sha256(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as stream:
        if platform.system()=='Darwin':
            import fcntl
            fcntl.fcntl(stream.fileno(),48,1)  # Do not cache another model's pages.
        while chunk:=stream.read(8*1024**2):value.update(chunk)
    return value.hexdigest()


def facts():
    def sysctl(key):
        try:
            return subprocess.check_output(['/usr/sbin/sysctl','-n',key],text=True,
                stderr=subprocess.DEVNULL,timeout=5).strip()
        except (OSError,subprocess.SubprocessError):return ''
    memory=sysctl('hw.memsize') if platform.system()=='Darwin' else ''
    cpu=sysctl('machdep.cpu.brand_string') if memory else ''
    return dict(system=platform.system(),architecture=platform.machine(),
        chip=cpu if re.fullmatch(r'Apple M\d+(?: Pro| Max| Ultra)?',cpu) else 'unknown',
        memory_bytes=int(memory) if memory.isdecimal() else 0,
        cores=__import__('os').cpu_count() or 0,os_version=platform.mac_ver()[0] or 'unknown')


def admission(hardware):
    expected={'system','architecture','chip','memory_bytes','cores','os_version'}
    if type(hardware) is not dict or set(hardware)!=expected:
        raise ValueError('Missing or unknown hardware fact')
    for key in ('memory_bytes','cores'):
        if type(hardware[key]) is not int or hardware[key]<0:
            raise ValueError('Exact nonnegative hardware counters required')
    if any(type(hardware[key]) is not str for key in expected-{'memory_bytes','cores'}):
        raise ValueError('Exact hardware strings required')
    if hardware['system']!='Darwin' or hardware['architecture']!='arm64':
        return 'apple_silicon_required'
    if hardware['memory_bytes']<32*GIB:return 'memory_below_32_gib'
    if hardware['chip']=='unknown' or not hardware['cores']:return 'hardware_query_failed'
    return None


def pins():
    value=json.loads((ROOT/'benchmarks/large-provenance.json').read_text())
    selected=json.loads((ROOT/'benchmarks/splash-provenance.json').read_text())
    qwen=next(row for row in selected['models'] if row['name']=='qwen4-35b-a3b')
    if value.get('version')!=1 or type(value['version']) is not int:
        raise ValueError('Unknown Large pin version')
    for group in (value['gemma'],qwen['weights'],qwen['draft']):
        if not re.fullmatch(r'[0-9a-f]{40}',group['revision']):
            raise ValueError('Model revision must be immutable')
        names=[]
        for item in group['files']:
            if type(item) is not dict or set(item)!={'file','bytes','sha256'}:
                raise ValueError('Unknown or missing asset field')
            name=item['file']
            if type(name) is not str:raise ValueError('Exact asset filename required')
            path=Path(name)
            if (not name or path.is_absolute() or '..' in path.parts or '\\' in name
                    or type(item['bytes']) is not int or item['bytes']<=0
                    or type(item['sha256']) is not str
                    or not re.fullmatch(r'[0-9a-f]{64}',item['sha256'])):
                raise ValueError('Invalid pinned asset')
            names.append(name)
        if not names or len(set(names))!=len(names):raise ValueError('Duplicate/empty assets')
    return dict(value,qwen=qwen)


def storage_plan(hardware,available_bytes,*,qwen_supported):
    admission(hardware)
    if type(qwen_supported) is not bool or type(available_bytes) is not int or available_bytes<0:
        raise ValueError('Exact free-disk count required')
    data=pins();groups=[data['gemma']]
    # Device-family support is checked before any Qwen download; RAM is not enough.
    gemma_bytes=sum(r['bytes'] for group in groups for r in group['files'])
    qwen_bytes=sum(r['bytes'] for group in (data['qwen']['weights'],data['qwen']['draft']) for r in group['files'])
    return dict(gemma_download_bytes=gemma_bytes,qwen_download_bytes=qwen_bytes if qwen_supported else 0,
        disk_free_bytes=available_bytes,minimum_download_bytes=gemma_bytes+(qwen_bytes if qwen_supported else 0),
        note='Download sizes exclude build/venv/repacking overhead. Installer rechecks actual disk; no RAM reserve is inferred.')


def splash_supported(hardware,family):
    admission(hardware)
    if type(family) is not int or family<0:raise ValueError('Exact GPU family required')
    version=hardware['os_version'].split('.')
    if not all(part.isdecimal() for part in version):return False
    numbers=tuple(map(int,version))+ (0,0)
    return family>=pins()['splash_source']['minimum_gpu_family'] and numbers[:2]>=(26,4)
