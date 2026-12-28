"""Synthetic signed-in browser/API transport checks; no production login or model."""

import argparse
import asyncio
from contextlib import contextmanager,ExitStack
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from gemma_config import ROOT

PASSWORD='synthetic tunnel fixture passphrase'


def no_local_models(event,args):
    """Browser-only audit guard; this is not a general OS sandbox."""
    if event=='import' and args and isinstance(args[0],str):
        if args[0].split('.')[0] in {'local_gemma','torch','mlx','ai_edge_litert','litert_lm'}:
            raise RuntimeError('Local inference runtime forbidden in client browser check')
    if event=='open' and args and isinstance(args[0],(str,bytes,Path)):
        import os
        path=Path(os.fsdecode(args[0])).absolute()
        if path.is_relative_to(ROOT/'models') or path.suffix.lower() in {'.gguf','.litertlm','.safetensors'}:
            raise RuntimeError('Local model file forbidden in client browser check')


@contextmanager
def fixture(*, runner=None, model_state=None):
    # Explicit hooks are only for a separately guarded real-model acceptance job.
    if (runner is None) != (model_state is None):
        raise ValueError('Provide both real-model runner and state, or neither')
    if runner is not None and (not callable(runner) or not callable(model_state)):
        raise ValueError('Fixture hooks must be callable')
    from flask import Flask,abort,request
    from werkzeug.security import generate_password_hash
    from werkzeug.serving import make_server
    from web.app import app as actual,index,health
    from web.access import install
    from web.routes_chat import chat_api,_active,_active_lock
    from web.routes_files import file_api
    app=Flask(__name__,root_path=actual.root_path,static_folder=actual.static_folder,
              template_folder=actual.template_folder,static_url_path='/assets')
    app.config.update(TRUSTED_HOSTS=['127.0.0.1','localhost'],MAX_CONTENT_LENGTH=1048576)
    app.add_url_rule('/',view_func=index)
    app.add_url_rule('/api/health',view_func=health)
    app.register_blueprint(chat_api);app.register_blueprint(file_api)
    gates={};gate_lock=threading.Lock()
    @app.post('/api/fixture-release')
    def release():
        key=(request.get_json(silent=True) or {}).get('prompt')
        if not isinstance(key,str):abort(400)
        with gate_lock:gate=gates.get(key)
        if gate is None:abort(404)
        gate.set();return {'released':True}
    @app.get('/api/fixture-state')
    def state():
        with _active_lock:active=len(_active)
        return dict(active=active,**(model_state() if model_state else {'model_calls':0}))
    values={'password_hash':generate_password_hash(PASSWORD),
            'session_secret':secrets.token_urlsafe(32),'instance_id':secrets.token_hex(8)}
    with patch('web.access.setting',side_effect=lambda _,key:values[key]):install(app)
    @app.before_request
    def only_fixture_actions():
        if request.routing_exception is not None:return None
        if request.remote_addr not in {'127.0.0.1','::1'}:abort(403)
        allowed={'index','health','gemma_login','gemma_logout','static','state','release',
                 'chat_api.chat','chat_api.stop_chat','file_api.upload','file_api.saved_upload'}
        if request.endpoint not in allowed:abort(403)
    def answer(prompt,history,path,voice,speak,emit,*,cancelled,**kwargs):
        if path and Path(path).read_text()!='CEDAR-17\n':raise AssertionError('Wrong uploaded bytes')
        gate=threading.Event()
        with gate_lock:gates[prompt]=gate
        emit({'type':'token','text':'fixture '})
        try:
            for _ in range(200):
                if cancelled.wait(.05):raise InterruptedError('Fixture cancelled')
                if gate.is_set():break
                if prompt in {'wait','disconnect'}:emit({'type':'token','text':'.'})
            else:raise TimeoutError('Fixture release/cancellation not received')
        finally:
            with gate_lock:gates.pop(prompt,None)
        emit({'type':'token','text':'reply'})
        return 'fixture reply'
    with tempfile.TemporaryDirectory(prefix='gemma-tunnel-fixture-') as directory,ExitStack() as stack:
        folder=Path(directory)
        library=folder/'library';library.mkdir()
        for name,value in [('web.storage.UPLOADS',folder/'uploads'),
                ('web.library.FOLDER',library),('web.routes_files.FOLDER',library),
                ('web.work_area.WORK',library/'work'),
                ('web.task_store.TASKS_FILE',folder/'tasks.json'),
                ('web.custom_actions.ACTION_FILE',folder/'actions.json'),
                ('web.execution_store.DATABASE',folder/'receipts.sqlite'),
                ('web.routes_chat.run_chat',runner if runner is not None else answer),
                ('helper_presence.saved_servers',lambda:[])]:
            stack.enter_context(patch(name,value))
        server=make_server('127.0.0.1',0,app,threaded=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:yield server.server_port
        finally:
            with _active_lock:
                for cancelled,_,_ in list(_active.values()):cancelled.set()
            server.shutdown();thread.join(timeout=5);server.server_close()
            deadline=time.monotonic()+10
            while True:
                with _active_lock:remaining=bool(_active)
                if not remaining:break
                if time.monotonic()>=deadline:
                    raise TimeoutError('Fixture worker still active; cleanup not confirmed')
                time.sleep(.05)


async def browser(url,profile,output,*,real_model=False):
    forbidden={'local_gemma','torch','mlx','ai_edge_litert','litert_lm'}
    if any(name.split('.')[0] in forbidden for name in sys.modules):
        raise RuntimeError('Use a fresh model-free browser process')
    sys.addaudithook(no_local_models)
    from stagehand import Stagehand,local_browser
    async def forbidden(*args,**kwargs):raise AssertionError('No browser model')
    chrome=await local_browser.launch(headless=True,user_data_dir=profile,
        preserve_user_data_dir=False,accept_downloads=False,
        args=['--disable-background-networking','--disable-component-update','--mute-audio'])
    client=None
    try:
        client=await Stagehand.create(browser=chrome,model=forbidden)
        page=(await chrome.context.pages())[0]
        await page.add_init_script("window.__fixtureFetch=window.fetch.bind(window);localStorage.setItem('gemma.speak','false');localStorage.setItem('gemma.internet','false')")
        await page.goto(url+'/login')
        await page.wait_for_function('document.getElementById("password")!==null',timeout=15000)
        assert await page.evaluate("fetch('/api/fixture-state').then(r=>r.status)")==401
        await page.evaluate('document.getElementById("password").value='+json.dumps(PASSWORD)+';document.querySelector("form").requestSubmit()')
        await page.wait_for_function('document.querySelector("meta[name=gemma-csrf]")!==null',timeout=15000)
        script='web_tunnel_live_checks.js' if real_model else 'web_tunnel_browser_checks.js'
        data=await page.evaluate((ROOT/'tests'/script).read_text())
        data['checks'].insert(0,'anonymous access denied before actual browser sign-in')
        data['local_model_access_blocked']=True
        with output.open('x') as stream:json.dump(data,stream,indent=2)
    finally:
        try:
            if client:await client.close()
        finally:await chrome.close()


def browser_process(url,output,*,real_model=False):
    import os,signal
    with tempfile.TemporaryDirectory(prefix='gemma-tunnel-browser-') as temporary:
        profile=Path(temporary)/'profile';profile.mkdir(mode=0o700)
        with output.with_suffix('.log').open('x') as log:
            process=subprocess.Popen([str(ROOT/'.venv-stagehand315/bin/python'),'-m',
                'benchmarks.web_tunnel_workflow','--browser','--url',url,'--profile',str(profile),
                '--output',str(output),*(['--real-model'] if real_model else [])],
                stdout=log,stderr=log,start_new_session=True)
            try:
                if process.wait(timeout=150 if real_model else 90):
                    raise RuntimeError('Browser check failed; inspect private log')
            finally:
                try:os.killpg(process.pid,signal.SIGTERM)
                except ProcessLookupError:pass
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=5)
    return json.loads(output.read_text())


@contextmanager
def fixture_tunnel(host,project,remote_port):
    from benchmarks import web_tunnel
    if type(remote_port) is not int or not 1024<=remote_port<=65535 or remote_port==8765:
        raise ValueError('Use the isolated fixture port, never the production web port')
    original=web_tunnel.command
    def command(*args):
        result=original(*args)
        result[-2]=result[-2].rsplit(':',1)[0]+':'+str(remote_port)
        return result
    with patch.object(web_tunnel,'command',side_effect=command):
        with web_tunnel.tunnel(host,project) as port:yield port


def browser_arguments(url,profile):
    from urllib.parse import urlsplit
    parsed=urlsplit(url or '')
    if (parsed.scheme!='http' or parsed.hostname!='127.0.0.1' or parsed.username
            or parsed.password or parsed.path or parsed.query or parsed.fragment
            or parsed.port is None or not 1024<=parsed.port<=65535 or parsed.port==8765):
        raise ValueError('Use the isolated localhost fixture URL')
    if (profile is None or profile.is_symlink() or profile.name!='profile'
            or not profile.parent.name.startswith('gemma-tunnel-browser-')
            or profile.parent.resolve().parent!=Path(tempfile.gettempdir()).resolve()
            or not profile.is_dir() or any(profile.iterdir())):
        raise ValueError('Use a fresh parent-owned temporary browser profile')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--serve',action='store_true')
    mode.add_argument('--local',action='store_true')
    mode.add_argument('--browser',action='store_true')
    mode.add_argument('--peer',help='Saved host running this isolated --serve fixture')
    parser.add_argument('--fixture-port',type=int)
    parser.add_argument('--url');parser.add_argument('--profile',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--real-model',action='store_true',
                        help='Real-model browser checks against an externally guarded fixture')
    args=parser.parse_args(argv)
    if args.real_model and (args.serve or args.local):
        parser.error('Real inference requires an externally guarded fixture, not --serve/--local')
    if args.serve:
        with fixture() as port:
            print(json.dumps({'fixture_port':port}),flush=True)
            sys.stdin.readline()
        return 0
    if args.output is None:parser.error('--output is required')
    output=args.output.resolve()
    if not output.is_relative_to((ROOT/'.native-runtime').resolve()) or output.exists():
        raise ValueError('Choose a fresh private result path')
    output.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    if args.browser:
        browser_arguments(args.url,args.profile)
        asyncio.run(browser(args.url,args.profile,output,real_model=args.real_model));return 0
    report={'status':'failed','checks':[],
        'scope':('Signed-in browser/API checks against externally guarded real inference; no physical audio.'
                 if args.real_model else 'Synthetic signed-in browser/API transport only; no real inference, microphone or physical audio.')}
    with output.open('x') as stream:
        output.chmod(0o600)
        try:
            if args.local:
                with fixture() as port:
                    result=browser_process(f'http://127.0.0.1:{port}',output.with_name(output.stem+'-browser.json'))
                    report['checks']=result['checks']
            else:
                from benchmarks import web_tunnel
                host,project=web_tunnel.saved_destination(args.peer)
                for number in range(2):
                    with fixture_tunnel(host,project,args.fixture_port) as port:
                        result=browser_process(f'http://127.0.0.1:{port}',
                            output.with_name(output.stem+f'-browser-{number}.json'),real_model=args.real_model)
                        report['checks'].append(result['checks'])
                report['disconnect_reconnect']=True
            report['status']='complete'
        except Exception as error:report['error_type']=type(error).__name__
        finally:json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps({key:report[key] for key in ('status','error_type') if key in report}))
    return 0 if report['status']=='complete' else 1


if __name__=='__main__':raise SystemExit(main())
