"""Real ONNX queue/Stop controls; run via kokoro_lifecycle.sample, no playback.

The cancel_to_native_finish_ms field is an upper bound measured at waiter cleanup,
including the concurrent chat request, not an instrumented native-kernel duration.
"""
import base64,contextlib,io,json,threading,time,wave
from voice.retention import _POOL,release_idle
from web.chat import SpeechQueue

def wait(predicate,seconds=120):
    end=time.monotonic()+seconds
    while not predicate():
        if time.monotonic()>end:raise TimeoutError('ONNX acceptance wait expired')
        time.sleep(.01)

def run():
    from gemma_config import setting
    import local_gemma as gemma
    if setting('tts','runtime','KOKORO_RUNTIME').lower()!='onnx':
        raise ValueError('This probe requires the installed ONNX speech backend')
    if not gemma._healthy() or gemma._managed_pid(vision=False) is None:
        raise RuntimeError('Start the selected text model before the ONNX overlap probe')
    entered=threading.Event();calls=[];audio=[];errors=[];report={}
    old_profile=threading.getprofile()
    def trace(frame,event,arg):
        if (event=='call' and frame.f_code.co_name=='create'
                and frame.f_globals.get('__name__','').startswith('kokoro_onnx')):
            calls.append(threading.get_ident());entered.set()
    queue=SpeechQueue('af_bella',True,1.1,on_audio=audio.append,on_error=errors.append)
    fresh=None
    try:
        threading.setprofile(trace)
        queue.prime();wait(lambda:queue.engine is not None)
        lease=queue.engine
        assert lease.engine.onnx
        queue.add('Nora paid thirteen euros. The windows are closed, not open. '*10)
        queue.add('This queued sentence must never be spoken.')
        assert entered.wait(120),'Actual ONNX create was not observed'
        assert not queue.jobs[0].done(),'Synthesis finished before Stop'
        began=time.monotonic();queue.cancel()
        report['cancel_return_ms']=(time.monotonic()-began)*1000
        report['disposal_deferred']=_POOL.active is lease and lease.engine.engine is not None
        assert report['disposal_deferred']
        fresh=SpeechQueue('af_bella',True,1.1,on_audio=audio.append,on_error=errors.append)
        fresh.prime();time.sleep(.02)
        report['new_lease_waited']=fresh.engine is None and _POOL.active is lease
        assert report['new_lease_waited']
        report['synthesis_active_before_chat']=not queue.jobs[0].done()
        from benchmarks.inference_cases import recover
        import local_gemma as gemma
        answer=recover()
        report['chat_answer']=answer['answer'];report['chat_ms']=answer['ms']
        report['chat_model']=gemma.TARGET.name
        assert answer['answer']=='READY'
        wait(lambda:queue.jobs[0].done());queue.close()
        report['cancel_to_native_finish_ms']=(time.monotonic()-began)*1000
        report['queued_job_cancelled']=queue.jobs[1].cancelled()
        report['cancelled_audio_count']=len(audio)
        report['old_engine_closed']=lease.engine.engine is None
        assert report['queued_job_cancelled'] and not audio and not errors
        assert report['old_engine_closed']
        threading.setprofile(old_profile)
        wait(lambda:fresh.engine is not None)
        fresh.add('Recovery is ready.');fresh.close()
        assert len(audio)==1 and not errors
        with wave.open(io.BytesIO(base64.b64decode(audio[0],validate=True)),'rb') as wav:
            report['recovery_audio_shape']=[wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes()]
        assert report['recovery_audio_shape'][:3]==[1,2,24000] and report['recovery_audio_shape'][3]>0
        release_idle();assert fresh.engine.engine.engine is None
        report['status']='passed';return report
    finally:
        threading.setprofile(old_profile);queue.cancel();queue.close()
        if fresh is not None:fresh.cancel();fresh.close()
        release_idle()

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label',nargs='?',choices=('run',))
    parser.parse_args()
    with contextlib.redirect_stdout(io.StringIO()):result=run()
    print(json.dumps(result))
