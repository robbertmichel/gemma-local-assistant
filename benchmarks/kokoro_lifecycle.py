"""Bounded before/after ownership controls and actual MLX synthesis, no playback."""

import argparse
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time

from benchmarks.inference_runtime import ROOT, swap_bytes
from benchmarks.kokoro_lifecycle_worker import BASELINE, SENTENCE, load_voice
from benchmarks.kokoro_fidelity import compare, synthesis_source_unchanged

RESULT = ROOT/'benchmarks/kokoro-lifecycle-results.json'


def sample(kind: str, version: str | None, *, module='benchmarks.kokoro_lifecycle_worker') -> dict:
    before=swap_bytes();peak=before;started=time.monotonic();reason=None
    command=[sys.executable,'-m',module,kind]+([version] if version else [])
    process=subprocess.Popen(command,
        cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
    try:
        while True:
            peak=max(peak,swap_bytes())
            if peak-before>256*1024**2: reason='Host swap grew >256MiB'
            if time.monotonic()-started>600: reason='600-second deadline'
            if reason:
                os.killpg(process.pid,signal.SIGKILL)
                output,error=process.communicate(timeout=10)
                break
            try:
                output,error=process.communicate(timeout=.05)
                break
            except subprocess.TimeoutExpired: pass
        row=dict(kind=kind,version=version,returncode=process.returncode,
            swap_before=before,swap_peak=peak,swap_after=swap_bytes(),guard_reason=reason,
            elapsed_seconds=time.monotonic()-started,stderr=error[-6000:])
        if process.returncode==0 and reason is None: row['measurement']=json.loads(output)
        else: row['failure_output']=output[-2000:]
        return row
    finally:
        if process.poll() is None:
            os.killpg(process.pid,signal.SIGKILL)
            process.communicate(timeout=10)


def main(reuse_controls: Path | None = None) -> None:
    if RESULT.exists(): raise RuntimeError('Archive prior result before rerunning')
    report=dict(status='running',baseline=BASELINE,system=platform.platform(),
        python=sys.version,sentence=SENTENCE,voice='af_bella',speed=1.2,samples=[],
        limits='Three fresh processes per version/kind. Each control process makes16 8MiB synthetic ONNX allocations; not actual ONNX inference or Intel model memory. Each real process makes3 sequential MLX workers and2 identical synthesis calls per worker. No playback/download/model/profile change. Component memory and swap exclude whole-app/OS-service accounting; no energy or smaller-Mac qualification. Each owned process group has256MiB new-swap/600s guard; swap may overshoot.')
    if reuse_controls:
        prior=json.loads(reuse_controls.read_text())
        report['samples']=[s for s in prior['samples'] if s['kind']=='control']
        if len(report['samples'])!=6 or any(s['returncode'] or s['guard_reason'] for s in report['samples']):
            raise ValueError('Need six successful prior ownership controls')
        hashes={v:load_voice(v)[1] for v in ('baseline','fixed')}
        if prior['system']!=report['system'] or any(
                s['measurement']['source_sha256']!=hashes[s['version']] for s in report['samples']):
            raise ValueError('Prior controls must match this system and voice implementation')
        report['controls_reused_from']=str(reuse_controls)
    try:
        for trial in range(3):
            for kind in ('control','mlx'):
                if kind=='control' and reuse_controls: continue
                for version in (('baseline','fixed') if trial%2==0 else ('fixed','baseline')):
                    row=sample(kind,version);row['trial']=trial;report['samples'].append(row)
                    RESULT.write_text(json.dumps(report,indent=2)+'\n')
                    if row['returncode'] or row['guard_reason']: raise RuntimeError(str(row))
                    measured=row['measurement']
                    expected=0 if version=='fixed' else (16 if kind=='control' else 3)
                    assert measured['closed_wrappers_alive']==expected,measured
                    print(trial,kind,version,measured['closed_wrappers_alive'],flush=True)
        hashes={audio['sha256'] for s in report['samples'] if s['kind']=='mlx'
            for row in s['measurement']['rows'] for audio in row['audio']}
        report['audio_hashes']=sorted(hashes)
        report['audio_byte_identical']=len(hashes)==1
        report['pcm_comparison']=compare(report['samples'])
        report['synthesis_source_unchanged']=synthesis_source_unchanged()
        # Fixed in advance of the PCM rerun: <=32 PCM16 steps peak and
        # <=3.3 steps RMS, with identical shape. Bitwise equality already failed
        # on unchanged repeated MLX calls; keep that initial failure artifact.
        report['pcm_limits']=dict(max_abs_lsb=32,rms_lsb=3.3)
        if not report['synthesis_source_unchanged']: raise RuntimeError('Synthesis code changed')
        for group in ('within_worker','between_fresh_workers','between_versions'):
            value=report['pcm_comparison'][group]
            if value['max_abs_lsb']>32 or value['worst_rms_lsb']>3.3:
                raise RuntimeError(f'PCM numerical tolerance exceeded: {group}')
        report['status']='complete'
    except BaseException as exc:
        report.update(status='failed',error=repr(exc));raise
    finally: RESULT.write_text(json.dumps(report,indent=2)+'\n')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reuse-controls',type=Path)
    main(parser.parse_args().reuse_controls)
