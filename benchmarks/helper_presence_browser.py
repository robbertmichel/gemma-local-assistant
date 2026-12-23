"""Exercise the actual server card in Chrome with synthetic presence responses."""

import asyncio
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]


async def main(output):
    if output.exists():raise FileExistsError('Preserve earlier browser results')
    from stagehand import Stagehand, local_browser
    async def forbidden(*_args,**_kwargs): raise AssertionError('No model calls in browser check')
    html=subprocess.check_output([str(ROOT/'.venv-app/bin/python'),'-c',
        'from web.app import app;from unittest.mock import patch;'
        'app.config.update(TESTING=True,TEST_WEB_AUTH_BYPASS=True);'
        'rows=[dict(id="local",label="This Mac"),dict(id="one",label="Laptop"),dict(id="two",label="Desktop")];'
        '\nwith patch("helper_presence.saved_servers",return_value=rows): print(app.test_client().get("/").get_data(as_text=True))'],text=True,cwd=ROOT)
    html=re.sub(r'<script\b[^>]*>.*?</script>','',html,flags=re.S)
    html=re.sub(r'/assets/styles.css\?v=\d+',(ROOT/'web/static/styles.css').as_uri(),html)
    boot="""document.documentElement.dataset.theme='dark';
    window.presenceData={servers:[{id:'local',available:true,ready:true,label:'This Mac'},
      {id:'one',available:true,ready:true,label:'<img src=x onerror=alert(1)>'},
      {id:'two',available:true,ready:false,label:'Desktop'}],unavailable:0};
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
              const original=[...list.children],height=list.getBoundingClientRect().height;
              const card=document.getElementById('serverCard'),local=document.querySelector('.local-card');
              const placement=local.nextElementSibling===card&&card.nextElementSibling.id==='openWebUI'
                &&document.querySelector('.sidebar').contains(list)&&!document.getElementById('toolsPanel').contains(list);
              const inactive=list.textContent.includes('Desktop')&&list.textContent.includes('inactive');
              window.presenceData.servers[1]={id:'one',label:'Laptop',available:true,ready:false,setup_pending:true};
              await window.refreshPresence();
              const pending=list.textContent.includes('Finish helper setup');
              window.presenceData.servers=window.presenceData.servers.map(row=>({...row,available:false,ready:false}));
              await window.refreshPresence();
              const retained=list.children.length===3&&original.every((node,i)=>node===list.children[i]);
              window.fetch=async()=>{throw new Error('offline')};await window.refreshPresence();
              return {literal_label:safe,inactive_visible:inactive,offline_retained:retained,
                connection_loss:status.textContent.includes('Chat remains available'),
                sidebar_placement:placement,pending_visible:pending,
                stable_height:height===list.getBoundingClientRect().height,
                failure_retains_names:list.children.length===3&&list.textContent.includes('Desktop')};
            })()""")
            assert len(checks)==8 and all(checks.values()),checks
            await page.screenshot(path=output.with_suffix('.png'))
            output.write_text(json.dumps(checks,indent=2)+'\n')
            print(checks)
        finally:
            if client: await client.close()
            await browser.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    asyncio.run(main(parser.parse_args().output))
