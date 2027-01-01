"""Declared output-capacity adapter for two fresh coding tasks."""

import argparse,signal
from pathlib import Path
from benchmarks import role_code_worker,role_probe
from benchmarks.role_capacity_bundle import load,check


def capacity_probe(probe,limit):
    if type(limit) is not int or limit not in (2048,4096):
        raise ValueError('Use the preregistered output capacity')
    def generate(base,case,model,effort,**kwargs):
        requested=kwargs.get('tokens')
        if case['id']=='ready':
            if type(requested) is not int or requested!=256:raise ValueError('Readiness budget changed')
        else:
            if type(requested) is not int or requested!=2048:raise ValueError('Base coding budget changed')
            kwargs['tokens']=limit
        row=probe(base,case,model,effort,**kwargs)
        row['declared_output_budget']=kwargs['tokens']
        return row
    return generate


def run(config_path,output):
    import json
    config=json.loads(config_path.read_text())
    limit=2048 if config['variant']=='dory2' else 4096
    if config.get('output_tokens')!=limit or type(config.get('output_tokens')) is not int:
        raise ValueError('Configuration differs from declared capacity policy')
    original=(role_code_worker.load,role_code_worker.check,role_probe.probe,role_probe.payload)
    role_code_worker.load=load;role_code_worker.check=check
    role_probe.probe=capacity_probe(original[2],limit)
    try:role_code_worker.run(config_path,output)
    finally:
        role_code_worker.load,role_code_worker.check,role_probe.probe,role_probe.payload=original


if __name__=='__main__':
    def interrupted(*_):raise InterruptedError('Owned output-capacity worker stopped')
    signal.signal(signal.SIGTERM,interrupted)
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);args=p.parse_args();run(args.config,args.output)
