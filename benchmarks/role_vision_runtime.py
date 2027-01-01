"""Explicit vision workers; same pinned weights, local verified projectors."""

from contextlib import contextmanager
import os
from pathlib import Path
import socket
import subprocess
import time
import local_gemma as gemma
from benchmarks.inference_runtime import Runtime
from benchmarks.splash_worker import get, quiet


def command(config,port):
    if config['variant'] not in ('mistral','qwen'):
        raise ValueError('Splash vision requires its declared candidate')
    budget=config.get('metal_budget_bytes',9*1024**3)
    if type(budget) is not int or not 1<=budget<=24*1024**3:
        raise ValueError('Use an exact positive budget within this 24 GiB machine')
    if type(port) is not int or not 1024<=port<=65535:
        raise ValueError('Use an explicit ephemeral local port')
    package=Path(config['package'])
    return [str(package/'python/bin/python3'),str(package/'install/launcher.py'),'serve',
        '--model',config['model'],'--model-dir',config['model_file'],'--draft-model',config['draft_directory'],
        '--mmproj',config['projector'],'--offline','--host','127.0.0.1','--port',str(port),'--no-webui',
        '--max-memory',str(budget),'--max-context','8192',
        '--max-concurrent-requests','1','--max-cache-disk','0','--idle-release','off',
        '--request-timeout','600','--reasoning-effort',config['effort'],'--verify-rows','auto']


@contextmanager
def running(config,output):
    variant=config['variant']
    if variant=='gemma-litert':
        from benchmarks.role_sdk_runtime import running as sdk
        with sdk(config,output) as runtime:
            yield runtime
        return
    if variant=='gemma-native':
        with Runtime(http_timeout=30,deadline_seconds=3500) as engine:
            start=engine.start(vision=True);model=engine.get('/v1/models')['data'][0]['id']
            def settle():
                deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    if all(not r['is_processing'] for r in engine.get('/slots')):
                        return
                    time.sleep(.1)
                raise RuntimeError('Native vision request did not settle')
            yield dict(base=engine.base,key='',model=model,effort='none',context=gemma.PROFILE.context,
                load_seconds=start['ready_ms']/1000,pid=engine.snapshot()['pid'],settle=settle)
        return
    if variant not in ('mistral','qwen'):
        raise ValueError('No vision tower for this comparison variant')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    base='http://127.0.0.1:'+str(port);key=os.environ['SPLASH_API_KEY'];child=None;began=time.monotonic()
    try:
        with (output/'server.log').open('x') as out:
            child=subprocess.Popen(command(config,port),stdout=out,stderr=subprocess.STDOUT)
        deadline=time.monotonic()+240
        while time.monotonic()<deadline:
            if child.poll() is not None:
                raise RuntimeError('Splash vision startup failed; retain server.log')
            try:
                get(base,'/ready',key);break
            except (OSError,ValueError):
                time.sleep(.25)
        else:
            raise RuntimeError('Splash vision startup deadline')
        models=get(base,'/v1/models',key)
        if 'image' not in models['data'][0].get('input_modalities',[]):
            raise RuntimeError('Started Splash without advertised image capability')
        yield dict(base=base,key=key,model=config['model'],effort=config['effort'],context=8192,
            load_seconds=time.monotonic()-began,pid=child.pid,settle=lambda:quiet(base,key))
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)
