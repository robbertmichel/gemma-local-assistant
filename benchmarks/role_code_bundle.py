"""Fresh coding package: public feedback is separate from hidden references."""

import json
from pathlib import Path
from benchmarks.coding_bundle_v2 import digest, private_json
from benchmarks.coding_eval_v2 import equal, evaluate
from benchmarks.role_bundle import ROOT
from benchmarks.role_schema_bundle import SOURCES as CORE
from benchmarks.role_code_cases import fixtures, hidden
from benchmarks.repo_case import fixture, hidden_tests
from benchmarks.repo_eval import evaluate as repo_evaluate
from tool_arguments import copy_object

SOURCES = (*CORE, 'benchmarks/role_code_cases.py','benchmarks/repo_case.py',
           'benchmarks/repo_eval.py','benchmarks/role_code_bundle.py',
           'benchmarks/role_code_worker.py')


def cases():
    tasks=[]
    for case in fixtures():
        tasks.append(dict(id=case['id'],kind='function',arm='implementation',
            contract=case['contract'],function=case['function'],public=case['public'],
            hidden=hidden(case['id']),reference=case['reference']))
    case=fixture()
    tasks.append(dict(id=case['id'],kind='repository',arm='seeded_repair',
        contract=case['contract'],public=case['public'],hidden=hidden_tests(),
        seed_files=case['seed_files'],reference=json.dumps({'files':case['reference_files']})))
    return tasks


def check(task, answer, section='public'):
    if section not in ('public','hidden'):
        raise ValueError('Unknown test partition')
    if task['kind']=='repository':
        return repo_evaluate(answer,task[section])
    return evaluate(answer,dict(function=task['function'],tests=task[section]))


def freeze(directory):
    directory=Path(directory); directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    tasks=cases();controls=[]
    for task in tasks:
        result=check(task,task['reference'],'public');held=check(task,task['reference'],'hidden')
        if result.get('passed') is not True or held.get('passed') is not True:
            raise ValueError('Coding reference did not pass actual sandbox')
        controls.append(dict(id=task['id'],public=result,hidden=held))
    private_json(directory/'cases.json',dict(tasks=tasks))
    private_json(directory/'preflight.json',dict(controls=controls))
    private_json(directory/'manifest.json',dict(version=1,
        sources={name:digest(ROOT/name) for name in SOURCES},
        files={name:digest(directory/name) for name in ('cases.json','preflight.json')},
        policy=dict(task_seconds=600,output_tokens=2048,attempt_limit=3,
            feedback='Public checks only; hidden scoring after all generation',
            order='Same three fresh tasks per stack; one worker; no code applied to production')))
    return load(directory)


def load(directory):
    directory=Path(directory)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise ValueError('Private real directory required')
    def read(name):
        p=directory/name
        if p.is_symlink() or p.stat().st_mode & 0o077 or p.stat().st_size>65536:
            raise ValueError('Private bounded artifact required')
        return copy_object(p.read_text())
    m=read('manifest.json')
    if set(m)!={'version','sources','files','policy'} or type(m['version']) is not int or m['version']!=1:
        raise ValueError('Invalid coding manifest')
    if set(m['sources'])!=set(SOURCES) or set(m['files'])!={'cases.json','preflight.json'}:
        raise ValueError('Incomplete frozen inventory')
    if any(digest(ROOT/n)!=h for n,h in m['sources'].items()) or any(digest(directory/n)!=h for n,h in m['files'].items()):
        raise ValueError('Frozen coding package changed')
    data=read('cases.json')
    if set(data)!={'tasks'} or not equal(data['tasks'],cases()):
        raise ValueError('Coding references changed')
    return dict(tasks=data['tasks'],manifest=m)
