"""Optional real-Chrome login check: run directly; synthetic credentials only."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
PASSWORD='synthetic browser fixture passphrase'


async def browser_check(url):
    from stagehand import Stagehand,local_browser
    async def forbidden_model(*args,**kwargs):raise AssertionError('No browser model calls')
    with tempfile.TemporaryDirectory(prefix='gemma-login-chrome-') as temporary:
        profile=Path(os.environ.get('GEMMA_BROWSER_PROFILE',str(Path(temporary)/'profile')))
        if os.environ.get('GEMMA_BROWSER_PROFILE') and (
                not profile.name.startswith('gemma-browser-') or profile.is_symlink()
                or profile.parent.resolve()!=Path(tempfile.gettempdir()).resolve()
                or not profile.is_dir() or any(profile.iterdir())):
            raise ValueError('Login fixture requires a fresh parent-owned browser profile')
        browser=await local_browser.launch(headless=True,user_data_dir=profile,
            preserve_user_data_dir=False,args=['--disable-background-networking','--disable-component-update'])
        client=None
        try:
            client=await Stagehand.create(browser=browser,model=forbidden_model)
            page=(await browser.context.pages())[0]
            await page.goto(url+'/login')
            await page.wait_for_function('document.getElementById("password")!==null',timeout=15000)
            await page.evaluate('document.getElementById("password").value='+json.dumps(PASSWORD)+';document.querySelector("form").requestSubmit()')
            await page.wait_for_function('document.body.textContent.includes("SIGNED_IN") || document.body.textContent.includes("Forbidden") || document.body.textContent.includes("Password not recognised")',timeout=15000)
            passed=await page.evaluate('document.body.textContent.includes("SIGNED_IN")')
            print(json.dumps({'browser_login_passed':passed}))
            if not passed:raise AssertionError('Real browser login failed')
        finally:
            try:
                if client is not None:await client.close()
            finally:await browser.close()


def fixture_check():
    sys.path.insert(0,str(ROOT))
    from flask import Flask,request
    from werkzeug.security import generate_password_hash
    from werkzeug.serving import make_server
    from web.access import install
    app=Flask('browser-login-fixture',template_folder=str(ROOT/'web/static'))
    values={'password_hash':generate_password_hash(PASSWORD),'session_secret':'synthetic-secret-'*4,
            'instance_id':'0123456789abcdef','session_hours':'8'}
    @app.get('/')
    def index():return 'SIGNED_IN'
    @app.after_request
    def record(response):
        origin=request.headers.get('Origin')
        category='same' if origin==request.host_url.rstrip('/') else 'null' if origin=='null' else 'absent' if origin is None else 'foreign'
        print(json.dumps({'path':request.path,'method':request.method,'status':response.status_code,'origin_category':category}),flush=True)
        return response
    with patch('web.access.setting',side_effect=lambda _,key:values[key]):install(app)
    server=make_server('127.0.0.1',0,app,threaded=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        subprocess.run([str(ROOT/'.venv-stagehand315/bin/python'),str(Path(__file__).resolve()),
            '--browser','--url',f'http://127.0.0.1:{server.server_port}'],check=True,cwd=ROOT,timeout=90)
    finally:server.shutdown();server.server_close();thread.join(timeout=5)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',action='store_true');parser.add_argument('--url')
    args=parser.parse_args()
    if args.browser:asyncio.run(browser_check(args.url))
    else:fixture_check()
