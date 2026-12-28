"""Explicit real-model fixture; attaches to an existing M5 worker, never starts one."""

from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
import threading
import time
from unittest.mock import patch


def idle_slots(rows):
    if (type(rows) is not list or not rows or any(type(row) is not dict or
            type(row.get('is_processing')) is not bool for row in rows)):
        raise ValueError('Missing or malformed actual model slots')
    return all(not row['is_processing'] for row in rows)


@contextmanager
def resident_fixture():
    import local_gemma as gemma
    from helper_host import select_backend
    from inference_backends.routing import resident
    from benchmarks.coding_compare_control import protected
    from benchmarks.web_tunnel_workflow import fixture
    from web.chat import run_chat
    before=protected();owned=resident(gemma)
    if not owned or owned['backend']!='litert' or not gemma._healthy():
        raise RuntimeError('Existing healthy M5 work model required; no model is started')
    original_request=gemma._request
    def slots():
        with original_request('/slots',timeout=3) as response:
            return idle_slots(json.load(response))
    if not slots():raise RuntimeError('Existing model is busy; preserve owner work')
    report={'model_calls':0,'requests':[],'model':owned['model'],'backend':owned['backend']}
    lock=threading.Lock()
    def attach(*,vision=False,cancelled=None):
        if cancelled is not None and cancelled.is_set():raise InterruptedError('Fixture cancelled')
        if vision or gemma.TARGET.name!=owned['model'] or gemma._managed_pid(vision=False)!=owned['pid']:
            raise RuntimeError('Fixture cannot switch or replace the resident model')
        if not gemma._healthy(cancelled=cancelled):raise RuntimeError('Resident model unavailable')
    def request(path,payload=None,timeout=600,cancelled=None):
        if path=='/v1/chat/completions':
            attach(cancelled=cancelled)
            if type(payload) is not dict:raise ValueError('Actual chat payload required')
            payload=dict(payload,max_tokens=768)
            if payload.get('chat_template_kwargs')!={'enable_thinking':False}:
                raise ValueError('Thinking must remain disabled')
            with lock:
                report['model_calls']+=1
                report['requests'].append({'path':path,'stream':payload.get('stream'),
                    'max_tokens':768,'thinking':False})
        return original_request(path,payload,timeout=min(timeout,60),cancelled=cancelled)
    def state():
        with lock:count=report['model_calls']
        return {'model_calls':count,'model_idle':slots()}
    def answer(prompt,history,path,voice,speak,emit,**kwargs):
        if speak or not path or Path(path).read_text()!='CEDAR-17\n':
            raise ValueError('Fixture requires silent synthetic-file requests')
        if kwargs.get('allow_web'):raise ValueError('Fixture forbids external browsing')
        return run_chat(prompt,history,path,voice,False,emit,**kwargs)
    with ExitStack() as stack:
        previous={key:getattr(gemma,key) for key in ('PROFILE','TARGET','DRAFT','MMPROJ')}
        stack.enter_context(patch.multiple(gemma,**previous));select_backend('litert')
        stack.enter_context(patch.object(gemma,'ensure_server',side_effect=attach))
        stack.enter_context(patch.object(gemma,'_request',side_effect=request))
        try:
            with fixture(runner=answer,model_state=state) as port:yield port,report
        finally:
            deadline=time.monotonic()+10
            while time.monotonic()<deadline and not slots():time.sleep(.05)
            report.update(model_idle=slots(),private_settings_preserved=protected()==before,
                          original_model_preserved=gemma._managed_pid(vision=False)==owned['pid'])
            if not all(report[key] for key in ('model_idle','private_settings_preserved','original_model_preserved')):
                raise RuntimeError('Resident model or private state not confirmed after fixture')
