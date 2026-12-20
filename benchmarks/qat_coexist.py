"""One speech/model overlap smoke per stack; no playback or app reconfiguration."""

import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
from unittest.mock import patch
import wave

import local_gemma as gemma
from benchmarks.inference_runtime import Runtime, footprint
from benchmarks.model_probe import FIXTURE, probe
from benchmarks.qat_compare import QAT
from model_profiles import MEDIUM
from voice.retention import acquire_voice, release_idle


def main():
    path=Path('benchmarks/qat-coexist.json')
    if path.exists():raise RuntimeError('Preserve prior coexistence result')
    if any(gemma._managed_pid(p.target) for p in gemma.PROFILES.values()):raise RuntimeError('Quit Gemma first')
    case=next(c for c in json.loads(FIXTURE.read_text())['cases'] if c['id']=='arithmetic')
    report={'groups':[],'limits':'One overlap smoke per stack, same retained Bella1.2 worker; not controlled full-app/browser/energy or audible-onset measurement.'}
    voice=acquire_voice(voice='af_bella',speed=1.2)
    worker=voice.engine.worker
    try:
        voice.speak('Ready.',return_audio=True)
        for name,profile in (('q5',MEDIUM),('qat',QAT)):
            group={'model':name};report['groups'].append(group)
            with patch.multiple(gemma,PROFILE=profile,TARGET=profile.target,
                DRAFT=profile.directory/profile.draft,MMPROJ=profile.directory/profile.projector):
                with Runtime() as runtime:
                    try:
                        group['load']=runtime.start()
                        with ThreadPoolExecutor(max_workers=1) as pool:
                            speech=pool.submit(voice.speak,'Nora paid thirteen euros, not thirty. The meeting begins at three thirty.',True)
                            group['chat']=probe(runtime.base,case)
                            encoded=speech.result(timeout=120)
                        with wave.open(io.BytesIO(base64.b64decode(encoded,validate=True)),'rb') as wav:
                            group['audio_shape']=[wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes()]
                        assert group['audio_shape'][:3]==[1,2,24000] and group['audio_shape'][3]>0
                        group['speech_worker']=dict(pid=worker.pid,**footprint(worker.pid))
                    except BaseException as exc:
                        group['error']={'type':type(exc).__name__,'message':str(exc)};raise
                    finally:
                        try:group['shutdown']=runtime.stop()
                        finally:
                            group['resources']=runtime.summary()
                            path.write_text(json.dumps(report,indent=2)+'\n')
        report['status']='passed'
    finally:
        voice.close();release_idle()
        report['speech_worker_reaped']=worker.poll() is not None
        report['speech_handles_closed']=all(s.closed for s in (worker.stdin,worker.stdout,voice.engine.worker_log))
        path.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
