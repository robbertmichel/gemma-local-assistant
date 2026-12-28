"""Explicit isolated Native audio feasibility; never enabled by app startup."""

import base64
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import threading
import wave

PROMPT=('Transcribe the speech in the audio. Return only the spoken words. '
        'If no words are spoken, return exactly SILENCE.')
REFERENCE='Nora paid seventeen euros, not seventy. The windows are closed, not open.'


def audio_message(data):
    if type(data) is not bytes or not 44<=len(data)<=1024**2:
        raise ValueError('Use a bounded PCM WAV fixture')
    try:
        with wave.open(io.BytesIO(data),'rb') as wav:
            if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getcomptype())!=(1,2,16000,'NONE'):
                raise ValueError('Use mono PCM16 at 16 kHz')
            count=wav.getnframes()
            if not 1<=count<=30*16000 or len(wav.readframes(count+1))!=count*2:
                raise ValueError('Empty, truncated or over-30-second fixture')
    except (wave.Error,EOFError) as error:
        raise ValueError('Invalid WAV fixture') from error
    return {'role':'user','content':[
        {'type':'input_audio','input_audio':{'format':'wav',
            'data':base64.b64encode(data).decode('ascii')}},
        {'type':'text','text':PROMPT}]}


def normalized(text):
    if type(text) is not str:raise ValueError('Transcript must be text')
    # Frozen diagnostic only: case/punctuation and these two numeric spellings.
    names={'17':'seventeen','70':'seventy'}
    return [names.get(token,token) for token in re.findall(r'[a-z]+|\d+',text.casefold())]


def assess(row,reference):
    complete=(row.get('finish_reason')=='stop' and not row.get('hidden_reasoning')
              and not row.get('tool_calls'))
    answer=row.get('answer')
    if type(answer) is not str:raise ValueError('Missing transcript')
    return {'complete':complete,'raw_exact':complete and answer.strip()==reference,
            'normalized_exact':complete and normalized(answer)==normalized(reference)}


def transcribe(runtime,identifier,data):
    from benchmarks.model_probe import probe
    cancelled=threading.Event();timer=threading.Timer(90,cancelled.set)
    timer.start()
    try:
        return probe(runtime.base,{'id':identifier,'messages':[audio_message(data)]},
                     sampling={'max_tokens':160},cancelled=cancelled)
    finally:timer.cancel();timer.join(timeout=1)


def prepare(directory):
    from benchmarks.coding_bundle_v2 import digest
    from gemma_config import setting
    from voice.retention import acquire_voice,release_idle
    directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    silence=directory/'silence.wav'
    with wave.open(str(silence),'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(16000)
        wav.writeframes(bytes(32000))
    voice=acquire_voice();engine=voice.engine
    try:encoded=voice.speak(REFERENCE,True)
    finally:voice.close();release_idle()
    if engine.worker is not None and engine.worker.poll() is None:
        raise RuntimeError('Fixture Kokoro worker cleanup not confirmed')
    original=directory/'kokoro-source.wav';original.write_bytes(base64.b64decode(encoded,validate=True))
    ffmpeg=shutil.which('ffmpeg')
    if ffmpeg is None:raise RuntimeError('Installed FFmpeg required; no download')
    speech=directory/'speech.wav'
    subprocess.run([ffmpeg,'-nostdin','-v','error','-n','-i',str(original),
        '-ar','16000','-ac','1','-c:a','pcm_s16le',str(speech)],
        check=True,capture_output=True,timeout=30)
    for path in (silence,speech):audio_message(path.read_bytes())
    manifest={'version':1,'prompt':PROMPT,'reference':REFERENCE,
        'normalization':'lowercase alphanumeric tokens; 17/seventeen and 70/seventy only',
        'fixtures':{p.name:digest(p) for p in (silence,speech,original)},
        'voice':setting('tts','voice'),'speed':setting('tts','speed'),
        'speaker_split':'Synthetic Kokoro only; no real held-out speaker or recording.',
        'quality_release_qualified':False}
    (directory/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


def run(directory):
    import time
    from unittest.mock import patch
    import local_gemma as gemma
    from inference_backends.routing import resident
    from benchmarks.coding_bundle_v2 import digest
    from benchmarks.inference_runtime import Runtime
    from benchmarks.programming_trial import quiet
    from benchmarks.source_revision_trial import reply
    if resident(gemma) is not None or gemma._healthy():
        raise RuntimeError('Exclusive controller must release the original worker first')
    output=directory/'result.json'
    if output.exists():raise ValueError('Keep earlier trial evidence')
    original=gemma._server_command
    def command(*,vision=False):return original(vision=True)
    report={'status':'failed','model':gemma.TARGET.name,'context':gemma.PROFILE.context,
        'thinking':False,'fixture':None,'cases':[],
        'quality_release_qualified':False,'source_sha256':digest(Path(__file__))}
    runtime=Runtime(http_timeout=30,deadline_seconds=600)
    try:
        manifest=prepare(directory/'fixtures');report['fixture']=manifest
        with patch.object(gemma,'DRAFT',None),patch.object(gemma,'_server_command',command),runtime:
            try:
                report['load']=runtime.start(vision=True)
                props=runtime.get('/props');report['modalities']=props.get('modalities')
                if props.get('modalities',{}).get('audio') is not True:
                    raise RuntimeError('Actual native server does not advertise audio input')
                for name,reference in [('silence','SILENCE'),('speech',REFERENCE)]:
                    path=directory/'fixtures'/(name+'.wav')
                    if digest(path)!=manifest['fixtures'][path.name]:raise ValueError('Frozen WAV changed')
                    before=runtime.snapshot();row=transcribe(runtime,name,path.read_bytes())
                    row['assessment']=assess(row,reference)
                    row['before']=before;row['after']=runtime.snapshot()
                    report['cases'].append(row)
                    output.write_text(json.dumps(report,indent=2)+'\n')
                malformed=audio_message((directory/'fixtures/silence.wav').read_bytes())
                malformed['content'][0]['input_audio']['data']=base64.b64encode(b'not a WAV').decode()
                try:
                    with gemma._request('/v1/chat/completions',{'messages':[malformed],
                            'stream':False,'max_tokens':16,'chat_template_kwargs':{'enable_thinking':False}},
                            timeout=10) as response:
                        report['malformed_http_status']=response.status;response.read(2048)
                except gemma.ResponseError as error:report['malformed_http_status']=error.status_code
                report['malformed_rejected']=report['malformed_http_status'] in (400,422)
                stop=audio_message((directory/'fixtures/speech.wav').read_bytes())
                stop['content'][1]['text']='Count from one to five hundred, one number per line.'
                report['stop']=reply(runtime,[stop],cancel_on_content=True)
                if report['stop']['cancellation_to_return_ms'] is None:
                    raise RuntimeError('No active cancellation observed')
                began=time.monotonic();quiet(runtime)
                report['post_stop_idle_ms']=(time.monotonic()-began)*1000
                report['recovery']=transcribe(runtime,'recovery',(directory/'fixtures/silence.wav').read_bytes())
                report['recovery']['assessment']=assess(report['recovery'],'SILENCE')
                report['component_acceptance_passed']=(report['malformed_rejected'] and
                    report['recovery']['assessment']['normalized_exact'] and
                    all(row['assessment']['normalized_exact'] for row in report['cases']))
                report['status']='complete'
            finally:
                report['shutdown']=runtime.stop();report['resources']=runtime.summary()
        if runtime.reason:raise RuntimeError(runtime.reason)
    except BaseException as error:
        report.update(status='failed',error_type=type(error).__name__,error=str(error)[:250]);raise
    finally:output.write_text(json.dumps(report,indent=2)+'\n')
