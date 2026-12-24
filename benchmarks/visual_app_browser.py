"""Synthetic full-app chart routing; no model, microphone or owner session."""

import argparse
import asyncio
import json
from pathlib import Path
import subprocess
import tempfile
import threading
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]


async def browser(url,output):
    from stagehand import Stagehand,local_browser
    async def forbidden(*args,**kwargs):raise AssertionError('No browser model')
    with tempfile.TemporaryDirectory(prefix='gemma-visual-app-') as temporary:
        chrome=await local_browser.launch(headless=True,user_data_dir=Path(temporary)/'profile',
            preserve_user_data_dir=False,accept_downloads=False,
            args=['--disable-background-networking','--disable-component-update','--mute-audio'])
        client=None
        try:
            client=await Stagehand.create(browser=chrome,model=forbidden)
            page=(await chrome.context.pages())[0]
            await page.add_init_script("localStorage.setItem('gemma.speak','false');localStorage.setItem('gemma.internet','false')")
            await page.goto(url)
            await page.wait_for_function("typeof state!=='undefined'",timeout=15000)
            data=await page.evaluate((ROOT/'tests/visual_app_browser_checks.js').read_text())
            await page.reload()
            await page.wait_for_function("document.querySelector('.gemma-chart-controls')",timeout=10000)
            assert await page.evaluate("document.querySelector('.message-runtime').textContent")=='Selected: LiteRT'
            data['checks']+=['history reload retains selected runtime label']
            assert await page.evaluate("document.querySelector('.gemma-chart-controls details').open")
            assert await page.evaluate("[...document.querySelectorAll('.gemma-chart-controls tbody tr')].map(r=>r.textContent).join('|')")=='Utrecht17|Amsterdam30'
            await page.evaluate("document.querySelector('[data-chart-view=line]').focus()")
            await page.key_press('ENTER')
            assert await page.evaluate("document.querySelector('[data-chart-view=line]').getAttribute('aria-pressed')")=='true'
            data['checks']+=['history reload retains exact data and selected view','real keyboard Enter changes chart']
            data['performance']=await page.evaluate("""(async()=>{
              const samples=[];
              for(let i=0;i<6;i++) {
                const start=performance.now();GemmaChartViews.route(i%2?'show bar chart':'show line chart');
                await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                samples.push(performance.now()-start);
              }
              return {command_to_two_frames_ms:samples};
            })()""")
            output.write_text(json.dumps(data,indent=2)+'\n')
            print('Full-app synthetic checks:',len(data['checks']),'passed',flush=True)
        finally:
            try:
                if client:await client.close()
            finally:await chrome.close()


def run(output):
    from flask import request,abort
    from werkzeug.serving import make_server
    from benchmarks.litert_app_qualification import isolated_app
    import local_gemma as gemma
    from benchmarks.coding_compare_control import protected
    from inference_backends.routing import resident
    def model_pid():
        info=resident(gemma);return info['pid'] if info else None
    before=protected();pid=model_pid()
    app=isolated_app()
    @app.before_request
    def no_actions():
        if request.path.startswith('/api/'):
            if request.method=='GET' and request.path=='/api/helper/servers':
                return {'servers':[{'id':'synthetic','label':'Test computer','available':False}]}
            if request.method=='GET' and request.path=='/api/library':return {'files':[]}
            abort(403)
    server=make_server('127.0.0.1',0,app,threaded=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    with patch('helper_presence.saved_servers',return_value=[]):
        thread.start()
        try:
            result=subprocess.run([str(ROOT/'.venv-stagehand315/bin/python'),'-m',
                'benchmarks.visual_app_browser','--url',f'http://127.0.0.1:{server.server_port}',
                '--output',str(output)],timeout=120)
            if result.returncode:raise RuntimeError('Full-app browser checks failed')
            assert protected()==before and model_pid()==pid
            data=json.loads(output.read_text())
            data.update(private_settings_preserved=True,model_process_preserved=True)
            output.write_text(json.dumps(data,indent=2)+'\n')
        finally:
            server.shutdown();thread.join(timeout=5);server.server_close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();output=args.output.resolve()
    if not output.is_relative_to(ROOT/'.native-runtime') or output.exists():
        raise ValueError('Choose a new private result path')
    output.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    if args.url:asyncio.run(browser(args.url,output))
    else:run(output)
