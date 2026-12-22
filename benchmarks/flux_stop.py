"""Cancel actual installed FLUX after a denoising step; external guard required."""

import json
import os
from pathlib import Path
import subprocess
import threading
import time
from unittest.mock import patch

from benchmarks.inference_cases import recover
from benchmarks.inference_runtime import Runtime
from web import image_generation as images


def run(path):
    if path.exists():raise ValueError('Preserve earlier trial')
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    report={'status':'running','scope':'Actual FLUX denoising Stop; isolated production path'}
    runtime=Runtime(http_timeout=30);cancelled=threading.Event()
    done=threading.Event();events=[];workers=[];result={}
    original=subprocess.Popen
    def launch(command,*args,**kwargs):
        process=original(command,*args,**kwargs)
        if command[0]==str(images.WORKER):workers.append(process)
        return process
    def action():
        try:result['answer']=images.generate_image('A plain blue square, no lettering.',[],events.append,cancelled)
        except BaseException as error:result['error']=type(error).__name__
        finally:done.set()
    def save():path.write_text(json.dumps(report,indent=2)+'\n')
    save()
    try:
        with runtime:
            report['text_load']=runtime.start()
            store=runtime.store/'flux-stop';store.mkdir()
            worker=threading.Thread(target=action,name='actual-flux-stop',daemon=True)
            with patch.multiple(images,ROOT=store,IMAGES=store/'images'), \
                 patch.object(images.subprocess,'Popen',side_effect=launch):
                worker.start();deadline=time.monotonic()+120
                try:
                    while time.monotonic()<deadline:
                        log=store/'worker.log'
                        if log.exists() and '1/4' in log.read_text(errors='replace'):
                            assert len(workers)==1 and workers[0].poll() is None
                            report['denoising_observed']=True;save();break
                        if done.is_set():raise RuntimeError('Image task ended before denoising was observed')
                        time.sleep(.02)
                    else:raise TimeoutError('No FLUX denoising step observed')
                    began=time.monotonic();cancelled.set()
                    assert done.wait(10),'FLUX Stop did not return'
                    worker.join(timeout=1)
                    report['stop_ms']=(time.monotonic()-began)*1000
                    assert result.get('error')=='InterruptedError',result
                    report['worker_exited']=workers[0].poll() is not None
                    report['provisional_files_removed']=not list((store/'images').iterdir())
                    report['success_published']=any(e['type'] in {'generated_image','token'} for e in events)
                    assert report['worker_exited'] and report['provisional_files_removed']
                    assert not report['success_published']
                finally:
                    cancelled.set();worker.join(timeout=10)
            report['text_return']=runtime.start();report['recovery']=recover()
        if runtime.reason:raise RuntimeError(runtime.reason)
        report['status']='passed'
    except BaseException as error:
        report.update(status='failed',error_type=type(error).__name__,error=str(error));raise
    finally:report['resources']=runtime.summary();save()


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    run(parser.parse_args().output)
