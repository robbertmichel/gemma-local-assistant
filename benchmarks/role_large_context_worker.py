"""Explicit 16K context experiment without rewriting frozen baselines."""

from contextlib import contextmanager
import argparse,json,signal,subprocess
from pathlib import Path
from unittest.mock import patch
from benchmarks import role_context_worker,role_runtime
from benchmarks.coding_bundle_v2 import digest,private_json

BUDGETS=(9*1024**3,21*1024**3//2)


def adjusted(command,model,budget):
    if type(budget) is not int or budget not in BUDGETS:
        raise ValueError('Use the preregistered 9 or 10.5 GiB cap')
    if type(command) is not list or '--max-memory' not in command:
        return command,False
    if '--model' not in command or command[command.index('--model')+1]!=model:
        raise ValueError('Unexpected launcher; never alter another model')
    index=command.index('--max-memory')+1
    if command[index]!=str(9*1024**3):raise ValueError('Frozen base cap changed')
    result=list(command);result[index]=str(budget)
    if '--max-context' not in command or command[command.index('--max-context')+1]!='8192':
        raise ValueError('Frozen base context changed')
    result[command.index('--max-context')+1]='16384'
    return result,True


@contextmanager
def running(config,output):
    if config['variant'] not in ('mistral','qwen'):raise ValueError('Only declared Splash text candidates')
    budget=config['metal_budget_bytes'];original=subprocess.Popen;launches=[]
    def launch(command,*args,**kwargs):
        command,changed=adjusted(command,config['model'],budget)
        if changed:launches.append(command)
        return original(command,*args,**kwargs)
    with patch.object(role_runtime.subprocess,'Popen',launch):
        with role_runtime.running(config,output) as runtime:
            if len(launches)!=1:raise RuntimeError('Expected exactly one owned adjusted launcher')
            context=role_runtime.get(runtime['base'],'/v1/models',runtime['key'])['data'][0]['context_length']
            if type(context) is not int or context!=16384:raise RuntimeError('API did not advertise requested 16K context')
            private_json(output/'context-launch.json',dict(metal_budget_bytes=budget,command=launches[0],context=context,
                change='Explicit 16K context, measured text cap; same pinned weights/draft/reasoning/requests.'))
            yield dict(runtime,context=context)


def run(config_path,output):
    config=json.loads(config_path.read_text())
    expected={'benchmarks/role_large_context_worker.py':digest(Path(__file__))}
    if config.get('additional_sources')!=expected:raise ValueError('Memory adapter source changed')
    if type(config.get('metal_budget_bytes')) is not int or config['metal_budget_bytes'] not in BUDGETS:
        raise ValueError('Unexpected memory cap')
    if type(config.get('context_tokens')) is not int or config['context_tokens']!=16384:
        raise ValueError('Use the explicit 16K experiment')
    original=role_context_worker.running;role_context_worker.running=running
    try:role_context_worker.run(config_path,output)
    finally:role_context_worker.running=original


if __name__=='__main__':
    def interrupted(*_):raise InterruptedError('Owned large-context experiment stopped')
    signal.signal(signal.SIGTERM,interrupted)
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);args=p.parse_args();run(args.config,args.output)
