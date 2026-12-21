"""Matched E2B PTQ/QAT trials at installed context/backend; no adoption."""

import argparse
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import time
from unittest.mock import patch

import local_gemma as gemma
from gemma_config import setting
from benchmarks.inference_runtime import Runtime,footprint,cpu_tick_seconds
from benchmarks.inference_cases import Job,recover,stop_job,wait_busy
from benchmarks.model_probe import FIXTURE,assess,probe


def cpu_total(memory):
    return memory['user_cpu_seconds']+memory['system_cpu_seconds']


def calibrate_cpu():
    before=footprint(os.getpid());start=time.process_time()
    while time.process_time()-start<.12:pass
    expected=time.process_time()-start
    measured=cpu_total(footprint(os.getpid()))-cpu_total(before)
    if abs(expected-measured)>expected*.1+.002:
        raise RuntimeError('Native CPU clock conversion failed calibration')
    return {'reference_seconds':expected,'native_seconds':measured,
            'mach_tick_seconds':cpu_tick_seconds()}


def cases():
    rows=json.loads(FIXTURE.read_text())['cases']
    for row in rows:
        if row.get('long_context'):
            # Explicit8K fixture variant; preserve receipt fact and expected output.
            row['long_context']=False
            content='Archive receipt: NORA-13.\n'+''.join(
                f'Ledger entry {i}: value seven; status checked.\n' for i in range(200))
            content+='\nReturn only JSON with key receipt, copying the archive receipt from the beginning.'
            row['messages']=[{'role':'user','content':content}]
    return rows


def speech_smoke(runtime):
    import base64,io,wave
    from concurrent.futures import ThreadPoolExecutor
    from voice.retention import acquire_voice,release_idle,warm_enabled,_POOL
    voice=acquire_voice(voice=setting('tts','voice'),speed=float(setting('tts','speed')))
    worker=voice.engine.worker;result={'expected_retention':warm_enabled()}
    try:
        voice.speak('Ready.',True)
        before=runtime.snapshot()
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(voice.speak,'Nora paid thirteen euros, not thirty. The meeting starts at three thirty.',True)
            case=next(row for row in cases() if row['id']=='arithmetic')
            result['chat']=probe(runtime.base,case)
            encoded=future.result(timeout=120)
        result['native_cpu_seconds']=cpu_total(runtime.snapshot()['process'])-cpu_total(before['process'])
        with wave.open(io.BytesIO(base64.b64decode(encoded,validate=True)),'rb') as wav:
            result['audio_shape']=[wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes()]
        if result['audio_shape'][:3]!=[1,2,24000] or not result['audio_shape'][3]:
            raise RuntimeError('Invalid Kokoro audio')
        result['voice_memory']=footprint(worker.pid if worker is not None else os.getpid())
        result['voice_memory_scope']='MLX child' if worker is not None else 'ONNX in benchmark process'
    finally:
        voice.close();result['retained_after_reply']=_POOL.idle is voice.engine;release_idle()
        result['cleaned_up']=(voice.engine.engine is None if worker is None else
            worker.poll() is not None and all(s.closed for s in (worker.stdin,worker.stdout,voice.engine.worker_log)))
    if not result['cleaned_up'] or result['retained_after_reply']!=result['expected_retention']:
        raise RuntimeError('Kokoro cleanup/retention mismatch')
    return result


def group(name,profile,index,report,path):
    result={'build':name,'trial':index,'status':'running','rows':[]}
    report['groups'].append(result)
    def save():path.write_text(json.dumps(report,indent=2)+'\n')
    save()
    with patch.multiple(gemma,PROFILE=profile,TARGET=profile.target,DRAFT=None,
                        MMPROJ=profile.directory/profile.projector):
        with Runtime(http_timeout=30) as runtime:
            try:
                result['load']=runtime.start()
                for case in cases():
                    if case.get('vision') and not result.get('vision_load'):
                        result['vision_load']=runtime.start(vision=True)
                    before=runtime.snapshot()
                    row=probe(runtime.base,case)
                    after=runtime.snapshot()
                    row['passed']=assess(case,row)
                    row['memory']=after
                    row['native_cpu_seconds']=cpu_total(after['process'])-cpu_total(before['process'])
                    row['cpu_percent_one_core']=row['native_cpu_seconds']/(row['wall_ms']/1000)*100
                    result['rows'].append(row);save()
                    print(name,index,case['id'],row['passed'],round(row['wall_ms']),flush=True)
                if index==0:
                    runtime.start();job=Job()
                    try:
                        state=wait_busy(runtime,job,min_decoded=1,timeout=60)
                        result['stop']=stop_job(runtime,job,state,timeout=15)
                        result['recovery']=recover()
                    finally:
                        job.cancelled.set();job.thread.join(timeout=5)
                    result['speech']=speech_smoke(runtime)
                result['status']='complete'
            except BaseException as exc:
                result['status']='failed';result['error']={'type':type(exc).__name__,'message':str(exc)}
                raise
            finally:
                try:result['shutdown']=runtime.stop()
                finally:result['resources']=runtime.summary();save()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--trials',type=int,default=3,choices=(1,3))
    args=parser.parse_args();path=args.output
    if path.exists():raise RuntimeError('Preserve prior results; choose a fresh output')
    if setting('installation','profile')!='small' or gemma.DRAFT is not None:
        raise RuntimeError('This comparison requires installed E2B without an MTP draft')
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):
        raise RuntimeError('Stop the selected model first; this benchmark never stops an existing app model')
    manifest=json.loads((args.assets.parent/'provenance.json').read_text())
    for row in manifest['files']:
        asset=args.assets/row['rfilename'];digest=hashlib.sha256()
        with asset.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
        if asset.stat().st_size!=row['size'] or digest.hexdigest()!=row['lfs']['sha256']:
            raise RuntimeError('QAT artifact checksum mismatch')
    baseline=gemma.PROFILE
    candidate=dataclasses.replace(baseline,repo=manifest['repo'],directory=args.assets.resolve(),
        files=('gemma-4-E2B_q4_0-it.gguf','gemma-4-E2B-it-mmproj.gguf'),draft=None,
        projector='gemma-4-E2B-it-mmproj.gguf',revision=manifest['revision'],checksums=(),
        draft_build='',draft_checksum='')
    report={'status':'running','groups':[], 'context':baseline.context,'cpu_only':gemma.CPU_ONLY,
        'batch_size':int(setting('chat','batch_size')),'ubatch_size':int(setting('chat','ubatch_size')),
        'ram_bytes':int(setting('hardware','memory_bytes')),'cpu_calibration':calibrate_cpu(),
        'fixture_sha256':hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),'long_context_rows':200,
        'builds':{'installed':baseline.target.name,'qat':candidate.target.name},
        'limits':'Matched E2B delivered builds, not isolated training causality. Three fresh native processes per build, rotating order. Installed context/backend/voice unchanged. CPU work excludes GPU/OS energy. Long-context fixture explicitly200rows for8K; strict failures/truncation preserved. No production config/adoption.'}
    path.parent.mkdir(parents=True,exist_ok=True)
    try:
        for index in range(args.trials):
            order=[('installed',baseline),('qat',candidate)]
            if index%2:order.reverse()
            for name,profile in order:group(name,profile,index,report,path)
        report['status']='complete'
    except BaseException:
        report['status']='failed';raise
    finally:path.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
