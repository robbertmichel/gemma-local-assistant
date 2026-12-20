"""Exercise existing browser/CLI small-model contracts without a microphone."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch

from benchmarks.checker_comparison import signature
from voice.wake_word import command_after_wake

ROOT=Path(__file__).resolve().parents[1]


def run(backend: str = 'python', *, wake: bool = False, audio: Path | None = None) -> dict:
    import numpy as np
    from web.app import app
    from web import routes_speech
    from ears_engine import EarsEngine
    if backend=='python':
        import torch
        torch.set_num_threads(4)
    audio=audio or ROOT/'.native-runtime/checker-scenarios/name_nora.wav'
    output=dict(browser=[],limits='Functional checks, not timing samples. Existing Python small, one model reused across browser requests and CLI. Synthetic saved speech; only microphone InputStream and duplicate model construction are substituted. No hardware capture, native integration or backend/default change.')
    with patch.dict(os.environ,{'GEMMA_STT_BACKEND':'whisper','GEMMA_WHISPER_SMALL_BACKEND':backend}), patch.object(routes_speech,'_model',None):
        client=app.test_client()
        for _ in range(2):
            reply=client.post('/api/transcribe',data={'audio':(io.BytesIO(audio.read_bytes()),'fixture.wav'),'wake':'1' if wake else '0'})
            assert reply.status_code==200 and reply.json['text'].strip(),reply.json
            output['browser'].append(dict(status=reply.status_code,signature=signature(reply.json['text']),timings=reply.json['timings'],engine=reply.json.get('backend'),wake_prefix_accepted=command_after_wake(reply.json['text']) is not None))
        assert output['browser'][0]['timings']['cold_model']
        assert output['browser'][1]['timings']['cold_model']==(backend=='cpp')
        result=subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(audio),'-ar','16000',
            '-ac','1','-f','f32le','-'],capture_output=True,check=True,timeout=30)
        samples=np.frombuffer(result.stdout,dtype='<f4')
        samples=np.pad(samples,(0,32000+(-len(samples))%1600))
        blocks=iter(samples.reshape(-1,1600,1))
        class RecordedInput:
            def __enter__(self): return self
            def __exit__(self,*_): return False
            def read(self,_count): return next(blocks),False
        with patch('ears_engine.load_transcriber',return_value=routes_speech._model), \
             patch('ears_engine.sd.InputStream',return_value=RecordedInput()), \
             contextlib.redirect_stdout(io.StringIO()):
            ears=EarsEngine('small');text=ears.listen(max_duration=12,wake=wake)
        assert text.strip()
        output['cli']=dict(nonempty=True,signature=signature(text),wake_prefix_accepted=command_after_wake(text) is not None,matches_browser=signature(text)==output['browser'][0]['signature'])
    output.update(backend=backend,wake=wake,limits='Functional real recognizer/API/CLI checks with recorded input; only microphone InputStream and duplicate model construction substituted. Native reloads/releases model per request; Python retains it. No hardware capture or defaults changed by the probe.')
    return output


if __name__=='__main__':
    result=run()
    (ROOT/'benchmarks/legacy-small-integration.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
