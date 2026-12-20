"""Compare current release policy with one retained speech worker, no app edits."""

import hashlib
import json
import platform
import statistics
import subprocess

from benchmarks.inference_runtime import ROOT
from benchmarks.kokoro_lifecycle import sample

RESULT=ROOT/'benchmarks/kokoro-retention-results.json'


def summarize(samples: list[dict]) -> dict:
    result={}
    for mode in ('release','retain'):
        measured=[s['measurement'] for s in samples if s['kind']==mode]
        warm=[turn for m in measured for turn in m['turns'][1:]]
        idle=[m['idle'][-1] for m in measured]
        median=statistics.median
        result[mode]=dict(
            median_first_audio_ready_ms=median(m['turns'][0]['first_audio_ready_ms'] for m in measured),
            median_later_audio_ready_ms=median(t['first_audio_ready_ms'] for t in warm),
            median_after_idle_audio_ready_ms=median(m['after_idle']['first_audio_ready_ms'] for m in measured),
            median_idle_worker_rss_bytes=median(i['worker'].get('rss_bytes',0) for i in idle),
            median_idle_worker_charged_bytes=median(i['worker'].get('charged_bytes',0) for i in idle),
            median_parent_peak_rss_bytes=median(m['parent_peak_rss_bytes'] for m in measured),
            median_largest_child_peak_rss_bytes=median(m['largest_child_peak_rss_bytes'] for m in measured),
            median_stop_and_join_ms=median(m['cancellation']['stop_and_join_ms'] for m in measured),
            median_recovery_audio_ready_ms=median(m['cancellation']['recovery']['first_audio_ready_ms'] for m in measured),
            median_child_cpu_seconds=median(m['child_cpu_seconds'] for m in measured))
    return result


def main() -> None:
    if RESULT.exists(): raise RuntimeError('Archive prior result before rerunning')
    report=dict(status='running',samples=[],system=platform.platform(),
        revision=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        wrapper_sha256=hashlib.sha256((ROOT/'voice_engine.py').read_bytes()).hexdigest(),
        model_build_info=json.loads((ROOT/'models/kokoro-82m-v1.0-fp16/BUILD_INFO.json').read_text()),
        limits='Three fresh processes per policy in alternating order; actual MLX Bella/1.2, four sequential turns,15s idle, resume, in-flight Stop/recreate/recover. No app cache installed, playback/download/chat-model load or claim of waveform equivalence. Component memory and client Stop/process exit only; no whole-app/energy/8GB/Intel qualification. Host may have the owner app open.256MiB new-swap/600s per owned process-group guard.')
    try:
        for trial in range(3):
            for mode in (('release','retain') if trial%2==0 else ('retain','release')):
                row=sample(mode,None,module='benchmarks.kokoro_retention_worker')
                row['trial']=trial;report['samples'].append(row)
                RESULT.write_text(json.dumps(report,indent=2)+'\n')
                if row['returncode'] or row['guard_reason']: raise RuntimeError(str(row))
                assert row['measurement']['all_owned_exited']
                print(trial,mode,'cleaned',flush=True)
        report['summary']=summarize(report['samples']);report['status']='complete'
    except BaseException as exc:
        report.update(status='failed',error=repr(exc));raise
    finally: RESULT.write_text(json.dumps(report,indent=2)+'\n')


if __name__ == '__main__': main()
