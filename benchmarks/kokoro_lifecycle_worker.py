"""Fresh-process ownership control or actual cached MLX lifecycle sample."""

import base64
import contextlib
import gc
import hashlib
import io
import json
import os
import resource
import subprocess
import sys
import time
import tracemalloc
from types import ModuleType, SimpleNamespace
import weakref
import wave
from uuid import uuid4
from unittest.mock import patch

from benchmarks.inference_runtime import ROOT, footprint

BASELINE = 'ac2eff1'
SENTENCE = 'Please keep the meeting at three thirty.'


def load_voice(version: str):
    source = (subprocess.check_output(['git', 'show', f'{BASELINE}:voice_engine.py'])
              if version == 'baseline' else (ROOT/'voice_engine.py').read_bytes())
    module = ModuleType('lifecycle_voice')
    module.__file__ = str(ROOT/'voice_engine.py')
    exec(compile(source, module.__file__, 'exec'), module.__dict__)
    return module.KokoroVoice, hashlib.sha256(source).hexdigest()


class AllocationControl:
    """8MiB touched allocation, not an actual ONNX model or inference session."""
    def __init__(self):
        self.payload = bytearray(8*1024**2)
        self.voices = SimpleNamespace(close=lambda: None)


def measure(kind: str, version: str) -> dict:
    Voice, source_hash = load_voice(version)
    rows=[];references=[];model_references=[]
    audio_store=ROOT/'.native-runtime/kokoro-lifecycle'/uuid4().hex
    if kind != 'control': audio_store.mkdir(parents=True)
    gc.collect()
    before=footprint(os.getpid())
    if kind == 'control': tracemalloc.start()
    for cycle in range(16 if kind == 'control' else 3):
        began=time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            if kind == 'control':
                with patch.dict(os.environ, {'KOKORO_RUNTIME': 'onnx'}), \
                     patch.object(Voice, '_start_onnx', lambda v:setattr(v, 'engine', AllocationControl())):
                    voice=Voice(voice='af_bella', speed=1.2)
                model_references.append(weakref.ref(voice.engine))
            else:
                os.environ['KOKORO_RUNTIME']='mlx'
                voice=Voice(voice='af_bella', speed=1.2)
        loaded=time.perf_counter()
        row=dict(cycle=cycle,load_ms=(loaded-began)*1000)
        try:
            if kind != 'control':
                row['worker_ready_memory']=footprint(voice.worker.pid)
                row['audio']=[]
                for _ in range(2):
                    started=time.perf_counter()
                    with contextlib.redirect_stdout(io.StringIO()):
                        audio=base64.b64decode(voice.speak(SENTENCE, return_audio=True), validate=True)
                    assert audio[:4] == b'RIFF' and audio[8:12] == b'WAVE'
                    path=audio_store/f'{cycle}-{len(row["audio"])}.wav'
                    path.write_bytes(audio)
                    with wave.open(io.BytesIO(audio), 'rb') as wav:
                        shape=[wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes()]
                    row['audio'].append(dict(ms=(time.perf_counter()-started)*1000,
                        bytes=len(audio),sha256=hashlib.sha256(audio).hexdigest(),
                        wav_shape=shape,path=str(path.relative_to(ROOT))))
        finally:
            started=time.perf_counter();voice.close()
            row['close_ms']=(time.perf_counter()-started)*1000
        if kind != 'control':
            row['worker_exited']=voice.worker.poll() is not None
            row['handles_closed']=all(s.closed for s in (voice.worker.stdin,voice.worker.stdout,voice.worker_log))
            assert row['worker_exited'] and row['handles_closed']
        references.append(weakref.ref(voice));del voice;gc.collect()
        rows.append(row)
    current,peak=tracemalloc.get_traced_memory() if kind == 'control' else (None,None)
    if kind == 'control': tracemalloc.stop()
    return dict(kind=kind,version=version,source_sha256=source_hash,rows=rows,
        closed_wrappers_alive=sum(ref() is not None for ref in references),
        control_models_alive=sum(ref() is not None for ref in model_references),
        traced_retained_bytes=current,traced_peak_bytes=peak,
        parent_before=before,parent_after=footprint(os.getpid()),
        parent_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        largest_child_peak_rss_bytes=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


if __name__ == '__main__':
    print(json.dumps(measure(*sys.argv[1:])), flush=True)
