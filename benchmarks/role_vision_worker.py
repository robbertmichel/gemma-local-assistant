"""One guarded visual phase; retain answers, no hidden correctness feedback."""

import argparse
import json
from pathlib import Path
import signal
import time
from benchmarks import role_probe
from benchmarks.coding_bundle_v2 import private_json
from benchmarks.role_vision_bundle import load,request
from benchmarks.role_vision_runtime import running
from benchmarks.splash_worker import cpu_tree


def run(config_path,output):
    import os
    os.umask(0o077)
    config=json.loads(config_path.read_text());bundle=load(config['bundle'])
    if config['variant']=='gemma-litert':
        from benchmarks.role_sdk_payload import payload
        role_probe.payload=payload
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    record=dict(status='failed',variant=config['variant'],cases=[],repeats=[],
        source_hashes=bundle['manifest']['sources'],fixture_hashes=bundle['manifest']['files'])
    began=time.monotonic()
    try:
        with running(config,output) as runtime:
            record.update(load_seconds=runtime['load_seconds'],context=runtime['context'],reasoning_effort=runtime['effort'])
            def generate(case):
                before=cpu_tree(runtime['pid'])
                row=role_probe.probe(runtime['base'],case,runtime['model'],runtime['effort'],
                                     key=runtime['key'],seconds=180,tokens=1024)
                runtime['settle']();after=cpu_tree(runtime['pid'])
                row['server_tree_cpu_seconds']=after['cpu_seconds']-before['cpu_seconds']
                if runtime['effort']=='none' and row['reasoning_characters']:
                    row.update(error_type='UnexpectedReasoning',finish_reason=None)
                return row
            ready=generate(dict(id='ready',messages=[dict(role='user',content='Reply with only READY.')]))
            private_json(output/'ready.json',ready)
            if not role_probe.completed(ready) or ready['answer'].strip()!='READY':
                raise RuntimeError('Vision readiness failed')
            for i,case in enumerate(bundle['cases']):
                load(config['bundle']);row=generate(request(case,config['bundle']))
                record['cases'].append(row);private_json(output/f'answer-{i}.json',row)
                print(config['variant'],case['id'],row['finish_reason'],flush=True)
            for i,case in enumerate(bundle['cases'][:3]):
                row=generate(request(case,config['bundle']));record['repeats'].append(row)
                private_json(output/f'repeat-{i}.json',row)
            record['status']='complete'
    except BaseException as error:
        record.update(error_type=type(error).__name__,error=str(error)[:250])
        raise
    finally:
        record['elapsed_seconds']=time.monotonic()-began
        private_json(output/'result.json',record)


if __name__=='__main__':
    def interrupted(*_):
        raise InterruptedError('Owned vision worker stopped')
    signal.signal(signal.SIGTERM,interrupted)
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();run(args.config,args.output)
