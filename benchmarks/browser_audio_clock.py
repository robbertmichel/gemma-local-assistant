"""Check real Chrome's silent Web Audio clock before loading model weights."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import time

from browser_agent.ownership import browser_environment


async def run(output, silent_sink=False):
    from stagehand import Stagehand, local_browser
    if output.exists():
        raise FileExistsError('Preserve earlier audio clock results')
    async def forbidden(*args, **kwargs):
        raise AssertionError('No model calls')
    results = []
    modes = ((True, False),) if silent_sink else ((True, True), (True, False), (False, True))
    for headless, muted in modes:
        with browser_environment(os.environ) as environment:
            browser = client = None
            try:
                flags = ['--autoplay-policy=no-user-gesture-required',
                         '--disable-background-networking', '--disable-component-update']
                if muted:
                    flags.append('--mute-audio')
                browser = await local_browser.launch(headless=headless,
                    ignore_default_args=['--mute-audio'],
                    user_data_dir=Path(environment['GEMMA_BROWSER_PROFILE']),
                    preserve_user_data_dir=True, accept_downloads=False, args=flags)
                client = await Stagehand.create(browser=browser, model=forbidden)
                page = (await browser.context.pages())[0]
                fixture = Path(environment['GEMMA_BROWSER_PROFILE'])/'clock.html'
                fixture.write_text('<!doctype html><title>Local audio clock</title>')
                await page.goto(fixture.as_uri())
                options = "{sinkId:{type:'none'}}" if silent_sink else "{}"
                await page.evaluate("window.clock=new AudioContext("+options+");window.ended=false;const source=clock.createBufferSource();source.buffer=clock.createBuffer(1,clock.sampleRate,clock.sampleRate);source.connect(clock.destination);source.onended=()=>{window.ended=true};clock.resume();source.start()")
                began = time.monotonic()
                await asyncio.sleep(3)
                row = await page.evaluate('({clock_seconds:clock.currentTime,state:clock.state,ended:window.ended,sink:clock.sinkId,secure:window.isSecureContext})')
                row.update(headless=headless, muted=muted, silent_sink=silent_sink, wall_seconds=time.monotonic()-began)
                results.append(row)
                output.write_text(json.dumps(results, indent=2)+'\n')
                output.chmod(0o600)
                print(row, flush=True)
            finally:
                try:
                    if client:
                        await client.close()
                finally:
                    if browser:
                        await browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--silent-sink', action='store_true')
    args = parser.parse_args()
    asyncio.run(run(args.output, args.silent_sink))
