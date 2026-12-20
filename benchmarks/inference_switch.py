"""Owned startup and queued runtime handoff cancellation; no FLUX loading."""

import threading
import time
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.inference_cases import Job,wait_busy,stop_job,recover


def startup_case(runtime) -> dict:
    runtime.stop();cancelled=threading.Event();done=threading.Event();result={}
    def action():
        try: runtime.start(cancelled=cancelled)
        except BaseException as exc: result['error']=type(exc).__name__
        finally: result['returned']=time.perf_counter();done.set()
    worker=threading.Thread(target=action,daemon=True);worker.start()
    deadline=time.monotonic()+10
    while gemma._process is None and not done.is_set() and time.monotonic()<deadline: time.sleep(.002)
    owned=gemma._process
    assert owned is not None
    began=time.perf_counter();cancelled.set();finished=done.wait(4)
    alive=owned.poll() is None
    result.update(client_return_ms=(result.get('returned',time.perf_counter())-began)*1000,
        finished=finished,owned_process_left_alive=alive,after_cancel=runtime.snapshot())
    runtime.stop();worker.join(timeout=3)
    assert finished and result['error']=='InterruptedError'
    result['cleanup_exited']=owned.poll() is not None
    return result


def image_wait_case(runtime) -> dict:
    from web import image_generation as images
    job=Job();before=wait_busy(runtime,job)
    cancelled=threading.Event();entered=threading.Event();done=threading.Event();result={}
    fake=runtime.store/'unused-image-worker';fake.touch()
    statuses=[]
    def compose(*_args,**_kwargs): entered.set();return 'A blue square.'
    def action():
        try: images.generate_image('a blue square',[],statuses.append,cancelled)
        except BaseException as exc: result['error']=type(exc).__name__
        finally: result['returned']=time.perf_counter();done.set()
    with patch.object(images,'WORKER',fake),patch.object(images,'compose_prompt',side_effect=compose):
        worker=threading.Thread(target=action,daemon=True);worker.start()
        assert entered.wait(1)
        began=time.perf_counter();cancelled.set();quick=done.wait(.35)
        active=any(row['is_processing'] for row in runtime.get('/slots'))
        result['chat_stop']=stop_job(runtime,job,before)
        assert done.wait(3);worker.join(timeout=1)
    assert result['error']=='InterruptedError'
    result.update(cancel_return_ms=(result['returned']-began)*1000,
        cancelled_without_stopping_chat=quick and active,statuses=statuses,recovery=recover())
    return result


def queued_mode_case(runtime) -> dict:
    job=Job();before=wait_busy(runtime,job);pid=gemma._process.pid
    cancelled=threading.Event();entered=threading.Event();done=threading.Event();result={}
    def action():
        entered.set()
        try: runtime.start(vision=True,cancelled=cancelled)
        except BaseException as exc: result['error']=type(exc).__name__
        finally: result['returned']=time.perf_counter();done.set()
    worker=threading.Thread(target=action,daemon=True);worker.start();assert entered.wait(1)
    began=time.perf_counter();cancelled.set();assert done.wait(1);worker.join(timeout=1)
    assert gemma._process.pid==pid and result['error']=='InterruptedError'
    result.update(cancel_return_ms=(result['returned']-began)*1000,current_model_preserved=True,
        chat_stop=stop_job(runtime,job,before),recovery=recover())
    return result
