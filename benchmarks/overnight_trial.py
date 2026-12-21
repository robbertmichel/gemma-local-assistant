"""Bounded write/test/repair proposals; no edits to application files."""

import argparse
from contextlib import contextmanager
import dataclasses
import json
from pathlib import Path
import signal
import time
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.coding_eval import evaluate
from benchmarks.inference_runtime import Runtime
from benchmarks.programming_trial import generate,native_command

ROOT=Path(__file__).resolve().parents[1]
CONDITIONS=(('installed',True),('bf16',True),('installed',False),('litert',True),('litert',False))


def tasks() -> list[dict]:
    result=[]
    for name in ('programming-cases.json','overnight-cases.json'):
        result.extend(json.loads((ROOT/'benchmarks'/name).read_text())['cases'])
    if len({case['id'] for case in result})!=len(result):raise ValueError('Duplicate task')
    for case in result:
        if len(case['tests'])<3:raise ValueError('Each task needs public and hidden tests')
    return result


def solve(runtime,case: dict,deadline: float,*,thinking=True,clock=time.monotonic,generator=generate,checker=evaluate,on_attempt=None) -> dict:
    public=dict(case,tests=case['tests'][:2]);attempts=[];feedback=''
    prompt=case['prompt']+'\nPublic tests: '+json.dumps(public['tests'])
    for number in range(1,4):
        remaining=int(deadline-clock())
        if remaining<10:break
        proposal=dict(public,prompt=prompt+feedback)
        row=generator(runtime,proposal,thinking,response_seconds=min(600,remaining),max_tokens=12288)
        row['attempt']=number;attempts.append(row)
        if on_attempt is not None:on_attempt(attempts)
        if row['evaluation'].get('passed'):break
        if row['evaluation']['status']=='response_deadline':break
        feedback=('\nRepair your previous proposal using the public test result only. '
                  'Return one concise complete function, no prose.\nPrevious proposal:\n'+
                  row.get('answer','')[:4000]+'\nPublic test outcome: '+json.dumps(row['evaluation']))
    final=attempts[-1] if attempts else None
    heldout={'status':'unscored','passed':False}
    if final and final.get('finish_reason')=='stop' and not final.get('tool_calls'):
        heldout=checker(final['answer'],dict(case,tests=case['tests'][2:]))
    return {'id':case['id'],'attempts':attempts,'public_tests':len(public['tests']),
            'hidden_tests':len(case['tests'])-2,'heldout':heldout,
            'passed':bool(final and final['evaluation'].get('passed') and heldout.get('passed'))}


@contextmanager
def configured(variant: str):
    if variant=='litert':
        from benchmarks.litert_app_runtime import configured as sdk_configured
        with sdk_configured():yield
        return
    if variant=='installed':
        if gemma.PROFILE.context!=16384:raise ValueError('Overnight Gemma requires the installed16K profile')
        yield
        return
    if variant!='bf16':raise ValueError('Unknown overnight model setup')
    asset=ROOT/'.native-runtime/dory-bf16/model-original-bf16.gguf'
    profile=dataclasses.replace(gemma.PROFILE,directory=asset.parent,files=(asset.name,),
                                draft=None,projector=None,context=16384)
    def command(*,vision=False):
        if vision:raise ValueError('Text-only overnight trial')
        return native_command(asset,'last_loop',16384)
    with patch.multiple(gemma,PROFILE=profile,TARGET=profile.target,DRAFT=None,MMPROJ=None,
                        _server_command=command):yield


def run_model(variant: str,hours: float,report: dict,save,*,thinking=True) -> None:
    model={'variant':variant,'thinking':thinking,'status':'running','tasks':[]}
    report['models'].append(model);save()
    began=time.monotonic();deadline=began+hours*3600
    with configured(variant):
        for case in tasks():
            remaining=int(deadline-time.monotonic())
            if remaining<60:
                model['status']='budget_exhausted';break
            task={'id':case['id'],'status':'running'};model['tasks'].append(task);save()
            with Runtime(http_timeout=30,deadline_seconds=min(1920,remaining)) as runtime:
                try:
                    task['load']=runtime.start()
                    def checkpoint(attempts):task['attempts']=attempts;save()
                    task.update(solve(runtime,case,min(deadline,time.monotonic()+1800),
                                      thinking=thinking,on_attempt=checkpoint))
                    task['status']='complete'
                finally:
                    task['shutdown']=runtime.stop();task['resources']=runtime.summary();save()
            if task['resources'].get('guard_stop_reason'):
                raise RuntimeError('Resource guard stopped overnight trial; inspect private results')
            print(variant,'thinking',thinking,case['id'],'PASS' if task['passed'] else task['heldout']['status'],
                  'attempts',len(task['attempts']),flush=True)
        else:model['status']='complete'
    model['elapsed_seconds']=time.monotonic()-began;save()


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--hours',type=float,choices=(1,2,3),default=3)
    args=parser.parse_args();path=args.output
    if path.exists():raise ValueError('Preserve earlier results')
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):
        raise RuntimeError('Use overnight_coding.py to acquire the selected-model lease safely')
    report={'status':'running','models':[],'setup_budget_hours':args.hours,
            'response_budget_seconds':600,'max_output_tokens':12288,'context':16384,
            'conditions':[{'variant':variant,'thinking':thinking} for variant,thinking in CONDITIONS],
            'attempts_per_task':3,'public_tests_per_task':2,
            'task_ids':[case['id'] for case in tasks()],
            'limits':'Synthetic pure-function proposals with public-test repair, not full repository agents. Hidden tests never reach prompts. No app edits, no speech or model training. Model budgets equal, actual completion time may differ. Native CPU excludes GPU energy.'}
    def save():
        temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(report,indent=2)+'\n')
        temporary.replace(path)
    def stop(signum,frame):raise KeyboardInterrupt('Owner stopped trial')
    signal.signal(signal.SIGTERM,stop)
    save()
    try:
        for variant,thinking in CONDITIONS:run_model(variant,args.hours,report,save,thinking=thinking)
        report['status']='complete'
    except BaseException as error:
        report['status']='interrupted' if isinstance(error,KeyboardInterrupt) else 'failed'
        report['error']=type(error).__name__;raise
    finally:save()


if __name__=='__main__':main()
