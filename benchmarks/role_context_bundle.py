"""Freeze context probes and declared admission/Stop policy."""

import json
from pathlib import Path
from benchmarks.coding_bundle_v2 import digest,private_json
from benchmarks.coding_eval_v2 import equal
from benchmarks.role_bundle import ROOT
from benchmarks.role_schema_bundle import SOURCES as CORE
from benchmarks.role_tool_cases import structured
from benchmarks.role_context_cases import cases
from tool_arguments import copy_object

SOURCES=(*CORE,'benchmarks/role_tool_cases.py','benchmarks/role_context_cases.py',
         'benchmarks/role_context_bundle.py','benchmarks/role_context_worker.py')
POLICY=dict(version=1,request_seconds=180,output_tokens=512,attempts=1,
    preflight='Exact concatenated source-text tokens plus 512 reserved template tokens and 512 output tokens; conservative bound, not exact rendered-template count. Never trim; skip sizes beyond installed context.',
    repeats='Two identical requests consecutively for each admitted source; usage/cache/latency retained, no correctness feedback.',
    stop='Three planned active-generation disconnects, 15-second settlement criterion; preserve any failure, observe at most 60 extra seconds for safe idle, then recovery. Not an app-button/physical-voice pass.',
    parser='One whole-response json/plain fence permitted then strict JSON/types; no external actions.')


def freeze(directory):
    directory=Path(directory);directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    rows=cases()
    assert len(rows)==3 and all(equal(structured(json.dumps(r['expected_json'])),r['expected_json']) for r in rows)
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
        if p.is_symlink() or p.stat().st_mode & 0o077 or p.stat().st_size>160000:
            raise ValueError('Invalid private artifact')
        # The long fixture exceeds the generic tool-argument limit, so validate
        # duplicate/nonfinite JSON here without relaxing production tool parsing.
        def pairs(items):
            value={}
            for k,v in items:
                if k in value:raise ValueError('Duplicate key')
                value[k]=v
            return value
        return json.loads(p.read_text(),object_pairs_hook=pairs,
            parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
    m=read('manifest.json')
    if (set(m)!={'version','policy','sources','files'} or type(m['version']) is not int or m['version']!=1
            or not equal(m['policy'],POLICY) or set(m['sources'])!=set(SOURCES) or set(m['files'])!={'cases.json'}):
        raise ValueError('Invalid context manifest')
    if any(digest(ROOT/n)!=h for n,h in m['sources'].items()) or digest(directory/'cases.json')!=m['files']['cases.json']:
        raise ValueError('Frozen context phase changed')
    data=read('cases.json')
    if set(data)!={'cases'} or not equal(data['cases'],cases()):raise ValueError('Context references changed')
    return dict(cases=data['cases'],manifest=m)
