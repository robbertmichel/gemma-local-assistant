"""Guarded Dory loop/cache trials against the installed Gemma; no adoption."""

import argparse
import dataclasses
import hashlib
import json
from pathlib import Path
import time
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.build_dory import ROOT,REVISION
from benchmarks.inference_runtime import Runtime
from benchmarks.model_probe import FIXTURE,probe,assess
from benchmarks.qat_e2b import calibrate_cpu,cpu_total,speech_smoke

PROVENANCE=ROOT/'benchmarks/dory-provenance.json'


def command(asset: Path,loops: int,mode: str,context: int,*,cpu: bool) -> list[str]:
    if loops not in (1,2,4) or mode not in ('per_loop','last_loop'):
        raise ValueError('Unsupported Dory loop/cache setting')
    if context!=4096:
        raise ValueError('Initial Dory qualification uses the documented4096-token budget')
    return [str(ROOT/'.native-runtime/dory/build/bin/llama-server'),
        '--model',str(asset),'--host','127.0.0.1','--port','18082',
        '--ctx-size',str(context),'--parallel','1','--gpu-layers','0' if cpu else 'all',
        '--batch-size','512','--ubatch-size','512','--cache-ram','0',
        '--cache-type-k','f16','--cache-type-v','f16','--flash-attn','off',
        '--no-context-shift','--no-webui','--jinja','--reasoning','on',
        '--temp','1.0','--top-p','0.95','--top-k','0','--min-p','0','--repeat-penalty','1',
        '--override-kv',f'dory.num_loops=int:{loops},dory.recurrent_kv_cache_mode=str:{mode}']


def verify_asset(asset: Path) -> dict:
    manifest=json.loads(PROVENANCE.read_text())
    if manifest['backend_revision']!=REVISION:
        raise RuntimeError('Dory backend provenance mismatch')
    digest=hashlib.sha256()
    with asset.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024**2),b''):digest.update(chunk)
    if asset.stat().st_size!=manifest['size'] or digest.hexdigest()!=manifest['sha256']:
        raise RuntimeError('Dory asset checksum mismatch; do not load')
    return manifest


def cases() -> list[dict]:
    rows=[row for row in json.loads(FIXTURE.read_text())['cases'] if not row.get('vision')]
    for row in rows:
        if row.get('long_context'):
            row['long_context']=False
            row['messages']=[{'role':'user','content':'Archive receipt: NORA-13.\n'+
                ''.join(f'Ledger entry {i}: value seven; status checked.\n' for i in range(120))+
                '\nReturn only JSON with key receipt, copying the archive receipt from the beginning.'}]
    return rows


def group(name: str,asset: Path,loops: int,mode: str,trial: int,report: dict,path: Path,*,quick: bool=False,thinking: bool=True) -> None:
    candidate=name=='dory'
    result={'build':name,'loops':loops if candidate else None,'cache_mode':mode if candidate else None,
            'trial':trial,'status':'running','rows':[]}
    report['groups'].append(result)
    def save() -> None:path.write_text(json.dumps(report,indent=2)+'\n')
    save()
    baseline=gemma.PROFILE
    profile=dataclasses.replace(baseline,directory=asset.parent,files=(asset.name,),
        draft=None,projector=None,context=4096) if candidate else baseline
    original=gemma._server_command
    def launch(*,vision: bool=False) -> list[str]:
        if candidate:
            if vision:raise ValueError('Dory is text only')
            return command(asset,loops,mode,4096,cpu=gemma.CPU_ONLY)
        return original(vision=vision)
    with patch.multiple(gemma,PROFILE=profile,TARGET=profile.target,
            DRAFT=None if candidate else gemma.DRAFT,
            MMPROJ=None if candidate else gemma.MMPROJ,_server_command=launch):
        with Runtime(http_timeout=30) as runtime:
            try:
                result['load']=runtime.start()
                for case in cases()[:1] if quick else cases():
                    before=runtime.snapshot()
                    row=probe(runtime.base,case,sampling={'max_tokens':1024,
                        'chat_template_kwargs':{'enable_thinking':candidate and thinking}})
                    # Dory's documented thinking is private; final-answer checks stay strict.
                    final=dict(row,hidden_reasoning='') if candidate and thinking else row
                    row['passed']=assess(case,final)
                    final['passed']=row['passed']
                    from benchmarks.qat_summary import content_diagnostic
                    row['fenced_content_passed']=content_diagnostic(case,final)
                    row['hidden_tokens_or_text_present']=bool(row['hidden_reasoning'])
                    row['native_cpu_seconds']=cpu_total(runtime.snapshot()['process'])-cpu_total(before['process'])
                    result['rows'].append(row);save()
                    print(name,loops,mode,trial,case['id'],row['passed'],round(row['wall_ms']),flush=True)
                if not quick and trial==0:
                    from benchmarks.inference_cases import Job,wait_busy,stop_job
                    job=Job()
                    try:
                        state=wait_busy(runtime,job,min_decoded=1,timeout=60)
                        result['stop_current_app_thinking_off']=stop_job(runtime,job,state,timeout=15)
                    finally:
                        job.cancelled.set();job.thread.join(timeout=5)
                    ready=probe(runtime.base,cases()[0],sampling={'max_tokens':1024,
                        'chat_template_kwargs':{'enable_thinking':candidate and thinking}})
                    result['recovery']=ready
                    if ready['answer'].strip()!='READY' or ready['finish_reason']=='length':
                        raise RuntimeError('Recovery did not return READY')
                    result['speech']=speech_smoke(runtime)
                result['status']='complete'
            except BaseException as exc:
                result['status']='failed';result['error']=f'{type(exc).__name__}: {exc}'
                raise
            finally:
                try:result['shutdown']=runtime.stop()
                finally:result['resources']=runtime.summary();save()
                reason=result['resources'].get('guard_stop_reason')
                if reason and result['status']=='complete':
                    result['status']='failed';result['error']=reason;save()
                    raise RuntimeError(reason)


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets',type=Path,default=ROOT/'.native-runtime/dory/assets')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--quick',action='store_true',help='Only2-loop per-loop native readiness; not a comparison')
    parser.add_argument('--trials',type=int,choices=(1,3),default=3)
    parser.add_argument('--thinking',choices=('on','off'),default='on',help='Dory template mode; off matches the current app, on matches card reference')
    args=parser.parse_args();path=args.output
    if path.exists():raise RuntimeError('Preserve prior evidence; choose a fresh output')
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):
        raise RuntimeError('Stop the selected model first; this runner never stops an existing app model')
    manifest=json.loads(PROVENANCE.read_text());asset=args.assets/manifest['file']
    manifest=verify_asset(asset)
    report={'status':'running','groups':[],'provenance':manifest,
        'installed_model':gemma.TARGET.name,'installed_context':gemma.PROFILE.context,
        'dory_context':4096,'long_context_rows':120,'cpu_only':gemma.CPU_ONLY,
        'thinking':'Gemma off; Dory '+args.thinking+'; controls/voice exercise current app off',
        'sampling':'temperature0/seed42; model-specific defaults otherwise;1024total output budget',
        'cpu_calibration':calibrate_cpu()}
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2))
    began=time.monotonic()
    try:
        if args.quick:
            group('dory',asset,2,'per_loop',0,report,path,quick=True,thinking=args.thinking=='on')
        else:
            settings=[('installed',0,'none')]+[('dory',n,m) for n in (1,2,4) for m in ('per_loop','last_loop')]
            for trial in range(args.trials):
                # Rotate fresh-process order; do not compare a cold baseline with a warm candidate.
                ordered=settings[trial:]+settings[:trial]
                for name,loops,mode in ordered:
                    group(name,asset,loops,mode,trial,report,path,thinking=args.thinking=='on')
        report['status']='complete'
    except BaseException as exc:
        report['status']='failed';report['error']=f'{type(exc).__name__}: {exc}'
        raise
    finally:
        report['elapsed_seconds']=time.monotonic()-began
        path.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
