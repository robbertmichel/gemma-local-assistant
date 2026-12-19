"""Same Kokoro samples: browser WebAudio versus an optional Swift player."""

import argparse
import array
import asyncio
import base64
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import io
import json
from pathlib import Path
import statistics
import tempfile
import threading
import time
import wave

from benchmarks.swift_audio_client import ROOT,NativePlayer,footprint,tree_memory

HERE=Path(__file__).resolve().parent
SOURCE=ROOT/'web/data/asr-tests/kokoro-full-reference.wav'


class PageHandler(BaseHTTPRequestHandler):
    full='';short=''
    def log_message(self,*_args): pass
    def do_GET(self):
        if self.path in ('/full','/short'):
            body=json.dumps({'audio':self.full if self.path=='/full' else self.short}).encode();kind='application/json'
        else:
            body=b'<!doctype html><title>Kokoro audio test</title><p>Kokoro playback comparison</p>';kind='text/html'
        self.send_response(200);self.send_header('Content-Type',kind);self.end_headers();self.wfile.write(body)


def fixtures(directory: Path) -> dict:
    wav=SOURCE.read_bytes()
    assert hashlib.sha256(wav).hexdigest()=='61b18c92cc264439f526eb8d81c4adf3f5045c6efa36ab21f1118c149cf46349'
    with wave.open(io.BytesIO(wav)) as reader:
        assert reader.getparams()[:3]==(1,2,24000)
        pcm=reader.readframes(reader.getnframes())
    integers=array.array('h');integers.frombytes(pcm)
    floats=array.array('f',(value/32768 for value in integers))
    clip=directory/'kokoro-quarter-second.wav'
    with wave.open(str(clip),'wb') as writer:
        writer.setparams((1,2,24000,0,'NONE','not compressed'));writer.writeframes(pcm[:12000])
    return dict(audio_sha256=hashlib.sha256(wav).hexdigest(),
        expected_float32_sha256=hashlib.sha256(floats.tobytes()).hexdigest(),
        frames=len(integers),sample_rate=24000,voice='af_bella',speed=1.2,
        full=base64.b64encode(wav).decode(),short=base64.b64encode(clip.read_bytes()).decode(),clip=str(clip))


def native_checks(player: NativePlayer, source: dict) -> dict:
    file=player.request('inspect',path=str(SOURCE));encoded=player.request('inspect',audio=source['full'])
    assert file['float32_sha256']==encoded['float32_sha256']==source['expected_float32_sha256']
    assert not player.request('inspect',audio='!!!!')['ok']
    assert not player.request('inspect',path='/missing/gemma-benchmark.wav')['ok']
    epoch=player.request('status')['generation']
    for identity in ['first','second']:
        assert player.request('play',id=identity,generation=epoch,path=source['clip'])['ok']
    assert not player.request('play',id='first',generation=epoch,path=source['clip'])['ok']
    player.event('complete','first');player.event('complete','second')
    assert player.request('status')['pending']==0
    assert player.request('play',id='old',generation=epoch,path=str(SOURCE))['ok']
    player.event('render','old');assert player.request('stop',generation=epoch+1)['ok']
    assert not player.request('play',id='late',generation=epoch,path=str(SOURCE))['ok']
    assert player.request('play',id='new',generation=epoch+1,path=str(SOURCE))['ok']
    player.event('render','new');assert player.request('status')['pending']==1
    assert player.request('release',generation=epoch+2)['ok']
    status=player.request('status');assert status['pending']==0 and not status['engine_running']
    return dict(decoded_samples_identical=True,natural_queue=True,duplicate_rejected=True,
        invalid_audio_rejected=True,late_generation_rejected=True,old_completion_did_not_clear_new=True,
        released=True,ignored_callbacks=status['ignored_callbacks'])


async def run(audible: bool) -> None:
    from stagehand import Stagehand,local_browser
    async def forbidden(*_args,**_kwargs): raise AssertionError('Audio comparison must not invoke a model')
    with tempfile.TemporaryDirectory(prefix='gemma-swift-audio-') as name:
        directory=Path(name);source=fixtures(directory)
        PageHandler.full=source['full'];PageHandler.short=source['short']
        server=ThreadingHTTPServer(('127.0.0.1',0),PageHandler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        browser=None;client=None
        try:
            browser=await local_browser.launch(headless=True,user_data_dir=directory/'chrome',
                preserve_user_data_dir=False,accept_downloads=False,
                args=['--disable-background-networking','--disable-component-update',
                      '--autoplay-policy=no-user-gesture-required','--js-flags=--expose-gc'])
            client=await Stagehand.create(browser=browser,model=forbidden)
            page=(await browser.context.pages())[0]
            await page.goto(f'http://127.0.0.1:{server.server_port}')
            app=(ROOT/'web/static/app.js').read_text()
            setup="""(async()=>{
              const state={audioGeneration:0,audioPending:0,audioSource:null,audioContext:null,
                audioQueue:Promise.resolve(),wake:null};
              window.audioErrors=[];function toast(message){window.audioErrors.push(message);}
              function wakeStatus(){}
              window.fullMessage=await fetch('/full').then(r=>r.text());
              window.shortMessage=await fetch('/short').then(r=>r.text());
            """+app[app.index('function stopSpeech('):app.index('async function api(')]+(HERE/'swift_audio_browser.js').read_text()+";return true;})()"
            await page.evaluate(setup)
            result=await compare(page,source,audible)
            (HERE/'swift-audio-results.json').write_text(json.dumps(result,indent=2)+'\n')
            print(json.dumps(result.get('summary',{}),indent=2))
        finally:
            try:
                if client: await client.close()
            finally:
                if browser: await browser.close()
                server.shutdown();server.server_close()


async def one_case(page,source: dict,player: NativePlayer,mode: str,epoch: int,identity: str) -> tuple:
    await page.evaluate('gc()')
    if mode=='browser':
        row=await page.evaluate('audioProbe.browserPlay()')
        row.update(await page.evaluate('audioProbe.observedRender()'))
    else:
        arguments=dict(path=str(SOURCE)) if mode=='swift_file' else dict(audio=source['full'])
        began=time.perf_counter()
        row=player.request('play',id=identity,generation=epoch,volume=0,**arguments)
        assert row['ok'],row
        row.update(player.event('render',identity))
        row['client_render_observed_ms']=(time.perf_counter()-began)*1000
    memory=tree_memory();helper=memory['processes'].get(str(player.process.pid),footprint(player.process.pid))
    common={key:memory[key]-helper[key] for key in ('rss_bytes','charged_bytes')}
    row['memory']=dict(common_browser_and_driver=common,swift_helper=helper,
        scenario_total={key:common[key]+(0 if mode=='browser' else helper[key]) for key in common})
    if mode=='browser': row['stop']=await page.evaluate('audioProbe.browserStop()')
    else:
        epoch+=1;row['stop']=player.request('stop',generation=epoch)
        assert row['stop']['pending']==0 and not row['stop']['playing']
    return row,epoch


async def compare(page,source: dict,audible: bool) -> dict:
    evidence=dict(source={key:value for key,value in source.items() if key not in ('full','short','clip')},
        startup=[],runs=[],checks=[],status='running',
        limits='Same saved Kokoro audio; synthesis unchanged. Scheduling/render clocks are not physical audible latency. Browser UI retained; process RSS may double-count shared pages. OS audio-service memory excluded.')
    target=HERE/'swift-audio-results.json'
    import platform
    evidence['environment']=dict(platform=platform.platform(),python=platform.python_version(),
        native_build=json.loads((ROOT/'.native-runtime/builds.json').read_text())['audio-player'],
        app_audio_source_sha256=hashlib.sha256((ROOT/'web/static/app.js').read_bytes()).hexdigest())
    decoded=await page.evaluate('audioProbe.fidelity()')
    assert decoded['frames']==source['frames'] and decoded['sample_rate']==source['sample_rate'],decoded
    assert decoded['max_sample_error']<1/32768 and decoded['asymmetric_mismatches']==0,decoded
    evidence['browser_decoded']=decoded
    for trial in range(3):
        browser_start=await page.evaluate('audioProbe.resetAudio()')
        player=NativePlayer();epoch=0
        try:
            evidence['startup'].append(dict(trial=trial,browser=browser_start,swift_ready_ms=player.startup_ms))
            modes=['browser','swift_file','swift_base64']
            order=modes[trial:]+modes[:trial]
            for iteration in range(4):
                for mode in order:
                    row,epoch=await one_case(page,source,player,mode,epoch,f't{trial}i{iteration}{mode}')
                    row.update(mode=mode,trial=trial,iteration=iteration)
                    evidence['runs'].append(row)
                    target.write_text(json.dumps(evidence,indent=2)+'\n')
            evidence['checks'].append(dict(trial=trial,native=native_checks(player,source),
                browser=await page.evaluate('audioProbe.queueChecks()')))
            assert not await page.evaluate('window.audioErrors')
            if audible and trial==2:
                await page.evaluate("audioProbe.browserPlay('full',0.25)")
                await asyncio.sleep(1);await page.evaluate('audioProbe.browserStop()')
                epoch=player.request('status')['generation']
                assert player.request('play',id='audition',generation=epoch,path=str(SOURCE),volume=.25)['ok']
                player.event('render','audition');await asyncio.sleep(1)
                player.request('stop',generation=epoch+1)
                evidence['brief_device_playback_requested']=True
        finally: player.close()
    evidence['summary']=summarize(evidence)
    evidence['status']='complete'
    return evidence


def summarize(evidence: dict) -> dict:
    result={}
    for mode in ('browser','swift_file','swift_base64'):
        rows=[row for row in evidence['runs'] if row['mode']==mode and row['iteration']>0]
        result[mode]=dict(samples=len(rows),median_schedule_ms=statistics.median(r['schedule_ms'] for r in rows),
            median_transfer_and_schedule_ms=statistics.median(r.get('roundtrip_ms',r['schedule_ms']) for r in rows),
            median_client_render_observed_ms=statistics.median(r.get('client_render_observed_ms',r['render_observed_ms']) for r in rows),
            median_decode_ms=statistics.median(r['decode_ms'] for r in rows),
            median_render_observed_ms=statistics.median(r['render_observed_ms'] for r in rows if r.get('render_observed_ms') is not None),
            median_stop_handler_ms=statistics.median(r['stop'].get('api_ms',r['stop'].get('handled_ms')) for r in rows),
            median_scenario_charged_bytes=statistics.median(r['memory']['scenario_total']['charged_bytes'] for r in rows),
            median_scenario_rss_bytes=statistics.median(r['memory']['scenario_total']['rss_bytes'] for r in rows),
            median_swift_charged_bytes=statistics.median(r['memory']['swift_helper']['charged_bytes'] for r in rows))
    result['cold_native_schedule_ms']=[r['schedule_ms'] for r in evidence['runs'] if r.get('cold_engine')]
    result['browser_context_startup_ms']=[r['browser']['startup_ms'] for r in evidence['startup']]
    result['swift_process_ready_ms']=[r['swift_ready_ms'] for r in evidence['startup']]
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audible',action='store_true',help='Play one brief excerpt on each backend after muted timing')
    asyncio.run(run(parser.parse_args().audible))
