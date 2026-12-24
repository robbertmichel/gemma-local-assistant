"""Real Chrome acceptance against the isolated app and real local model."""

import argparse
import asyncio
import base64
import json
from pathlib import Path
import tempfile

ROOT=Path(__file__).resolve().parents[1]


async def probe(url: str,output: Path, *, silent_sink=False) -> None:
    from stagehand import Stagehand,local_browser
    async def no_browser_model(*args,**kwargs):raise AssertionError('Browser automation must not call an AI model')
    report={'status':'running','checks':[],
            'audio_output':'explicit silent sink' if silent_sink else 'default muted output',
            'physical_audio_verified':False};browser=None;client=None;page=None
    def save():output.write_text(json.dumps(report,indent=2)+'\n')
    async def check(name,prompt,predicate):
        before=await page.evaluate('state.history.length')
        began=asyncio.get_running_loop().time()
        await page.evaluate("document.getElementById('prompt').value="+json.dumps(prompt)+";document.getElementById('sendButton').click()")
        await page.wait_for_function(f'!state.busy && state.history.length>{before}',timeout=180000)
        answer=await page.evaluate('state.lastReply')
        row={'name':name,'passed':bool(predicate(answer)),'answer':answer,
             'seconds':asyncio.get_running_loop().time()-began}
        report['checks'].append(row);save();print(name,row['passed'],flush=True)
        if not row['passed']:raise AssertionError(name)
    async def upload(name,data,mime):
        blob=base64.b64encode(data).decode()
        await page.evaluate("(()=>{const data=Uint8Array.from(atob("+json.dumps(blob)+"),c=>c.charCodeAt(0));"
            "const transfer=new DataTransfer();transfer.items.add(new File([data],"+json.dumps(name)+",{type:"+json.dumps(mime)+"}));"
            "const input=document.getElementById('fileInput');input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));})()")
        await page.wait_for_function('state.attachment?.name==='+json.dumps(name),timeout=15000)
    save()
    with tempfile.TemporaryDirectory(prefix='gemma-sdk-chrome-') as temporary:
        try:
            browser=await local_browser.launch(headless=True,user_data_dir=Path(temporary)/'profile',
                preserve_user_data_dir=False,accept_downloads=False,args=['--mute-audio',
                '--autoplay-policy=no-user-gesture-required','--disable-background-networking','--disable-component-update'])
            client=await Stagehand.create(browser=browser,model=no_browser_model)
            page=(await browser.context.pages())[0]
            await page.add_init_script("localStorage.setItem('gemma.speak','false');localStorage.setItem('gemma.internet','false');")
            await page.goto(url)
            await page.wait_for_function("typeof state!=='undefined'",timeout=15000)
            if silent_sink:
                await page.evaluate("state.audioContext=new AudioContext({sinkId:{type:'none'}})")
            await check('streaming','Reply with exactly READY and nothing else.',lambda text:'READY' in text)
            await check('history-seed','Memo token: MINT-42. Reply only SAVED.',lambda text:'SAVED' in text)
            await check('history-recall','What was the memo token? Reply only that token.',lambda text:'MINT-42' in text)
            await upload('qualification.txt',b'Archive receipt: OAK-13. The approved amount is thirteen euros.','text/plain')
            await check('text-upload','From the attached file, return only the archive receipt.',lambda text:'OAK-13' in text)
            await page.evaluate("document.getElementById('removeAttachment').click()")
            await upload('qualification.png',(ROOT/'benchmarks/model-qualification-card.png').read_bytes(),'image/png')
            await check('image-upload','What is in this image? State the number of blue circles and red squares.',
                lambda text:('3' in text or 'three' in text.lower()) and ('2' in text or 'two' in text.lower()))
            await page.evaluate("document.getElementById('prompt').value='Count from one to five hundred, one number per line.';document.getElementById('sendButton').click()")
            await page.wait_for_function("state.busy && [...document.querySelectorAll('.message.assistant .message-content')].at(-1)?.textContent.length>0",timeout=120000)
            began=asyncio.get_running_loop().time()
            await page.evaluate("document.getElementById('stopButton').click()")
            await page.wait_for_function('!state.busy',timeout=15000)
            stopped=await page.evaluate("state.requestId===null && [...document.querySelectorAll('.message.assistant')].at(-1)?.textContent.includes('Stopped.')")
            idle=False
            for _ in range(100):
                idle=await page.evaluate("fetch('/qualification/slots').then(reply=>reply.json()).then(rows=>rows.every(row=>!row.is_processing))")
                if idle:break
                await asyncio.sleep(.05)
            report['checks'].append({'name':'stop-button','passed':stopped,
                'backend_idle':idle,'seconds':asyncio.get_running_loop().time()-began});save()
            if not stopped or not idle:raise AssertionError('Stop button/backend idle')
            await check('stop-recovery','Reply with exactly RECOVERED and nothing else.',lambda text:'RECOVERED' in text)
            await page.evaluate("window.__audioProbe=[];const original=queueAudio;queueAudio=(data,timing)=>{window.__audioProbe.push({riff:atob(data).slice(0,4),bytes:atob(data).length});return original(data,timing)};document.getElementById('speakToggle').checked=true;document.getElementById('speakToggle').dispatchEvent(new Event('change'))")
            await check('spoken-reply','Say exactly: Nora paid thirteen euros.',lambda text:'Nora' in text)
            await page.wait_for_function("window.__audioProbe.some(item=>item.riff==='RIFF' && item.bytes>44) && state.audioPending===0",timeout=30000)
            report['checks'].append({'name':'browser-audio-decode','passed':True,
                'audio':await page.evaluate('window.__audioProbe')});save()
            await page.evaluate("document.getElementById('speakToggle').checked=false")
            await check('chart-route','Make a bar chart of sales: January 12, February 9.',lambda text:bool(text))
            chart=await page.evaluate("({spec:state.history.at(-1).images.find(item=>item.type==='visualization')?.spec,rendered:document.querySelectorAll('.message-visualization').length})")
            points={point['x']:point['y'] for point in (chart.get('spec') or {}).get('points',[])}
            passed=points=={'January':12,'February':9} and chart['rendered']>0
            report['checks'].append({'name':'chart-data-and-render','passed':passed});save()
            if not passed:raise AssertionError('Chart data/rendering')
            report['status']='complete'
        except BaseException as error:
            report.update(status='failed',error=type(error).__name__+': '+str(error))
            if page is not None:
                try:report['diagnostic']=await page.evaluate("({lastReply:state.lastReply,busy:state.busy,toast:document.getElementById('toast').textContent,audioProbe:window.__audioProbe,audioPending:state.audioPending,audioState:state.audioContext?.state,audioTime:state.audioContext?.currentTime,speak:document.getElementById('speakToggle').checked})")
                except Exception:pass
            raise
        finally:
            save()
            try:
                if client is not None:await client.close()
            finally:
                if browser is not None:await browser.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--silent-sink',action='store_true')
    args=parser.parse_args()
    if args.output.exists():raise ValueError('Preserve earlier browser results')
    asyncio.run(probe(args.url,args.output,silent_sink=args.silent_sink))
