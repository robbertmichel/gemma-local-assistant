"""Qualify confidence-aware small requests against the explicit Python path."""

import argparse
import array
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import resource
import subprocess
import sys
import tempfile
import time
import wave

from benchmarks.asr_accuracy import assess
from benchmarks.checker_comparison import signature
from voice.transcription import wake_text
from voice.wake_word import command_after_wake

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'benchmarks/native-small-results.json'


def child(backend: str, audio: Path, reference: str) -> dict:
    os.environ['GEMMA_WHISPER_SMALL_BACKEND']=backend
    began=time.perf_counter()
    if backend=='python':
        import torch
        torch.set_num_threads(4)
    from voice.small_transcription import load_transcriber
    model=load_transcriber();ready=time.perf_counter();rows=[]
    for mode in ('dictation','wake'):
        options={'fp16':False}
        if mode=='wake': options.update(initial_prompt='Hey Gemma. Bye Gemma.',temperature=0,
            condition_on_previous_text=False)
        started=time.perf_counter();result=model.transcribe(str(audio),**options)
        elapsed=(time.perf_counter()-started)*1000
        filtered=wake_text(result)
        row=dict(mode=mode,request_ms=elapsed,nonempty=bool(result['text'].strip()),
            wake_nonempty=bool(filtered),wake_prefix_accepted=command_after_wake(filtered) is not None,
            signature=signature(result['text']),timings=result.get('timings'),
            helper_peak_rss_bytes=result.get('helper_peak_rss_bytes'),
            confidence=[{key:s.get(key) for key in ('no_speech_prob','avg_logprob','compression_ratio')} for s in result['segments']])
        if reference: row['script_distance']=assess(reference,result['text'],script_formats=True)
        rows.append(row)
    return dict(backend=backend,ready_ms=(ready-began)*1000,requests=rows,
        total_work_ms=(time.perf_counter()-began)*1000,
        process_peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2,
        largest_child_peak_rss_mib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1024**2,
        torch_imported='torch' in sys.modules,whisper_imported='whisper' in sys.modules)


def run() -> None:
    if OUTPUT.exists(): raise RuntimeError('Archive prior native-small results before rerun')
    from voice.small_transcription import available
    if not available(): raise RuntimeError('Build native small explicitly before this benchmark')
    reference=(ROOT/'benchmarks/owner-english-reference.txt').read_text()
    builds=json.loads((ROOT/'.native-runtime/builds.json').read_text())
    from voice.build_native_checker import SMALL_MODEL
    assets={}
    for label,path in [('native_weights',SMALL_MODEL),('python_weights',Path.home()/'.cache/whisper/small.pt')]:
        with path.open('rb') as stream: assets[label]=hashlib.file_digest(stream,'sha256').hexdigest()
    report=dict(platform=platform.platform(),native_build=builds['whisper-small'],runs=[],status='running',
        assets_sha256=assets,
        limits='Three fresh processes per backend/case, one reviewed dictation then one wake request. Python retains model/default dictation fallback; native reloads and releases model each request, greedy CPU/no previous context. Four CPU threads. Native F16 vs Python FP32; native text-token logprob is not identical to Python avg_logprob. Scripts are not independently heard references. Component RSS peaks are not summed or whole-app physical memory. No capture/playback/download.')
    with tempfile.TemporaryDirectory(prefix='gemma-small-confidence-') as name:
        folder=Path(name)
        source=ROOT/'web/data/asr-tests/kokoro-full-reference.wav'
        wake=folder/'wake.wav'
        subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(source),'-t','7','-ar','16000','-ac','1',str(wake)],check=True,timeout=30)
        for variant in ('silence','noise'):
            rng=random.Random(42)
            pcm=array.array('h',(round(rng.gauss(0,200)) if variant=='noise' else 0 for _ in range(48000)))
            with wave.open(str(folder/(variant+'.wav')),'wb') as audio:
                audio.setparams((1,2,16000,0,'NONE','not compressed'));audio.writeframes(pcm.tobytes())
        cases=[('owner',ROOT/'web/data/asr-tests/owner-1x_lvguh.webm','\n\n'.join(reference.split('\n\n')[:3])),
            ('kokoro',source,reference),('wake',wake,''),('silence',folder/'silence.wav',''),('noise',folder/'noise.wav','')]
        report['inputs']=[dict(case=case,audio_sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for case,path,_ in cases]
        try:
            for trial in range(3):
                for case,path,text in cases:
                    ref=folder/'reference.txt';ref.write_text(text)
                    for backend in ('cpp','python') if trial%2==0 else ('python','cpp'):
                        began=time.perf_counter()
                        reply=subprocess.run([sys.executable,'-m','benchmarks.native_small','--child',backend,
                            '--audio',str(path),'--reference',str(ref)],capture_output=True,text=True,check=True,timeout=240)
                        row=json.loads(reply.stdout);row.update(trial=trial,case=case,full_process_ms=(time.perf_counter()-began)*1000)
                        report['runs'].append(row)
                        OUTPUT.write_text(json.dumps(report,indent=2)+'\n')
                        print(trial,case,backend,round(row['full_process_ms']),flush=True)
            for row in report['runs']:
                wake_result=row['requests'][1]
                if row['case'] in ('silence','noise'): assert not wake_result['wake_nonempty'],row
                else: assert wake_result['wake_nonempty'],row
                if row['case']=='wake': assert wake_result['wake_prefix_accepted'],row
                if row['backend']=='cpp': assert not row['torch_imported'] and not row['whisper_imported']
            report['status']='complete'
        except BaseException as exc:
            report.update(status='failed',error=repr(exc));raise
        finally: OUTPUT.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child',choices=('cpp','python'));parser.add_argument('--audio',type=Path);parser.add_argument('--reference',type=Path)
    args=parser.parse_args()
    if args.child: print(json.dumps(child(args.child,args.audio,args.reference.read_text())))
    else: run()
