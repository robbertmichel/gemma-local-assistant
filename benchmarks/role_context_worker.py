"""Conservative token preflight, warm source retrieval and repeated Stop probes."""

import argparse,json,threading,time,signal
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler
urlopen=build_opener(ProxyHandler({})).open
from benchmarks import role_probe
from benchmarks.coding_bundle_v2 import private_json
from benchmarks.role_context_bundle import load
from benchmarks.role_runtime import running
from benchmarks.splash_worker import cpu_tree


def tokens(runtime,case):
    text='\n'.join(m['content'] for m in case['messages'])
    body=json.dumps(dict(content=text,parse_special=True)).encode()
    headers={'Content-Type':'application/json'}
    if runtime['key']:headers['Authorization']='Bearer '+runtime['key']
    req=Request(runtime['base']+'/tokenize',data=body,headers=headers)
    with urlopen(req,timeout=30) as response:
        raw=response.read(2*1024**2+1)
    if len(raw)>2*1024**2:raise ValueError('Tokenizer response budget')
    data=json.loads(raw);ids=data.get('tokens')
    if type(ids) is not list or any(type(n) is not int for n in ids):
        raise ValueError('Tokenizer did not return token IDs')
    return len(ids)


def stop_once(runtime,index,output):
    cancel=threading.Event();finished=threading.Event();observed={}
    def monitor():
        while not finished.wait(.05):
            try:active=runtime['busy']()
            except (OSError,ValueError):continue
            if active:
                observed['active']=True
                if not finished.wait(.3):
                    observed['cancelled_at']=time.monotonic();cancel.set()
                return
    thread=threading.Thread(target=monitor,daemon=True);thread.start()
    try:
        row=role_probe.probe(runtime['base'],dict(id='stop-'+str(index),messages=[dict(role='user',
            content='Write a long numbered list of 500 programming tips. Start with item '+str(index)+'.')]),
            runtime['model'],runtime['effort'],key=runtime['key'],seconds=60,
            tokens=min(4096,runtime['context']//2),cancel=cancel)
    finally:finished.set();thread.join(2)
    result=dict(index=index,active_observed=observed.get('active',False),cancel_sent=cancel.is_set(),response=row)
    private_json(output/('stop-'+str(index)+'-response.json'),result)
    try:runtime['settle']();result['settled_within_15_seconds']=True
    except RuntimeError as error:
        result.update(settled_within_15_seconds=False,settlement_error=str(error))
        deadline=time.monotonic()+60
        while time.monotonic()<deadline and runtime['busy']():time.sleep(.1)
        if runtime['busy']():raise RuntimeError('Stop never became idle within diagnostic extension')
    result['stop_to_idle_seconds']=time.monotonic()-observed['cancelled_at'] if 'cancelled_at' in observed else None
    ready=role_probe.probe(runtime['base'],dict(id='recovery',messages=[dict(role='user',content='Reply with only READY.')]),
        runtime['model'],runtime['effort'],key=runtime['key'],seconds=120,tokens=256)
    runtime['settle']();result['recovery']=ready
    result['passed']=result['active_observed'] and result['cancel_sent'] and result['settled_within_15_seconds'] \
        and role_probe.completed(ready) and ready['answer'].strip()=='READY'
    private_json(output/('stop-'+str(index)+'.json'),result)
    return result


def run(config_path,output):
    import os
    os.umask(0o077)
    config=json.loads(config_path.read_text());bundle=load(config['bundle']);factory=running
    if config['variant']=='gemma-litert':
        from benchmarks.role_sdk_runtime import running as factory
        from benchmarks.role_sdk_payload import payload
        role_probe.payload=payload
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    report=dict(status='failed',variant=config['variant'],cases=[],stops=[],
        source_hashes=bundle['manifest']['sources'],fixture_hashes=bundle['manifest']['files'])
    began=time.monotonic()
    try:
        with factory(config,output) as runtime:
            report.update(context=runtime['context'],load_seconds=runtime['load_seconds'],reasoning_effort=runtime['effort'])
            for case in bundle['cases']:
                load(config['bundle'])
                count=tokens(runtime,case);entry=dict(id=case['id'],source_tokens=count,template_allowance=512,
                    output_budget=512,admitted=count+1024<=runtime['context'],responses=[])
                report['cases'].append(entry)
                if entry['admitted']:
                    for repeat in range(2):
                        before=cpu_tree(runtime['pid'])
                        row=role_probe.probe(runtime['base'],dict(id=case['id'],messages=case['messages']),
                            runtime['model'],runtime['effort'],key=runtime['key'],seconds=180,tokens=512)
                        private_json(output/(case['id']+'-'+str(repeat)+'-response.json'),row)
                        runtime['settle']();after=cpu_tree(runtime['pid'])
                        row['server_tree_cpu_seconds']=after['cpu_seconds']-before['cpu_seconds']
                        entry['responses'].append(row)
                private_json(output/(case['id']+'-result.json'),entry)
                print(config['variant'],case['id'],'admitted',entry['admitted'],flush=True)
            for index in range(3):
                report['stops'].append(stop_once(runtime,index,output))
            report['status']='complete' if all(r['passed'] for r in report['stops']) else 'complete_with_stop_failure'
    except BaseException as error:
        report.update(error_type=type(error).__name__,error=str(error)[:250])
        raise
    finally:
        report['elapsed_seconds']=time.monotonic()-began
        private_json(output/'result.json',report)


if __name__=='__main__':
    def interrupted(*_):raise InterruptedError('Owned context worker stopped')
    signal.signal(signal.SIGTERM,interrupted)
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);args=p.parse_args();run(args.config,args.output)
