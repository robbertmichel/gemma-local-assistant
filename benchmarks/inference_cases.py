"""Real chat cancellation observations, separate from HTTP mock timings."""

import threading
import time
import re

import local_gemma as gemma

LONG='Write a numbered list of300 detailed ideas for organising a community garden. Continue until all300 are written.'


def native_interval(path,offset: int,task: int) -> float:
    with path.open('rb') as source:
        source.seek(offset);lines=source.read().decode(errors='replace').splitlines()
    cancelled=released=None
    for line in lines:
        timestamp=re.search(r'(\d+)\.(\d{2})\.(\d{3})\.(\d{3})',line)
        if not timestamp: continue
        minutes,seconds,millis,micros=map(int,timestamp.groups())
        value=(minutes*60+seconds)*1000+millis+micros/1000
        if re.search(rf'cancel task, id_task = {task}\b',line): cancelled=value
        if re.search(rf'slot\s+release:.*\btask {task}\b',line):
            released=value
            if cancelled is not None: return released-cancelled
    raise ValueError(f'Native cancel/release log pair missing for task{task}')


class Job:
    def __init__(self,*,stream=True,prompt=LONG):
        self.cancelled=threading.Event();self.done=threading.Event()
        self.chunks=[];self.error=None;self.finished=None
        def action():
            try:
                result=gemma.chat(gemma.TARGET.stem,[{'role':'user','content':prompt}],
                    stream=stream,options={'num_predict':512,'temperature':0},cancelled=self.cancelled)
                if stream:
                    for item in result: self.chunks.append(item['message']['content'])
                else: self.chunks.append(result['message']['content'])
            except BaseException as exc: self.error=type(exc).__name__
            finally: self.finished=time.perf_counter();self.done.set()
        self.thread=threading.Thread(target=action,name='real-inference-client',daemon=True)
        self.thread.start()


def slots(runtime) -> list[dict]:
    return [{key:row[key] for key in ('id','id_task','is_processing','n_prompt_tokens',
        'n_prompt_tokens_processed','next_token','n_decoded','decoded_unit') if key in row}
        for row in runtime.get('/slots')]


def wait_busy(runtime,job: Job,*,prefill=False,min_decoded=8,timeout=30) -> list[dict]:
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if runtime.reason: raise RuntimeError(runtime.reason)
        rows=slots(runtime)
        active=[row for row in rows if row['is_processing']]
        decoded=max((row.get('next_token',[{}])[0].get('n_decoded',
            row.get('n_decoded',0) if row.get('decoded_unit')=='stream_fragments' else 0)
            for row in active),default=0)
        if active and (prefill and decoded==0 or not prefill and decoded>=min_decoded): return rows
        if job.done.is_set(): raise RuntimeError(f'Request ended before observed generation: {job.error}')
        time.sleep(.01)
    raise TimeoutError('No native busy slot observed')


def stop_job(runtime,job: Job,before=None,*,timeout=5) -> dict:
    before=before or slots(runtime);start=time.perf_counter();chunks=len(job.chunks)
    job.cancelled.set()
    deadline=time.monotonic()+timeout
    idle=None;after=[]
    while time.monotonic()<deadline:
        after=slots(runtime)
        if not any(row['is_processing'] for row in after): idle=time.perf_counter();break
        time.sleep(.01)
    finished=job.done.wait(2);job.thread.join(timeout=1)
    if not finished or idle is None: raise TimeoutError('Cancellation did not settle client and server')
    assert job.error=='InterruptedError',job.error
    settled=len(job.chunks);time.sleep(.03)
    assert len(job.chunks)==settled
    return dict(client_return_ms=(job.finished-start)*1000,
        native_slot_idle_ms=(idle-start)*1000,chunks_at_stop=chunks,chunks_after_stop=settled,
        slot_before=before,slot_after=after,error=job.error,
        watcher_left=any(t.name=='gemma-response-cancel' for t in threading.enumerate()),
        memory=runtime.snapshot())


def recover() -> dict:
    began=time.perf_counter()
    result=gemma.chat(gemma.TARGET.stem,[{'role':'user','content':'Reply with only the word READY.'}],
        options={'num_predict':16,'temperature':0})
    text=result['message']['content'].strip()
    assert text=='READY',text
    return dict(ms=(time.perf_counter()-began)*1000,answer=text)


def cancel_case(runtime,phase: str) -> dict:
    prefill=phase=='prefill'
    offset=gemma.LOG_FILE.stat().st_size
    prompt=(f'Trial nonce {time.monotonic_ns()}. '+ 'Reference notes about ordinary garden planning. '*2000+'\n'+LONG) if prefill else LONG
    job=Job(stream=phase!='nonstream',prompt=prompt)
    try:
        before=wait_busy(runtime,job,prefill=prefill)
        result=stop_job(runtime,job,before)
        result.update(phase=phase,recovery=recover())
        task=next(row['id_task'] for row in before if row['is_processing'])
        result['native_cancel_to_release_ms']=native_interval(gemma.LOG_FILE,offset,task)
        assert not result['watcher_left']
        return result
    finally:
        job.cancelled.set();job.thread.join(timeout=5)
