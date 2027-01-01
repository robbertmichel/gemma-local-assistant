"""Benchmark-only thinking adapters; production Qwen policy stays unchanged."""

import json
from unittest.mock import patch

from benchmarks import role_probe
from benchmarks.role_code_worker import solve
from benchmarks.splash_worker import cpu_tree, quiet
from programmer_runtime import Worker

_payload=role_probe.payload
_consume=role_probe.consume
EFFORTS=('none','low')
OUTPUT_TOKENS=6144


def effort_value(effort):
    if type(effort) is not str or effort not in EFFORTS:
        raise ValueError('Declared thinking modes are none and low')
    return effort


def adjusted(command,config,effort):
    effort_value(effort)
    launcher=str(config['package']/'install/launcher.py')
    if type(command) is not list or len(command)<3 or command[1]!=launcher:
        return command,False
    if command[2]!='serve':raise ValueError('Owned launcher must be a server')
    expected={'--model':config['model'],'--revision':config['revision'],
        '--max-context':'16384','--max-memory':str(9*1024**3),
        '--reasoning-effort':config.get('reasoning_effort','none'),'--request-timeout':'600'}
    for flag,value in expected.items():
        if command.count(flag)!=1 or command.index(flag)+1>=len(command) or command[command.index(flag)+1]!=value:
            raise ValueError('Owned benchmark launcher differs from frozen policy: '+flag)
    result=list(command);result[result.index('--reasoning-effort')+1]=effort
    return result,True


def payload(case,model,effort,tokens):
    effort_value(effort)
    value=json.loads(_payload(case,model,effort,tokens))
    value['chat_template_kwargs']={'enable_thinking':effort!='none'}
    return json.dumps(value,allow_nan=False).encode()


def consume(row,calls,raw,elapsed_ms):
    previous=row['reasoning_characters']
    _consume(row,calls,raw,elapsed_ms)
    if row['reasoning_characters']>previous and row.get('first_reasoning_ms') is None:
        row['first_reasoning_ms']=elapsed_ms


class ThinkingWorker(Worker):
    def __init__(self,config,directory,cancelled,effort):
        super().__init__(config,directory,cancelled)
        self.effort=effort_value(effort)
        self.launches=[]

    def start(self):
        import programmer_runtime
        original=programmer_runtime.subprocess.Popen
        def launch(command,*args,**kwargs):
            command,changed=adjusted(command,self.config,self.effort)
            if changed:self.launches.append(command)
            return original(command,*args,**kwargs)
        with patch.object(programmer_runtime.subprocess,'Popen',launch):
            seconds=super().start()
        if len(self.launches)!=1:
            raise RuntimeError('Exactly one owned thinking launcher required')
        return seconds


def context_count(worker,case):
    text=json.dumps({k:v for k,v in case.items() if k!='id'},ensure_ascii=False)
    tokens=worker.get('/tokenize',dict(content=text,parse_special=True)).get('tokens')
    if type(tokens) is not list or any(type(n) is not int for n in tokens):
        raise ValueError('Invalid tokenizer result')
    if len(tokens)+512+OUTPUT_TOKENS>worker.config['context']:
        raise ValueError('Context would overflow; no truncation')
    return len(tokens)


def probe(worker,case,effort,seconds,tokens,directory,label):
    from benchmarks.coding_bundle_v2 import private_json
    count=context_count(worker,case)
    before=cpu_tree(worker.child.pid)
    with patch.object(role_probe,'payload',payload),patch.object(role_probe,'consume',consume):
        row=role_probe.probe(worker.base,case,worker.model,effort,key=worker.key,
            seconds=seconds,tokens=tokens,cancel=worker.cancelled)
    row.update(input_count_upper_bound=count,declared_output_budget=tokens,
               explicit_thinking=effort!='none')
    private_json(directory/(label+'-stream.json'),row)
    try:
        quiet(worker.base,worker.key)
    except Exception as error:
        row.update(error_type='SettlementFailed:'+type(error).__name__,finish_reason=None)
    after=cpu_tree(worker.child.pid)
    row['server_tree_cpu_seconds']=after['cpu_seconds']-before['cpu_seconds']
    if effort=='none' and row['reasoning_characters']:
        row.update(error_type='UnexpectedReasoning',finish_reason=None)
    private_json(directory/(label+'-response.json'),row)
    return row


def run_task(worker,task,effort,directory):
    count=0
    def generate(case,*,seconds,tokens):
        nonlocal count
        if type(tokens) is not int or tokens!=2048:
            raise ValueError('Reused solver output policy changed')
        count+=1
        return probe(worker,case,effort,seconds,OUTPUT_TOKENS,directory,'attempt-'+str(count))
    # Reuse the same public-only repair controller and sandbox evaluator.
    return solve(task,generate,directory/'task')
