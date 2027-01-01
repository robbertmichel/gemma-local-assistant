"""One proposal per already-successful coding task; timing at tuned memory."""

import argparse,json,signal,time
from pathlib import Path
from benchmarks import role_probe
from benchmarks.role_capacity_bundle import load,check
from benchmarks.role_memory_worker import running
from benchmarks.coding_bundle_v2 import private_json,digest
from benchmarks.splash_worker import cpu_tree


def first_request(task):
    return dict(id=task['id'],messages=[dict(role='user',content=task['contract']+
        '\nPublic tests:\n'+json.dumps(task['public'],ensure_ascii=False))])


def run(config_path,output):
    import os
    os.umask(0o077)
    config=json.loads(config_path.read_text());bundle=load(config['bundle'])
    expected={name:digest(Path(name)) for name in ('benchmarks/role_memory_worker.py','benchmarks/role_code_memory_worker.py')}
    if config.get('additional_sources')!=expected or config['variant']!='mistral':
        raise ValueError('Timing adapter/source changed')
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    report=dict(status='failed',variant='mistral',cases=[],attempt_limit=1,feedback=False,
        previous_task_scores_replaced=False,source_hashes=bundle['manifest']['sources'],
        fixture_hashes=bundle['manifest']['files'],additional_sources=expected)
    try:
        with running(config,output) as runtime:
            report.update(load_seconds=runtime['load_seconds'],context=runtime['context'],reasoning_effort=runtime['effort'])
            ready=role_probe.probe(runtime['base'],dict(id='ready',messages=[dict(role='user',content='Reply with only READY.')]),
                runtime['model'],runtime['effort'],key=runtime['key'],seconds=120,tokens=256)
            private_json(output/'ready.json',ready);runtime['settle']()
            if not role_probe.completed(ready) or ready['answer'].strip()!='READY':raise RuntimeError('Readiness failed')
            for i,task in enumerate(bundle['tasks']):
                load(config['bundle']);before=cpu_tree(runtime['pid'])
                row=role_probe.probe(runtime['base'],first_request(task),runtime['model'],runtime['effort'],
                    key=runtime['key'],seconds=600,tokens=4096)
                private_json(output/f'proposal-{i}.json',row)
                runtime['settle']();after=cpu_tree(runtime['pid'])
                row['server_tree_cpu_seconds']=after['cpu_seconds']-before['cpu_seconds']
                report['cases'].append(dict(id=task['id'],response=row))
        # No model remains loaded and both answers are frozen before any check.
        for entry,task in zip(report['cases'],bundle['tasks']):
            row=entry['response'];done=role_probe.completed(row)
            entry['public']=check(task,row['answer'],'public') if done else dict(passed=False,status='incomplete')
            entry['hidden']=check(task,row['answer'],'hidden') if done else dict(passed=False,status='incomplete')
            entry['correct']=entry['public']['passed'] and entry['hidden']['passed']
        report['status']='complete'
    except BaseException as error:
        report.update(error_type=type(error).__name__,error=str(error)[:250]);raise
    finally:private_json(output/'result.json',report)


if __name__=='__main__':
    def interrupted(*_):raise InterruptedError('Owned coding-memory timing stopped')
    signal.signal(signal.SIGTERM,interrupted)
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);args=p.parse_args();run(args.config,args.output)
