"""Exercise existing browser/CLI small-model contracts without a microphone."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch

from benchmarks.checker_comparison import signature

ROOT=Path(__file__).resolve().parents[1]


def run() -> dict:
    import numpy as np
    import torch
    from web.app import app
    from web import routes_speech
    from ears_engine import EarsEngine
    torch.set_num_threads(4)
    audio=ROOT/'.native-runtime/checker-scenarios/name_nora.wav'
    output=dict(browser=[],limits='Functional checks, not timing samples. Existing Python small, one model reused across browser requests and CLI. Synthetic saved speech; only microphone InputStream and duplicate model construction are substituted. No hardware capture, native integration or backend/default change.')
    with patch.dict(os.environ,{'GEMMA_STT_BACKEND':'whisper'}):
        client=app.test_client()
        for _ in range(2):
            reply=client.post('/api/transcribe',data={'audio':(io.BytesIO(audio.read_bytes()),'fixture.wav')})
            assert reply.status_code==200 and reply.json['text'].strip(),reply.json
            output['browser'].append(dict(status=reply.status_code,signature=signature(reply.json['text']),timings=reply.json['timings']))
        assert output['browser'][0]['timings']['cold_model']
        assert not output['browser'][1]['timings']['cold_model']
        result=subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(audio),'-ar','16000',
            '-ac','1','-f','f32le','-'],capture_output=True,check=True,timeout=30)
        samples=np.frombuffer(result.stdout,dtype='<f4')
        samples=np.pad(samples,(0,32000+(-len(samples))%1600))
        blocks=iter(samples.reshape(-1,1600,1))
        class RecordedInput:
            def __enter__(self): return self
            def __exit__(self,*_): return False
            def read(self,_count): return next(blocks),False
        with patch('ears_engine.whisper.load_model',return_value=routes_speech._model), \
             patch('ears_engine.sd.InputStream',return_value=RecordedInput()), \
             contextlib.redirect_stdout(io.StringIO()):
            ears=EarsEngine('small');text=ears.listen(max_duration=10)
        assert text.strip()
        output['cli']=dict(nonempty=True,signature=signature(text),matches_browser=signature(text)==output['browser'][0]['signature'])
    return output


if __name__=='__main__':
    result=run()
    (ROOT/'benchmarks/legacy-small-integration.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
