"""Muted real Chrome speech/Stop trial; no browser-model or microphone calls."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import time


async def run(url, output):
    from stagehand import Stagehand, local_browser
    if output.exists():
        raise FileExistsError('Preserve earlier workflow results')
    async def forbidden(*args, **kwargs):
        raise AssertionError('No browser model calls')
    report = {'status': 'running', 'turns': [], 'checks': {}}
    browser = client = page = None
    def save():
        output.write_text(json.dumps(report, indent=2) + '\n')
    save()
    try:
        browser = await local_browser.launch(headless=True,
            ignore_default_args=['--mute-audio'],
            user_data_dir=Path(os.environ['GEMMA_BROWSER_PROFILE']),
            preserve_user_data_dir=True, accept_downloads=False,
            args=['--autoplay-policy=no-user-gesture-required',
                  '--disable-background-networking', '--disable-component-update'])
        client = await Stagehand.create(browser=browser, model=forbidden)
        page = (await browser.context.pages())[0]
        await page.add_init_script("localStorage.setItem('gemma.speak','true');localStorage.setItem('gemma.internet','false')")
        await page.goto(url)
        await page.wait_for_function("typeof state!=='undefined'", timeout=15000)
        await page.evaluate("state.audioContext=new AudioContext({sinkId:{type:'none'}});state.audioContext.resume()")
        report['audio_output'] = 'Chrome silent processing sink on loopback; no physical speaker output'
        await page.evaluate("window.audioReceipt=[];const original=queueAudio;queueAudio=(data,timing)=>{audioReceipt.push({ms:performance.now(),riff:atob(data).slice(0,4),bytes:atob(data).length});return original(data,timing)}")
        async def send(prompt):
            await page.evaluate("document.getElementById('prompt').value=" + json.dumps(prompt) + ";document.getElementById('sendButton').click()")
        async def ready(label):
            start = time.monotonic()
            before = await page.evaluate('audioReceipt.length')
            await send('Reply with exactly READY and nothing else.')
            await page.wait_for_function(f'audioReceipt.length>{before} && !!state.audioSource', timeout=120000)
            first = time.monotonic() - start
            report['current_turn'] = {'label': label, 'first_playback_observed_seconds': first}
            save()
            await page.wait_for_function('!state.busy && !state.audioSource && state.audioPending===0', timeout=120000)
            answer = await page.evaluate('state.lastReply')
            report['turns'].append({'label': label, 'answer': answer,
                'first_playback_observed_seconds': first, 'finished_seconds': time.monotonic()-start})
            save()
            if answer.strip() != 'READY':
                raise AssertionError('Fixed READY response failed')
        await ready('fresh speech engine; fresh process, filesystem caches uncontrolled')
        await ready('repeat; installed retention policy')
        await send('Explain how community gardens are organised. Write about 800 words in complete sentences.')
        await page.wait_for_function('!!state.audioSource', timeout=120000)
        report['generation_busy_at_stop'] = await page.evaluate('state.busy')
        report['native_busy_at_stop'] = await page.evaluate("fetch('/qualification/slots').then(r=>r.json()).then(rows=>rows.some(row=>row.is_processing))")
        start = time.monotonic()
        await page.evaluate("document.getElementById('stopButton').click()")
        await page.wait_for_function('!state.busy && !state.audioSource && state.audioPending===0', timeout=30000)
        report['stop_seconds'] = time.monotonic()-start
        for _ in range(300):
            idle = await page.evaluate("fetch('/qualification/slots').then(r=>r.json()).then(rows=>rows.every(row=>!row.is_processing))")
            if idle:
                break
            await asyncio.sleep(.1)
        report['native_idle_seconds_after_stop'] = time.monotonic()-start
        if not idle:
            raise AssertionError('Native generation did not become idle')
        await asyncio.sleep(2)
        report['checks']['no_late_playback'] = await page.evaluate('!state.audioSource && state.audioPending===0')
        await ready('fresh reply after Stop')
        audio = await page.evaluate('audioReceipt')
        report['checks']['wav_audio'] = bool(audio) and all(row['riff']=='RIFF' and row['bytes']>44 for row in audio)
        report['checks']['stop_and_recovery'] = True
        if not all(report['checks'].values()):
            raise AssertionError('Browser voice checks failed')
        report['status'] = 'complete'
    except BaseException as error:
        report.update(status='failed', error=type(error).__name__+': '+str(error))
        if page:
            try:
                report['diagnostic'] = await page.evaluate("({reply:state.lastReply,busy:state.busy,pending:state.audioPending,speaking:!!state.audioSource,speak:document.getElementById('speakToggle').checked,toast:document.getElementById('toast').textContent,audio:window.audioReceipt})")
            except Exception:
                pass
        raise
    finally:
        save()
        try:
            if client:
                await client.close()
        finally:
            if browser:
                await browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(run(args.url, args.output))
