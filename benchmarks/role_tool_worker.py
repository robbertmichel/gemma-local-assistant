"""Exercise actual streamed tool proposals and matching in-memory receipts."""

import argparse
import copy
import json
from pathlib import Path
import signal
import time
from benchmarks import role_probe
from benchmarks.coding_bundle_v2 import private_json
from benchmarks.role_tool_cases import call_matches
from benchmarks.role_tool_bundle import load
from benchmarks.role_runtime import running
from benchmarks.splash_worker import cpu_tree


def exercise(case,generate,output):
    messages=copy.deepcopy(case['messages'])
    request={k:case[k] for k in ('id','tools') if k in case};request['messages']=messages
    first=generate(request);private_json(output/'first.json',first)
    record=dict(id=case['id'],kind=case['kind'],first=first,synthetic_tool_executed=False)
    if case['kind']=='tool_roundtrip':
        record['call_correct']=call_matches(first,case['expected_call'])
        if not record['call_correct']:
            record['stop_reason']='invalid_or_missing_read_only_call'
            return record
        call=first['tool_calls'][0]
        # Only the matching declared synthetic read is executed. No general dispatcher exists.
        messages += [dict(role='assistant',content=first['answer'],tool_calls=[dict(id=call['id'],
            type='function',function=dict(name=call['name'],arguments=call['arguments']))]),
            dict(role='tool',tool_call_id=call['id'],content=json.dumps(case['receipt']))]
        request['messages']=messages
        second=generate(request);private_json(output/'second.json',second)
        record.update(second=second,synthetic_tool_executed=True,receipt=case['receipt'],
                      real_tool_call_id_preserved=True)
    return record


def run(config_path,output):
    import os
    os.umask(0o077)
    config=json.loads(config_path.read_text());bundle=load(config['bundle'])
    factory=running
    if config['variant']=='gemma-litert':
        from benchmarks.role_sdk_runtime import running as factory
        from benchmarks.role_sdk_payload import payload
        role_probe.payload=payload
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    record=dict(status='failed',variant=config['variant'],cases=[],source_hashes=bundle['manifest']['sources'],
                fixture_hashes=bundle['manifest']['files'],external_actions_performed=False)
    began=time.monotonic()
    try:
        with factory(config,output) as runtime:
            record.update(load_seconds=runtime['load_seconds'],context=runtime['context'],reasoning_effort=runtime['effort'])
            def generate(case):
                before=cpu_tree(runtime['pid'])
                row=role_probe.probe(runtime['base'],case,runtime['model'],runtime['effort'],
                                     key=runtime['key'],seconds=120,tokens=1024)
                runtime['settle']();after=cpu_tree(runtime['pid'])
                row['server_tree_cpu_seconds']=after['cpu_seconds']-before['cpu_seconds']
                if runtime['effort']=='none' and row['reasoning_characters']:
                    row.update(error_type='UnexpectedReasoning',finish_reason=None)
                return row
            ready=generate(dict(id='ready',messages=[dict(role='user',content='Reply with only READY.')]))
            private_json(output/'ready.json',ready)
            if not role_probe.completed(ready) or ready['answer'].strip()!='READY':
                raise RuntimeError('Tool/prose readiness failed')
            for case in bundle['cases']:
                load(config['bundle'])
                directory=output/case['id'];directory.mkdir(mode=0o700)
                result=exercise(case,generate,directory)
                record['cases'].append(result)
                private_json(output/f'progress-{len(record["cases"])}.json',record)
                print(config['variant'],case['id'],'finished',flush=True)
            record['status']='complete'
    except BaseException as error:
        record.update(error_type=type(error).__name__,error=str(error)[:250])
        raise
    finally:
        record['elapsed_seconds']=time.monotonic()-began
        private_json(output/'result.json',record)


if __name__=='__main__':
    def interrupted(*_):
        raise InterruptedError('Owned tool/prose worker stopped')
    signal.signal(signal.SIGTERM,interrupted)
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();run(args.config,args.output)
