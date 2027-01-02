"""One experimental worker at a time; originally inactive state is preserved."""
from contextlib import contextmanager
import json
import threading
from unittest.mock import patch

from large_trial.core import ROOT,pins
from large_trial.config import settings


@contextmanager
def native(directory):
    import local_gemma as gemma
    from benchmarks import gemma_thinking as policy
    from runtime_smoke import exercise
    original=gemma._server_command
    def command(*,vision=False):
        return policy.command(original(vision=vision),policy.policy(0 if vision else 2,False))
    with patch.object(gemma,'_server_command',command),policy.CheckedRuntime(
            http_timeout=30,deadline_seconds=3500) as engine:
        smoke=exercise(engine)
        (directory/'stop-switch.json').write_text(json.dumps(smoke,indent=2)+'\n')
        start=engine.start()
        def generate(case,*,seconds,tokens):
            assert tokens==2048
            return policy.probe(engine,case,False,seconds=seconds,tokens=settings()['output_tokens'])
        runtime=dict(generate=generate,load_seconds=start['ready_ms']/1000,
            checks=dict(stop_passed=True,recovery_passed=True),resource=engine.summary)
        try:yield runtime
        finally:
            engine.stop()
            runtime['cleanup_confirmed']=gemma._process is None or gemma._process.poll() is not None


@contextmanager
def qwen(directory):
    from programmer_runtime import Worker,verify_assets
    from benchmarks.qwen_thinking import probe
    from benchmarks import role_probe
    from benchmarks.splash_worker import quiet
    cancelled=threading.Event();config=settings()
    verify_assets(config,cancelled);worker=Worker(config,directory,cancelled)
    try:
        load=worker.start();stopped=threading.Event();original=role_probe.consume
        def consume(row,calls,raw,elapsed):
            original(row,calls,raw,elapsed)
            if row['answer'] or row['reasoning_characters']:stopped.set()
        case=dict(id='cancel',messages=[dict(role='user',content='Write a long explanation of sorting algorithms.')])
        with patch.object(role_probe,'consume',consume):
            stop=role_probe.probe(worker.base,case,worker.model,'low',key=worker.key,
                seconds=120,tokens=6144,cancel=stopped)
        (directory/'stop.json').write_text(json.dumps(stop,indent=2)+'\n')
        quiet(worker.base,worker.key)
        if not stopped.is_set() or stop.get('finish_reason') is not None:
            raise RuntimeError('Active cancellation not observed')
        ready=dict(id='recovery',messages=[dict(role='user',content='Reply with only READY.')])
        recovered=probe(worker,ready,'low',120,512,directory,'recovery')
        if not role_probe.completed(recovered) or recovered['answer'].strip()!='READY':
            raise RuntimeError('Cancellation recovery failed')
        def generate(case,*,seconds,tokens):
            assert tokens==2048
            return probe(worker,case,'low',seconds,config['output_tokens'],directory,'last-request')
        runtime=dict(generate=generate,load_seconds=load,
            checks=dict(stop_passed=True,recovery_passed=True),resource=lambda:worker.resources)
        try:yield runtime
        finally:
            worker.close();runtime['cleanup_confirmed']=worker.cleaned and worker.child.poll() is not None
    finally:
        worker.close()
