"""Matched two-request small-model controls; existing CPU assets only."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import random
import resource
import statistics
import subprocess
import sys
import tempfile
import time
import wave
import array

from benchmarks.asr_accuracy import assess
from benchmarks.checker_comparison import signature
from voice.transcription import wake_text

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'.native-runtime/whisper.cpp'
WEIGHTS = Path.home()/'.cache/whisper/small.pt'
MODEL = NATIVE/'models/gemma-small/ggml-model.bin'
BINARY = NATIVE/'build-cpu/bin/whisper-cli'
OUTPUT = ROOT/'benchmarks/legacy-small-results.json'


def sha(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def child(backend: str, audio: Path, reference: str | None) -> dict:
    began=time.perf_counter(); rows=[]
    if backend=='python':
        import torch
        import whisper
        imported=time.perf_counter();torch.set_num_threads(4)
        model=whisper.load_model(str(WEIGHTS),device='cpu')
        loaded=time.perf_counter()
        for _ in range(2):
            start=time.perf_counter()
            result=model.transcribe(str(audio),fp16=False,temperature=0,
                initial_prompt='Hey Gemma. Bye Gemma.',condition_on_previous_text=False,verbose=None)
            rows.append(dict(text=result['text'],request_ms=(time.perf_counter()-start)*1000,
                wake_nonempty=bool(wake_text(result)),confidence_fields_available=True))
        phases=dict(import_ms=(imported-began)*1000,load_ms=(loaded-imported)*1000)
    else:
        with tempfile.TemporaryDirectory(prefix='gemma-small-child-') as name:
            folder=Path(name);wav=folder/'audio.wav'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(audio),'-ar','16000',
                '-ac','1','-c:a','pcm_s16le',str(wav)],check=True,capture_output=True,timeout=30)
            normalized=time.perf_counter()
            command=[str(BINARY),'-m',str(MODEL),'-t','4','-ng','-nf','-bs','1','-bo','1',
                '-mc','0','-l','auto','--prompt','Hey Gemma. Bye Gemma.','-oj',
                '-f',str(wav),'-f',str(wav),'-of',str(folder/'first'),'-of',str(folder/'second')]
            reply=subprocess.run(command,capture_output=True,text=True,check=True,timeout=180)
            for name in ('first','second'):
                segments=json.loads((folder/(name+'.json')).read_text())['transcription']
                text=''.join(row['text'] for row in segments)
                rows.append(dict(text=text,wake_nonempty=bool(wake_text({'segments':segments})),
                    confidence_fields_available=all(all(key in s for key in ('no_speech_prob','avg_logprob','compression_ratio')) for s in segments) if segments else False))
            phases=dict(normalize_ms=(normalized-began)*1000,
                two_requests_with_load_ms=(time.perf_counter()-normalized)*1000,
                timing_log=[line for line in reply.stderr.splitlines() if 'whisper_print_timings:' in line])
    for row in rows:
        text=row.pop('text');row.update(nonempty=bool(text.strip()),signature=signature(text))
        if reference: row['script_distance']=assess(reference,text,script_formats=True)
    return dict(requests=rows,phases=phases,work_ms=(time.perf_counter()-began)*1000,
        process_peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2,
        largest_child_peak_rss_mib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1024**2)


def run() -> None:
    if OUTPUT.exists(): raise RuntimeError('Archive prior results before rerunning')
    for path in (WEIGHTS,MODEL,BINARY):
        if not path.is_file(): raise RuntimeError(f'Cached asset missing: {path}')
    reference=(ROOT/'benchmarks/owner-english-reference.txt').read_text()
    report=dict(platform=platform.platform(),threads=4,device='cpu',runs=[],status='running',
        assets={str(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p.name):sha(p) for p in (WEIGHTS,MODEL,BINARY)},
        upstream_revision=subprocess.check_output(['git','-C',str(NATIVE),'rev-parse','HEAD'],text=True).strip(),
        limits='Three fresh processes per backend/case, two same-audio requests per loaded process. Four CPU threads, greedy temperature0, auto language, wake vocabulary only, no previous context. Native converted F16 vs Python FP32; native CLI JSON lacks wake confidence and normalizes compressed input once; Python decodes WAV per request. Total wall includes startup/import/load/two requests; individual native warm request boundary unavailable. Component RSS peaks are not summed/whole-app memory. Script distance is not verified owner speech or independent TTS pronunciation. No microphone/playback/download or production change.')
    with tempfile.TemporaryDirectory(prefix='gemma-small-suite-') as name:
        folder=Path(name)
        for variant in ('silence','noise'):
            generator=random.Random(42)
            pcm=array.array('h',(round(generator.gauss(0,200)) if variant=='noise' else 0 for _ in range(48000)))
            with wave.open(str(folder/(variant+'.wav')),'wb') as audio:
                audio.setparams((1,2,16000,0,'NONE','not compressed'));audio.writeframes(pcm.tobytes())
        cases=[('owner',ROOT/'web/data/asr-tests/owner-1x_lvguh.webm','\n\n'.join(reference.split('\n\n')[:3])),
            ('kokoro',ROOT/'web/data/asr-tests/kokoro-full-reference.wav',reference),
            ('silence',folder/'silence.wav',None),('noise',folder/'noise.wav',None)]
        report['inputs']=[dict(case=case,audio_sha256=sha(audio),reference_sha256=hashlib.sha256(text.encode()).hexdigest() if text else None) for case,audio,text in cases]
        try:
            for trial in range(3):
                for case,audio,text in cases:
                    ref=folder/'reference.txt';ref.write_text(text or '')
                    for backend in (('python','native') if trial%2==0 else ('native','python')):
                        began=time.perf_counter()
                        reply=subprocess.run([sys.executable,'-m','benchmarks.legacy_small','--child',backend,
                            '--audio',str(audio),'--reference',str(ref)],capture_output=True,text=True,check=True,timeout=240)
                        row=json.loads(reply.stdout);row.update(backend=backend,case=case,trial=trial,
                            full_process_ms=(time.perf_counter()-began)*1000)
                        report['runs'].append(row)
                        OUTPUT.write_text(json.dumps(report,indent=2)+'\n')
                        print(trial,case,backend,round(row['full_process_ms']),flush=True)
            report['status']='complete'
        except BaseException as exc:
            report.update(status='failed',error=repr(exc));raise
        finally: OUTPUT.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child',choices=('python','native'))
    parser.add_argument('--audio',type=Path);parser.add_argument('--reference',type=Path)
    args=parser.parse_args()
    if args.child: print(json.dumps(child(args.child,args.audio,args.reference.read_text() or None)))
    else: run()
