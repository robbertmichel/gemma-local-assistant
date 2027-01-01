"""One owned coding phase; public-only repairs, hidden scoring deferred."""

import argparse
import json
from pathlib import Path
import signal
import time
from benchmarks import role_probe
from benchmarks.coding_bundle_v2 import private_json
from benchmarks.role_code_bundle import check, load
from benchmarks.role_runtime import running
from benchmarks.splash_worker import cpu_tree


def format_for(task):
    if task['kind']!='repository':
        return {}
    return dict(response_format=dict(type='json_schema',json_schema=dict(name='project_files',strict=True,
        schema=dict(type='object',additionalProperties=False,required=['files'],properties=dict(files=dict(
            type='object',additionalProperties=False,required=['ledger.py','report.py'],
            properties={name:dict(type='string') for name in ('ledger.py','report.py')}))))))


def solve(task, generate, output, clock=time.monotonic):
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    contract=task['contract']+'\nPublic tests:\n'+json.dumps(task['public'],ensure_ascii=False)
    if task['kind']=='repository':
        contract+='\nDefective starting files:\n'+json.dumps(task['seed_files'])
    messages=[dict(role='user',content=contract)]
    began=clock();deadline=began+600
    record=dict(id=task['id'],kind=task['kind'],arm=task['arm'],attempts=[],
                hidden=dict(status='unscored'),budget_seconds=600,attempt_limit=3)
    for number in range(3):
        remaining=int(deadline-clock())
        if remaining<1:
            record['stop_reason']='task_deadline';break
        request=dict(id=task['id'],messages=messages,**format_for(task))
        row=generate(request,seconds=min(600,remaining),tokens=2048)
        private_json(output/f'proposal-{number+1}.json',row)
        complete=role_probe.completed(row)
        result=check(task,row['answer']) if complete else dict(passed=False,status='incomplete_response')
        record['attempts'].append(dict(proposal=number+1,complete=complete,public=result,
                                      wall_seconds=row['wall_seconds'],cpu_core_seconds=row.get('server_tree_cpu_seconds')))
        private_json(output/f'attempt-{number+1}.json',record['attempts'][-1])
        if result.get('passed') is True:
            record.update(public_pass=True,selected_proposal=number+1);break
        if not complete:
            record['stop_reason']='incomplete_response';break
        messages += [dict(role='assistant',content=row['answer']),dict(role='user',content=
            'Public check failed. Repair the complete answer within the same contract.\n'+json.dumps(result))]
    record.update(public_pass=record.get('public_pass',False),task_seconds=clock()-began)
    private_json(output/'result.json',record)
    return record


def run(config_path, output):
    import os
    os.umask(0o077)
    config=json.loads(config_path.read_text());bundle=load(config['bundle'])
    factory=running
    if config['variant']=='gemma-litert':
        from benchmarks.role_sdk_runtime import running as factory
        from benchmarks.role_sdk_payload import payload
        role_probe.payload=payload
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    record=dict(status='failed',variant=config['variant'],tasks=[],
                source_hashes=bundle['manifest']['sources'],fixture_hashes=bundle['manifest']['files'])
    began=time.monotonic()
    try:
        with factory(config,output) as runtime:
            record.update(load_seconds=runtime['load_seconds'],context=runtime['context'],
                          reasoning_effort=runtime['effort'])
            def generate(case,**budgets):
                before=cpu_tree(runtime['pid'])
                row=role_probe.probe(runtime['base'],case,runtime['model'],runtime['effort'],
                                     key=runtime['key'],**budgets)
                runtime['settle']()
                after=cpu_tree(runtime['pid'])
                row['server_tree_cpu_seconds']=after['cpu_seconds']-before['cpu_seconds']
                if runtime['effort']=='none' and row['reasoning_characters']:
                    row.update(error_type='UnexpectedReasoning',finish_reason=None)
                return row
            ready=generate(dict(id='ready',messages=[dict(role='user',content='Reply with only READY.')]),seconds=120,tokens=256)
            private_json(output/'ready.json',ready)
            if not role_probe.completed(ready) or ready['answer'].strip()!='READY':
                raise RuntimeError('Coding readiness control failed')
            for task in bundle['tasks']:
                load(config['bundle'])
                row=solve(task,generate,output/task['id'])
                record['tasks'].append(row)
                private_json(output/f'progress-{len(record["tasks"])}.json',record)
                print(config['variant'],task['id'],'public',row['public_pass'],flush=True)
            record['status']='complete'
    except BaseException as error:
        record.update(error_type=type(error).__name__,error=str(error)[:250])
        raise
    finally:
        record['elapsed_seconds']=time.monotonic()-began
        private_json(output/'result.json',record)


if __name__=='__main__':
    def interrupted(*_):
        raise InterruptedError('Owned coding worker stopped')
    signal.signal(signal.SIGTERM,interrupted)
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();run(args.config,args.output)
