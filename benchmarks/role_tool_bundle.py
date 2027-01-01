"""Freeze real tool/history and natural-prose probes before generation."""

from pathlib import Path
from benchmarks.coding_bundle_v2 import digest, private_json
from benchmarks.coding_eval_v2 import equal
from benchmarks.role_bundle import ROOT
from benchmarks.role_schema_bundle import SOURCES as CORE
from benchmarks.role_tool_cases import fixtures, structured
from benchmarks.role_prose_cases import fixtures as prose
from benchmarks.role_sdk_payload import payload
from tool_arguments import copy_object

SOURCES=(*CORE,'benchmarks/role_tool_cases.py','benchmarks/role_prose_cases.py',
         'benchmarks/role_tool_bundle.py','benchmarks/role_tool_worker.py')
POLICY=dict(version=1,request_seconds=120,output_tokens=1024,attempts=1,
    actions='Only synthetic in-memory read_record stub; no external action or filesystem reads.',
    final_parser='One whole-response json/plain fence permitted, then strict duplicate/nonfinite/types validation. Separate from prior raw JSON scores.',
    history='Preserve real streamed tool IDs and append actual stub result; no fabricated successful lookup.',
    prose='Eight fixed prompts, two explicit criteria each; host semantic review after generation, not independent human qualification.')


def cases():
    return fixtures()+prose()


def freeze(directory):
    directory=Path(directory);directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    rows=cases()
    for case in rows:
        body={k:case[k] for k in ('id','messages','tools') if k in case}
        payload(body,'configured-model','none',1024)
        if 'expected_json' in case:
            import json
            assert equal(structured(json.dumps(case['expected_json'])),case['expected_json'])
    private_json(directory/'cases.json',dict(cases=rows))
    private_json(directory/'manifest.json',dict(version=1,policy=POLICY,
        sources={n:digest(ROOT/n) for n in SOURCES},files={'cases.json':digest(directory/'cases.json')}))
    return load(directory)


def load(directory):
    directory=Path(directory)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise ValueError('Private real directory required')
    def read(name):
        p=directory/name
        if p.is_symlink() or p.stat().st_mode & 0o077 or p.stat().st_size>65536:
            raise ValueError('Invalid private artifact')
        return copy_object(p.read_text())
    m=read('manifest.json')
    if (set(m)!={'version','policy','sources','files'} or type(m['version']) is not int or m['version']!=1
            or not equal(m['policy'],POLICY) or set(m['sources'])!=set(SOURCES) or set(m['files'])!={'cases.json'}):
        raise ValueError('Invalid tool/prose manifest')
    if any(digest(ROOT/n)!=h for n,h in m['sources'].items()) or digest(directory/'cases.json')!=m['files']['cases.json']:
        raise ValueError('Frozen tool/prose phase changed')
    data=read('cases.json')
    if set(data)!={'cases'} or not equal(data['cases'],cases()):
        raise ValueError('Fixture/reference changed')
    return dict(cases=data['cases'],manifest=m)
