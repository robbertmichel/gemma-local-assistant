"""Fresh larger-output coding package; old proposal budgets remain spent."""

import json
from pathlib import Path
from benchmarks.coding_bundle_v2 import digest,private_json
from benchmarks.coding_eval_v2 import equal,evaluate
from benchmarks.role_bundle import ROOT
from benchmarks.role_code_bundle import SOURCES as CORE
from benchmarks.role_capacity_cases import cases,hidden
from tool_arguments import copy_object

SOURCES=(*CORE,'benchmarks/role_capacity_cases.py','benchmarks/role_capacity_bundle.py','benchmarks/role_capacity_worker.py')
POLICY=dict(version=1,task_seconds=600,attempt_limit=3,other_output_tokens=4096,dory_output_tokens=2048,
    tasks='Two fresh tasks, interval implementation and projection seeded repair. Not a retry/reset of the prior parser/dependency tasks.',
    qualification='Dory retains its qualified 4K/2K-output policy; other stacks use 4K output. Practical capacity supplement, not same-budget model causality.',
    feedback='Public checks only; hidden scoring after all generation. No production edits or external actions.')


def tasks():
    return [dict(c,hidden=hidden(c['id'])) for c in cases()]


def check(task,answer,section='public'):
    if section not in ('public','hidden'):raise ValueError('Unknown partition')
    return evaluate(answer,dict(function=task['function'],tests=task[section]))


def freeze(directory):
    directory=Path(directory);directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    rows=tasks();checks=[]
    for task in rows:
        public=check(task,task['reference']);held=check(task,task['reference'],'hidden')
        if public.get('passed') is not True or held.get('passed') is not True:
            raise ValueError('Actual sandbox reference failed')
        checks.append(dict(id=task['id'],public=public,hidden=held))
    private_json(directory/'cases.json',dict(tasks=rows));private_json(directory/'preflight.json',dict(checks=checks))
    private_json(directory/'manifest.json',dict(version=1,policy=POLICY,
        sources={n:digest(ROOT/n) for n in SOURCES},files={n:digest(directory/n) for n in ('cases.json','preflight.json')}))
    return load(directory)


def load(directory):
    directory=Path(directory)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:raise ValueError('Private real directory required')
    def read(name):
        p=directory/name
        if p.is_symlink() or p.stat().st_mode & 0o077 or p.stat().st_size>65536:raise ValueError('Invalid private artifact')
        return copy_object(p.read_text())
    m=read('manifest.json')
    if (set(m)!={'version','policy','sources','files'} or type(m['version']) is not int or m['version']!=1
            or not equal(m['policy'],POLICY) or set(m['sources'])!=set(SOURCES) or set(m['files'])!={'cases.json','preflight.json'}):
        raise ValueError('Invalid capacity manifest')
    if any(digest(ROOT/n)!=h for n,h in m['sources'].items()) or any(digest(directory/n)!=h for n,h in m['files'].items()):
        raise ValueError('Frozen capacity package changed')
    data=read('cases.json')
    if set(data)!={'tasks'} or not equal(data['tasks'],tasks()):raise ValueError('Capacity references changed')
    return dict(tasks=data['tasks'],manifest=m)
