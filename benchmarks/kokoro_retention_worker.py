"""Speech-only retained/released workers; never changes the app's voice policy."""

import base64
import contextlib
import hashlib
import io
import json
import os
import resource
import sys
import threading
import time
import wave

from benchmarks.inference_runtime import footprint
from benchmarks.kokoro_lifecycle_worker import SENTENCE
from voice_engine import KokoroVoice

LONG = ('The meeting begins at three thirty. Nora will bring the agenda, and Laura will take notes. '
        'Please keep the amount at thirteen euros rather than thirty.')


class Trial:
    def __init__(self, mode: str):
        self.mode=mode;self.voice=None;self.processes=[]

    def load(self) -> None:
        if self.voice is None:
            self.event=threading.Event()
            self.voice=KokoroVoice(voice='af_bella',speed=1.2,cancelled=self.event)
            self.processes.append(self.voice.worker)

    def close(self) -> None:
        if self.voice is not None:
            self.voice.close()
            assert self.voice.worker.poll() is not None
            assert all(s.closed for s in (self.voice.worker.stdin,self.voice.worker.stdout,self.voice.worker_log))
            self.voice=None

    def memory(self) -> dict:
        return dict(worker=footprint(self.voice.worker.pid) if self.voice else {},
            parent=footprint(os.getpid()),pid=self.voice.worker.pid if self.voice else None)

    def turn(self, text: str) -> dict:
        began=time.perf_counter();self.load();ready=time.perf_counter()
        audio=base64.b64decode(self.voice.speak(text,return_audio=True),validate=True)
        received=time.perf_counter()
        with wave.open(io.BytesIO(audio),'rb') as wav:
            shape=[wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes()]
        assert shape[:3]==[1,2,24000] and shape[3]>0
        row=dict(text=text,load_ms=(ready-began)*1000,
            synthesis_ms=(received-ready)*1000,first_audio_ready_ms=(received-began)*1000,
            shape=shape,sha256=hashlib.sha256(audio).hexdigest(),after_synthesis=self.memory())
        began=time.perf_counter()
        if self.mode=='release': self.close()
        row['release_ms']=(time.perf_counter()-began)*1000
        return row

    def stop_and_recover(self) -> dict:
        self.load();self.voice.speak(SENTENCE,return_audio=True)
        done=threading.Event();errors=[]
        def action():
            try: self.voice.speak(LONG*12,return_audio=True)
            except BaseException as exc:
                errors.append(dict(type=type(exc).__name__,message=str(exc),
                    cancelled_when_raised=self.event.is_set()))
            finally: done.set()
        worker=threading.Thread(target=action,daemon=True);worker.start()
        time.sleep(.05)
        inflight=not done.is_set();began=time.perf_counter();self.event.set()
        self.voice.stop();worker.join(timeout=3)
        elapsed=(time.perf_counter()-began)*1000
        # Stop terminates the worker as well as setting the event. An EOF may
        # win that race; SpeechQueue suppresses errors only once cancelled.
        assert inflight and done.is_set() and len(errors)==1,(inflight,errors)
        error=errors[0]
        assert error['cancelled_when_raised'] and (error['type']=='InterruptedError' or
            error['type']=='RuntimeError' and error['message']=='MLX Kokoro worker exited unexpectedly'),error
        self.close()
        return dict(client_inflight_observed=inflight,stop_and_join_ms=elapsed,error=error,
            recovery=self.turn(SENTENCE))


def measure(mode: str) -> dict:
    if mode not in ('release','retain'): raise ValueError(mode)
    os.environ['KOKORO_RUNTIME']='mlx'
    trial=Trial(mode);rows=[];idle=[]
    try:
        for text in (SENTENCE,LONG,SENTENCE,LONG): rows.append(trial.turn(text))
        started=time.monotonic()
        for seconds in (0,1,5,15):
            time.sleep(max(0,seconds-(time.monotonic()-started)))
            idle.append(dict(seconds=time.monotonic()-started,**trial.memory()))
        after_idle=trial.turn(SENTENCE)
        cancellation=trial.stop_and_recover()
    finally: trial.close()
    assert all(process.poll() is not None for process in trial.processes)
    children=resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(mode=mode,voice='af_bella',speed=1.2,turns=rows,idle=idle,
        after_idle=after_idle,cancellation=cancellation,
        owned_processes=len(trial.processes),all_owned_exited=True,
        parent_after=footprint(os.getpid()),
        parent_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        largest_child_peak_rss_bytes=children.ru_maxrss,
        child_cpu_seconds=children.ru_utime+children.ru_stime,
        limits='First audio ready measures complete WAV availability for one sentence; not audible onset or chat generation. Idle intervals are15 seconds total, not hours. Process/charged memory excludes whole-app/OS-service accounting. Stop observes an in-flight client and process exit, not native kernel acknowledgement. Recovery recreates a stopped worker. No production cache policy is installed.')


if __name__ == '__main__':
    with contextlib.redirect_stdout(io.StringIO()): result=measure(sys.argv[1])
    print(json.dumps(result),flush=True)
