"""Guarded programming feasibility: installed Gemma, Dory Q5 and verified BF16."""

import argparse
import dataclasses
import json
from pathlib import Path
import threading
import time
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.coding_eval import evaluate
from benchmarks.dory_trial import command as dory_command,verify_asset
from benchmarks.dory_bf16_parity import sha256
from benchmarks.inference_runtime import Runtime
from benchmarks.model_probe import probe
from benchmarks.qat_e2b import calibrate_cpu,cpu_total,speech_smoke

ROOT=Path(__file__).resolve().parents[1]
CASES=ROOT/'benchmarks/programming-cases.json'
BF16_SHA='db648ca996b471d62bcebd353ed7c436804d60f58d339cae9638504aeb0c93c3'


def native_command(asset: Path,mode: str,context: int) -> list[str]:
    if context not in (4096,8192,16384):raise ValueError('Unsupported experimental context')
    result=dory_command(asset,4,mode,4096,cpu=gemma.CPU_ONLY)
    result[result.index('--ctx-size')+1]=str(context)
    # Use the same current official template for Q5 and BF16; the export embeds an older one.
    return result+['--chat-template-file',str(ROOT/'.native-runtime/dory-bf16/inputs/chat_template.jinja')]


def quiet(runtime) -> None:
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        if not any(row['is_processing'] for row in runtime.get('/slots')):return
        time.sleep(.05)
    raise TimeoutError('Native worker did not become idle after request')


def generate(runtime,case: dict,thinking: bool,*,response_seconds=None,max_tokens=2048) -> dict:
    budget=response_seconds or (300 if case['id']=='invoice-cents' else 120)
    cancelled=threading.Event();timer=threading.Timer(budget,cancelled.set);timer.daemon=True
    before=runtime.snapshot();began=time.perf_counter();timer.start()
    try:
        row=probe(runtime.base,{'id':case['id'],'messages':[{'role':'user','content':case['prompt']}]},
            sampling={'max_tokens':max_tokens,'chat_template_kwargs':{'enable_thinking':thinking}},cancelled=cancelled)
        row['private_reasoning_characters']=len(row.pop('hidden_reasoning'))
        if row['finish_reason']!='stop' or row['tool_calls']:
            row['evaluation']={'status':'incomplete','passed':False}
        elif not thinking and row['private_reasoning_characters']:
            row['evaluation']={'status':'unexpected_hidden_channel','passed':False}
        else:row['evaluation']=evaluate(row['answer'],case)
    except InterruptedError:
        row={'id':case['id'],'wall_ms':(time.perf_counter()-began)*1000,
             'evaluation':{'status':'response_deadline','passed':False}}
    finally:timer.cancel();timer.join(timeout=1)
    quiet(runtime)
    row['response_budget_seconds']=budget
    row['native_cpu_seconds']=cpu_total(runtime.snapshot()['process'])-cpu_total(before['process'])
    return row


def group(variant: str,asset: Path,mode: str,context: int,thinking: bool,report: dict,path: Path,*,quick: bool=False,response_seconds=None,max_tokens=2048) -> None:
    result={'variant':variant,'cache_mode':mode,'context':gemma.PROFILE.context if variant=='installed' else context,'thinking':thinking,
            'status':'running','rows':[]};report['groups'].append(result)
    def save():path.write_text(json.dumps(report,indent=2)+'\n')
    original=gemma._server_command;baseline=gemma.PROFILE;candidate=variant!='installed'
    profile=dataclasses.replace(baseline,directory=asset.parent,files=(asset.name,),
        draft=None,projector=None,context=context) if candidate else baseline
    def launch(*,vision=False):
        if not candidate:return original(vision=vision)
        if vision:raise ValueError('Dory is text only')
        return native_command(asset,mode,context)
    save()
    with patch.multiple(gemma,PROFILE=profile,TARGET=profile.target,
        DRAFT=None if candidate else gemma.DRAFT,MMPROJ=None if candidate else gemma.MMPROJ,
        _server_command=launch):
        # An extended run retains the memory guard and a bounded total lifetime.
        lifetime=3*response_seconds+120 if response_seconds else 600
        with Runtime(http_timeout=30,deadline_seconds=lifetime) as runtime:
            try:
                result['load']=runtime.start()
                ready_case={'id':'ready','messages':[{'role':'user','content':'Reply with only READY.'}]}
                if quick:
                    result['ready']=probe(runtime.base,ready_case,sampling={'max_tokens':32})
                    if result['ready']['answer'].strip()!='READY':raise RuntimeError('BF16 readiness reply failed')
                else:
                    for case in json.loads(CASES.read_text())['cases']:
                        row=generate(runtime,case,thinking,response_seconds=response_seconds,max_tokens=max_tokens)
                        result['rows'].append(row);save()
                        print(variant,mode,thinking,case['id'],row['evaluation']['passed'],round(row['wall_ms']),flush=True)
                    from benchmarks.inference_cases import Job,wait_busy,stop_job
                    job=Job()
                    try:
                        state=wait_busy(runtime,job,min_decoded=1,timeout=60)
                        result['stop_current_app_off']=stop_job(runtime,job,state,timeout=15)
                    finally:job.cancelled.set();job.thread.join(timeout=5)
                    result['recovery']=probe(runtime.base,ready_case,sampling={'max_tokens':32})
                    if result['recovery']['answer'].strip()!='READY':raise RuntimeError('Post-stop recovery failed')
                    result['speech']=speech_smoke(runtime)
                result['status']='complete'
            except BaseException as error:
                result['status']='failed';result['error']=f'{type(error).__name__}: {error}'
                raise
            finally:
                try:result['shutdown']=runtime.stop()
                finally:result['resources']=runtime.summary();save()
                reason=result['resources'].get('guard_stop_reason')
                if reason and result['status']=='complete':
                    result['status']='failed';result['error']=reason;save();raise RuntimeError(reason)


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--context',type=int,choices=(4096,8192,16384),default=8192)
    parser.add_argument('--quick',action='store_true',help='Only verified BF16 READY compatibility')
    parser.add_argument('--only',choices=('installed','q5','bf16'))
    parser.add_argument('--mode',choices=('per_loop','last_loop'),default='last_loop')
    parser.add_argument('--thinking',choices=('off','on'),default='off')
    parser.add_argument('--response-seconds',type=int,choices=(600,),help='Extended per-task budget; retain original results separately')
    parser.add_argument('--max-output-tokens',type=int,choices=(2048,6144),default=2048)
    parser.add_argument('--parity-report',type=Path,default=ROOT/'.native-runtime/dory-bf16/parity-v2.json')
    args=parser.parse_args();path=args.output
    if path.exists():raise RuntimeError('Preserve prior results; choose a fresh output')
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):
        raise RuntimeError('Stop selected model first; this runner never stops an existing app model')
    bf16=ROOT/'.native-runtime/dory-bf16/model-original-bf16.gguf'
    q5=ROOT/'.native-runtime/dory/assets/NVIDIA-Nemotron-Labs-Dory1.0-4B-Q5_K_M.gguf'
    parity=json.loads(args.parity_report.read_text())
    template=ROOT/'.native-runtime/dory-bf16/inputs/chat_template.jinja'
    if (parity.get('status')!='passed' or parity.get('tensor_count')!=507 or not parity.get('all_bf16')
        or not parity.get('tokenizer',{}).get('vocabulary_and_special_ids_match')
        or parity['tokenizer']['official_template_sha256']!=sha256(template)
        or parity.get('export_sha256')!=BF16_SHA or sha256(bf16)!=BF16_SHA):
        raise RuntimeError('BF16 source/export/tokenizer verification required before inference')
    if args.only in (None,'q5') and not args.quick:verify_asset(q5)
    report={'status':'running','groups':[],'cpu_calibration':calibrate_cpu(),
        'installed_model':gemma.TARGET.name,'installed_context':gemma.PROFILE.context,
        'coding_fixture_sha256':sha256(CASES),'bf16_parity':parity,
        'dory_context':args.context,'loop_count':4,
        'max_output_tokens':args.max_output_tokens,
        'response_budgets_seconds':{'small':args.response_seconds or 120,'larger':args.response_seconds or 300},
        'limits':'Initial three-function feasibility, hidden cases not sent to candidates. Fresh processes, not disk-cold. Same official Dory template for Q5/BF16; earlier Q5 results used older embedded template. No large26B hardware or whole-app/energy qualification.'}
    path.parent.mkdir(parents=True,exist_ok=True)
    try:
        settings=([('bf16','last_loop',False)] if args.quick else
            [(args.only,args.mode,args.thinking=='on')] if args.only else
            [('installed','none',False),('q5','last_loop',False),('bf16','last_loop',False),
             ('bf16','per_loop',False),('bf16','last_loop',True)])
        for variant,mode,thinking in settings:
            group(variant,bf16 if variant=='bf16' else q5,mode,args.context,thinking,report,path,
                  quick=args.quick,response_seconds=args.response_seconds,max_tokens=args.max_output_tokens)
        report['status']='complete'
    except BaseException as error:
        report['status']='failed';report['error']=f'{type(error).__name__}: {error}'
        raise
    finally:path.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
