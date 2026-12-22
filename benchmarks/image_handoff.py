"""Offline installed-model handoff probe; external process-tree guard required."""

import base64
import io
import json
import os
from pathlib import Path
import threading
import time
from unittest.mock import patch
import wave

import local_gemma as gemma
from benchmarks.inference_cases import recover
from benchmarks.inference_runtime import Runtime
from benchmarks.model_probe import CARD
from voice.retention import acquire_voice, release_idle, _POOL
from web import image_generation as images


def cancelled_review(runtime):
    event=threading.Event();done=threading.Event();result={}
    def action():
        try: result['answer']=images.review_image(CARD,'Read the card.','Read the card.',cancelled=event)
        except BaseException as error: result['error']=type(error).__name__
        finally: done.set()
    worker=threading.Thread(target=action,name='image-review-probe',daemon=True)
    worker.start();deadline=time.monotonic()+60
    try:
        while time.monotonic()<deadline:
            if any(row['is_processing'] for row in runtime.get('/slots')):break
            if done.is_set():raise RuntimeError('Review ended before busy state observed')
            time.sleep(.01)
        else:raise TimeoutError('Vision review did not become busy')
        began=time.monotonic();event.set()
        assert done.wait(10),'Review did not honour Stop'
        worker.join(timeout=1)
        result['client_stop_ms']=(time.monotonic()-began)*1000
        assert result.get('error')=='InterruptedError',result
        deadline=time.monotonic()+10
        while any(row['is_processing'] for row in runtime.get('/slots')):
            if time.monotonic()>deadline:raise TimeoutError('Vision slot remained busy')
            time.sleep(.01)
        result['native_idle_ms']=(time.monotonic()-began)*1000
        result['watcher_left']=any(t.name=='gemma-response-cancel' for t in threading.enumerate())
        assert not result['watcher_left']
        return result
    finally:
        event.set();worker.join(timeout=10)


def warm_voice():
    lease=acquire_voice(speed=1.1)
    try:
        audio=base64.b64decode(lease.speak('A blue square.',return_audio=True),validate=True)
        with wave.open(io.BytesIO(audio),'rb') as wav:
            assert wav.getnframes()>0
            frames=wav.getnframes()
        worker=lease.engine.worker
    finally:lease.close()
    assert _POOL.idle is not None,'This probe requires the installed warm-voice policy'
    return worker,frames


def run(path):
    if path.exists():raise ValueError('Preserve earlier trial')
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    assert images.WORKER.is_file(),'Install the image runtime first'
    report={'status':'running','model':gemma.TARGET.name,
            'scope':'Isolated production handoff paths; no authenticated browser or energy measurement'}
    runtime=Runtime(http_timeout=30)
    def save():path.write_text(json.dumps(report,indent=2)+'\n')
    save()
    try:
        with runtime:
            report['text_load']=runtime.start()
            voice,frames=warm_voice()
            report['warm_voice_frames']=frames
            report['phase']='image_handoff';save()
            events=[];store=runtime.store/'flux';store.mkdir()
            with patch.multiple(images,ROOT=store,IMAGES=store/'images'):
                began=time.monotonic()
                report['image_answer']=images.generate_image(
                    'A plain solid blue square on a white background, no lettering.',
                    [],events.append,threading.Event())
                report['image_seconds']=time.monotonic()-began
                outputs=list(images.IMAGES.glob('*.png'))
                assert len(outputs)==1,outputs
                # Pillow belongs to the installed image runtime, not the app.
                from subprocess import check_output
                validation = ('import json,sys;from PIL import Image;'
                              'im=Image.open(sys.argv[1]);size=im.size;im.verify();'
                              'print(json.dumps(list(size)))')
                report['image_size']=json.loads(check_output(
                    [str(images.WORKER.with_name('python')),'-c',validation,str(outputs[0])],
                    text=True,timeout=15))
                assert report['image_size']==[768,768]
                assert sum(e['type']=='generated_image' for e in events)==1
                assert 'couldn’t complete' not in report['image_answer']
            report['warm_voice_released_before_flux']=_POOL.idle is None and voice.poll() is not None
            assert report['warm_voice_released_before_flux']
            report['text_return']=runtime.start()
            report['image_recovery']=recover()
            report['vision_load']=runtime.start(vision=True)
            report['review_stop']=cancelled_review(runtime)
            report['text_after_stop']=runtime.start()
            report['stop_recovery']=recover()
            save()
        if runtime.reason:raise RuntimeError(runtime.reason)
        report['status']='passed'
    except BaseException as error:
        report.update(status='failed',error_type=type(error).__name__,error=str(error))
        raise
    finally:
        release_idle();report['resources']=runtime.summary();save()


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    run(parser.parse_args().output)
