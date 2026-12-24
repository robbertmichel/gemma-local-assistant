"""Real app handlers/HTML/Chrome against isolated LiteRT, with synthetic files."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import secrets
import signal
import subprocess
import threading
from unittest.mock import patch

import local_gemma as gemma
from benchmarks.inference_runtime import Runtime
from benchmarks.litert_app_runtime import configured
from benchmarks.model_probe import FIXTURE,TOOL,assess,probe
from benchmarks.qat_summary import content_diagnostic

ROOT=Path(__file__).resolve().parents[1]


def isolated_app():
    from flask import Flask,abort,request
    from web.app import app as actual
    app=Flask(__name__,root_path=actual.root_path,static_folder=actual.static_folder,
              template_folder=actual.template_folder,static_url_path='/assets')
    app.config.update(actual.config);app.secret_key=secrets.token_urlsafe(32)
    app.config.update(TESTING=True,TRUSTED_HOSTS=['127.0.0.1','localhost'])
    app.jinja_env.globals.update(actual.jinja_env.globals)
    for rule in actual.url_map.iter_rules():
        if rule.endpoint=='static':continue
        app.add_url_rule(rule.rule,endpoint=rule.endpoint,view_func=actual.view_functions[rule.endpoint],
                         methods=rule.methods,defaults=rule.defaults)
    @app.before_request
    def local_fixture():
        if request.remote_addr not in {'127.0.0.1','::1'}:abort(403)
        origin=request.headers.get('Origin')
        if origin and origin!=request.host_url.rstrip('/'):abort(403)
    # Discovery is unrelated to this model test and must not contact other Macs.
    app.view_functions['helper_servers']=lambda:{'servers':[]}
    return app


def run(path: Path, *, silent_sink=False) -> None:
    from werkzeug.serving import make_server
    if path.exists():raise ValueError('Preserve earlier acceptance results')
    if any(gemma._managed_pid(profile.target) for profile in gemma.PROFILES.values()):
        raise RuntimeError('Use the exclusive model job controller first')
    report={'status':'running','checks':{},'scope':'Actual app routes/templates/JS with local-only auth fixture; security111 is separate. Real selected-model inference/Chrome/Kokoro; synthetic data only. No production config switch.'}
    def save():path.write_text(json.dumps(report,indent=2)+'\n')
    def stop(signum,frame):raise KeyboardInterrupt('Acceptance interrupted')
    signal.signal(signal.SIGTERM,stop);save()
    original={name:getattr(gemma,name) for name in ('PROFILE','TARGET','DRAFT','MMPROJ','_server_command','_managed_pid')}
    with configured(),Runtime(http_timeout=30) as runtime,ExitStack() as stack:
        report['backend_under_test']='litert' if gemma.TARGET.suffix=='.litertlm' else 'llama'
        server=None;browser=None
        try:
            report['load']=runtime.start()
            app=isolated_app();fixtures=runtime.store/'app-fixtures';fixtures.mkdir()
            app.add_url_rule('/qualification/slots',endpoint='qualification_slots',view_func=lambda:runtime.get('/slots'))
            library=fixtures/'library';library.mkdir()
            for name,value in [('web.storage.UPLOADS',fixtures/'uploads'),('web.library.FOLDER',library),
                               ('web.routes_files.FOLDER',library),('web.task_store.TASKS_FILE',fixtures/'tasks.json'),
                               ('web.custom_actions.ACTION_FILE',fixtures/'actions.json'),
                               ('web.work_area.WORK',library/'work')]:
                stack.enter_context(patch(name,value))
            server=make_server('127.0.0.1',0,app,threaded=True)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            output=path.with_name(path.stem+'-browser.json')
            command=[str(ROOT/'.venv-stagehand315/bin/python'),'-m','benchmarks.litert_browser',
                     '--url',f'http://127.0.0.1:{server.server_port}','--output',str(output)]
            if silent_sink:command.append('--silent-sink')
            with path.with_suffix('.browser.log').open('w') as log:
                browser=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
                code=browser.wait(timeout=480)
            report['browser']=json.loads(output.read_text()) if output.exists() else {'status':'missing'}
            save()
            if code or report['browser']['status']!='complete':raise RuntimeError('Real browser acceptance failed; see private browser report')
            case=next(case for case in json.loads(FIXTURE.read_text())['cases'] if case['id']=='tool-arguments')
            response=gemma.chat(model=gemma.TARGET.stem,messages=case['messages'],tools=[TOOL],
                                options={'temperature':0,'num_predict':160})
            calls=response['message'].get('tool_calls',[])
            arguments=calls[0]['function']['arguments'] if calls else {}
            if isinstance(arguments,str):arguments=json.loads(arguments)
            report['checks']['application_tool_transport']=bool(len(calls)==1 and calls[0].get('id')
                and calls[0]['function']['name']=='record_amount' and arguments.get('euros')==13
                and arguments.get('name')=='Nora')
            report['checks']['exact_tool_note']=arguments==case['expected_tool']['arguments']
            if not report['checks']['application_tool_transport']:raise RuntimeError('App tool transport failed')
            report['slots_after_stop']=runtime.get('/slots')
            if any(row['is_processing'] for row in report['slots_after_stop']):raise RuntimeError('Stopped worker not idle')
            from voice.retention import release_idle
            release_idle()
            process=gemma._process;report['sdk_release']=runtime.stop()
            if process.poll() is None:raise RuntimeError('SDK worker survived release')
            ready={'id':'handoff','messages':[{'role':'user','content':'Reply with only READY.'}],'expected_text':'READY'}
            with patch.multiple(gemma,**original),Runtime(http_timeout=30) as native:
                report['native_handoff_load']=native.start()
                report['native_handoff_reply']=probe(native.base,ready)
                if not assess(ready,report['native_handoff_reply']):raise RuntimeError('Native handoff failed')
            report['sdk_restart_load']=runtime.start()
            report['sdk_restart_reply']=probe(runtime.base,ready)
            if not assess(ready,report['sdk_restart_reply']):raise RuntimeError('SDK restart failed')
            report['checks']['provider_roundtrip']=True
            report['status']='complete'
        except BaseException as error:
            report.update(status='failed',error=type(error).__name__+': '+str(error));raise
        finally:
            if browser is not None and browser.poll() is None:
                browser.terminate()
                try:browser.wait(timeout=15)
                except subprocess.TimeoutExpired:browser.kill();browser.wait(timeout=5)
            if server is not None:server.shutdown();server.server_close();thread.join(timeout=3)
            from voice.retention import release_idle
            release_idle()
            report['resources']=runtime.summary();save()
    report['resources']=runtime.summary();save()
    if report['resources'].get('guard_stop_reason'):
        report['status']='failed';save();raise RuntimeError(report['resources']['guard_stop_reason'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--silent-sink',action='store_true')
    args=parser.parse_args()
    run(args.output,silent_sink=args.silent_sink)
