"""Real app routes/chat/voice Stop probe; isolated auth bypass, external guard."""

import base64
import io
import json
import threading
import time
from uuid import uuid4
import wave

from benchmarks.inference_cases import LONG
from benchmarks.inference_runtime import Runtime
from gemma_config import setting
from voice.retention import _POOL, release_idle
from web.app import app
from web import routes_chat


def wait(predicate,seconds=30):
    deadline=time.monotonic()+seconds
    while not predicate():
        if time.monotonic()>deadline:raise TimeoutError('App cancellation state did not settle')
        time.sleep(.01)


def events(response):
    for data in response.response:
        for line in data.decode().splitlines():
            if line.strip():yield json.loads(line)


def audio_shape(encoded):
    with wave.open(io.BytesIO(base64.b64decode(encoded,validate=True)),'rb') as wav:
        shape=[wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes()]
    assert shape[:3]==[1,2,24000] and shape[3]>0
    return shape


def run():
    from runtime_smoke import preflight
    preflight()
    report={'status':'running','scope':'Real app route/model/voice Stop and recovery; separate test session, no browser playback'}
    runtime=Runtime(http_timeout=30)
    app.config.update(TESTING=True,TEST_WEB_AUTH_BYPASS=True)
    client=app.test_client();control=app.test_client();response=None
    try:
        with runtime:
            report['load']=runtime.start()
            identifier=uuid4().hex
            assert len(LONG)<140 and not any(word in LONG.lower() for word in ('document','chapter','pdf'))
            payload={'prompt':LONG,'history':[],'voice':setting('tts','voice'),
                     'speed':1.1,'speak':True,'internet':False,'request_id':identifier}
            response=client.post('/api/chat',json=payload,buffered=False)
            assert response.status_code==200
            stream=events(response)
            for event in stream:
                assert event['type']!='error',event
                if event['type']=='audio':
                    report['initial_audio_shape']=audio_shape(event['data']);break
                assert event['type']!='done','Chat ended before active speech Stop'
            else:raise RuntimeError('No real speech audio before Stop')
            assert identifier in routes_chat._active
            assert routes_chat._active[identifier][2] is None,'Probe must not create persistent tasks'
            report['native_busy_before_stop']=any(x['is_processing'] for x in runtime.get('/slots'))
            duplicate=control.post('/api/chat',json=dict(payload,prompt='Synthetic duplicate'))
            assert duplicate.status_code==409
            began=time.monotonic()
            stopped=control.post('/api/chat/stop',json={'request_id':identifier})
            report['stop_api_ms']=(time.monotonic()-began)*1000
            assert stopped.status_code==200 and stopped.get_json()=={'stopped':True}
            remaining=[event['type'] for event in stream]
            assert 'stopped' in remaining and 'done' not in remaining
            response.close();response=None
            wait(lambda:identifier not in routes_chat._active)
            wait(lambda:not any(x['is_processing'] for x in runtime.get('/slots')))
            report['native_idle_and_worker_settled_ms']=(time.monotonic()-began)*1000
            wait(lambda:_POOL.active is None)
            report['cancelled_voice_released']=_POOL.idle is None
            assert report['cancelled_voice_released']
            report['queued_audio_received_after_stop']=remaining.count('audio')
            fresh_id=uuid4().hex
            response=client.post('/api/chat',json=dict(payload,
                prompt='Repeat only: Recovery is ready.',request_id=fresh_id),buffered=False)
            recovered=[];completed=None
            for event in events(response):
                assert event['type']!='error',event
                if event['type']=='audio':recovered.append(audio_shape(event['data']))
                if event['type']=='done':completed=event.get('answer')
            response.close();response=None
            assert isinstance(completed,str) and completed.strip() and recovered
            report['recovery_audio_shapes']=recovered
            report['recovery_answer']=completed
            wait(lambda:fresh_id not in routes_chat._active)
            wait(lambda:_POOL.active is None)
            engine=_POOL.idle
            worker=engine.worker if engine is not None else None
            release_idle()
            report['voice_worker_exited']=worker is None or worker.poll() is not None
            assert report['voice_worker_exited']
            report['duplicate_request_rejected']=True
        if runtime.reason:raise RuntimeError(runtime.reason)
        report['status']='passed';return report
    except BaseException as error:
        report.update(status='failed',error_type=type(error).__name__,error=str(error));raise
    finally:
        if response is not None:response.close()
        release_idle();report['resources']=runtime.summary()
        (runtime.store/'app-cancellation.json').write_text(json.dumps(report,indent=2))


if __name__=='__main__':
    import argparse,contextlib
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label',nargs='?',choices=('run',))
    parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):result=run()
    print(json.dumps(result))
