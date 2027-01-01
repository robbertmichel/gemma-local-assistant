"""Optional isolated real-Chrome panel checks; run directly, no model inference."""
import argparse
import asyncio
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
PASSWORD='synthetic programmer browser passphrase'


async def browser_check(url):
    from stagehand import Stagehand,local_browser
    async def forbidden(*args,**kwargs):raise AssertionError('No browser model calls')
    with tempfile.TemporaryDirectory(prefix='gemma-programmer-chrome-') as temporary:
        browser=await local_browser.launch(headless=True,user_data_dir=Path(temporary)/'profile',
            preserve_user_data_dir=False,args=['--disable-background-networking','--disable-component-update'])
        client=None
        try:
            client=await Stagehand.create(browser=browser,model=forbidden)
            page=(await browser.context.pages())[0]
            await page.goto(url+'/login')
            await page.wait_for_function('document.getElementById("password")!==null',timeout=15000)
            await page.evaluate('document.getElementById("password").value='+json.dumps(PASSWORD)+';document.querySelector("form").requestSubmit()')
            await page.wait_for_function('document.getElementById("openProgrammer")!==null',timeout=15000)
            result=await page.evaluate((ROOT/'tests/programmer_browser_checks.js').read_text())
            assert result['status']=='passed',result
            await page.goto(url+'/')
            await page.wait_for_function('document.getElementById("openProgrammer")!==null',timeout=15000)
            restored=await page.evaluate('JSON.parse(localStorage.getItem("gemma-programmer-job-v1")).id')
            assert restored==result['saved_id']
            await page.evaluate('document.getElementById("openProgrammer").click()')
            await page.wait_for_function('document.getElementById("programmerOutput").value.length>0',timeout=15000)
            result['checks'].append('reload restores existing job and checks status without resubmitting')
            await page.evaluate('localStorage.setItem("gemma-programmer-job-v1","{bad")')
            await page.goto(url+'/')
            await page.wait_for_function('document.getElementById("programmerStatus")?.textContent.includes("Saved job details could not be read")',timeout=15000)
            reset=await page.evaluate('''(()=>{
              document.getElementById('openProgrammer').click();
              const blocked=document.getElementById('programmerSubmit').disabled;
              const button=document.getElementById('programmerNew');
              const labelled=button.textContent==='Reset saved details';button.click();
              return {blocked,labelled,cleared:localStorage.getItem('gemma-programmer-job-v1')===null};
            })()''')
            assert all(reset.values()),reset
            result['checks'].append('corrupt saved details block submission and require explicit browser-only reset')
            result.pop('saved_id');print(json.dumps(result),flush=True)
        finally:
            try:
                if client is not None:await client.close()
            finally:await browser.close()


def fixture_check():
    sys.path.insert(0,str(ROOT))
    from flask import Flask,jsonify,render_template
    from werkzeug.security import generate_password_hash
    from werkzeug.serving import make_server
    from web.access import install
    from web.routes_programmer import programmer_api
    app=Flask(__name__,static_folder=str(ROOT/'web/static'),static_url_path='/assets',template_folder=str(ROOT/'web/static'))
    app.register_blueprint(programmer_api)
    @app.get('/')
    def index():
        html=render_template('index.html',saved_servers=[],default_voice='af_bella',default_speed=1.1)
        # Isolate this panel; unchanged chat/audio routes are covered by their own suites.
        return re.sub(r'<script[^>]+src="([^"]+)"[^>]*></script>',
            lambda match:match[0] if any(name in match[1] for name in ('access.js','programmer_jobs.js','programmer_panel.js')) else '',html)
    discovery={'calls':0}
    @app.get('/api/helper/servers')
    def servers():
        discovery['calls']+=1;checking=discovery['calls']==1
        return jsonify(servers=[dict(id='local',label='Synthetic worker',available=True,
            programmer_enabled=True,checking=checking),
            dict(id='offline',label='Sleeping worker',available=False,programmer_enabled=True)],checking=checking)
    records={};counts=dict(starts=0,retries=0,cancels=0)
    @app.get('/api/fixture-state')
    def fixture_state():return jsonify(counts)
    def handle(action,task='',job_id='',cancelled=None,*,request_id=''):
        if action=='submit':
            if request_id in records:
                assert records[request_id]['task']==task;counts['retries']+=1
                return dict(job_id=request_id,status='generating',model='qwen')
            records[request_id]=dict(task=task,cancelled=False);counts['starts']+=1
            if task=='lost':raise RuntimeError('Synthetic lost submission reply')
            if task=='defer':time.sleep(.4)
            return dict(job_id=request_id,status='generating',model='qwen')
        row=records[job_id]
        if action=='cancel':counts['cancels']+=1;row['cancelled']=True
        if row['cancelled']:
            return dict(job_id=job_id,status='cancelled',cleanup_confirmed=True,original_state_restored=True)
        return dict(job_id=job_id,status='unverified_proposal',model='qwen',
            proposal='<img src=x onerror="window.__modelExecuted=true">',cleanup_confirmed=True,
            original_state_restored=True,private_settings_preserved=True,validation_required=True,
            code_applied=False,tests_executed=False,thinking=True,
            reasoning_effort='low',reasoning_characters=128)
    values=dict(password_hash=generate_password_hash(PASSWORD),session_secret='synthetic-secret-'*4,
                instance_id='0123456789abcdef')
    with patch('web.access.setting',side_effect=lambda _,key:values[key]):install(app)
    server=make_server('127.0.0.1',0,app,threaded=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with patch('programmer_jobs.handle',side_effect=handle):
            subprocess.run([str(ROOT/'.venv-stagehand315/bin/python'),str(Path(__file__).resolve()),
                '--browser','--url',f'http://127.0.0.1:{server.server_port}'],check=True,cwd=ROOT,timeout=100)
        assert counts==dict(starts=3,retries=1,cancels=1),counts
    finally:server.shutdown();server.server_close();thread.join(timeout=5)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',action='store_true');parser.add_argument('--url')
    args=parser.parse_args()
    if args.browser:asyncio.run(browser_check(args.url))
    else:fixture_check()
