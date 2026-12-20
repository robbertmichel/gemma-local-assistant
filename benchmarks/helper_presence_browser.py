"""Exercise the actual server card in Chrome with synthetic presence responses."""

import asyncio
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]


async def main():
    from stagehand import Stagehand, local_browser
    async def forbidden(*_args,**_kwargs): raise AssertionError('No model calls in browser check')
    html=subprocess.check_output([str(ROOT/'.venv-app/bin/python'),'-c',
        'from web.app import app;print(app.test_client().get("/").get_data(as_text=True))'],text=True,cwd=ROOT)
    html=re.sub(r'<script\b[^>]*>.*?</script>','',html,flags=re.S)
    html=html.replace('/assets/styles.css?v=18',(ROOT/'web/static/styles.css').as_uri())
    boot="""window.presenceData={servers:[{available:true,ready:true,label:'<img src=x onerror=alert(1)>'}],unavailable:0};
    window.fetch=async()=>({ok:true,json:async()=>window.presenceData});
    window.setInterval=fn=>{window.refreshPresence=fn;return1};""".replace('return1','return 1')
    html=html.replace('</body>','<script>'+boot+(ROOT/'web/static/servers.js').read_text()+'</script></body>')
    with tempfile.TemporaryDirectory(prefix='gemma-presence-') as temp:
        path=Path(temp)/'index.html';path.write_text(html)
        browser=await local_browser.launch(headless=True,user_data_dir=Path(temp)/'profile',
            preserve_user_data_dir=False,accept_downloads=False,viewport_width=1280,viewport_height=900,
            args=['--disable-background-networking','--disable-component-update'])
        client=None
        try:
            client=await Stagehand.create(browser=browser,model=forbidden)
            page=(await browser.context.pages())[0];await page.goto(path.as_uri())
            await asyncio.sleep(.2)
            checks=await page.evaluate("""(async()=>{
              const list=document.getElementById('serverList'),status=document.getElementById('serverStatus');
              const safe=list.textContent.includes('<img')&&!list.querySelector('img');
              window.presenceData={servers:[{available:true,ready:false,label:'Desktop'}],unavailable:1};
              await window.refreshPresence();
              const inactive=list.textContent.includes('Desktop')&&list.textContent.includes('inactive');
              window.presenceData={servers:[{available:true,ready:false,setup_pending:true,label:'Pending'}],unavailable:0};
              await window.refreshPresence();
              const pending=list.textContent.includes('finish helper setup');
              window.presenceData={servers:[],unavailable:2};await window.refreshPresence();
              const absent=!list.children.length&&status.textContent.includes('2');
              window.fetch=async()=>{throw new Error('offline')};await window.refreshPresence();
              return {literal_label:safe,inactive_visible:inactive,absent_removed:absent,
                connection_loss:status.textContent.includes('Chat remains available'),
                right_hand_card:document.getElementById('toolsPanel').contains(list),pending_visible:pending};
            })()""")
            assert len(checks)==6 and all(checks.values()),checks
            (ROOT/'benchmarks/helper-presence-browser.json').write_text(json.dumps(checks,indent=2)+'\n')
            print(checks)
        finally:
            if client: await client.close()
            await browser.close()


if __name__=='__main__':asyncio.run(main())
