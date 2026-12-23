"""Isolated Chrome view-control checks; never starts a model or microphone."""

import argparse
import asyncio
import json
from pathlib import Path
import platform
import tempfile

ROOT = Path(__file__).resolve().parents[1]


async def run(output):
    from stagehand import Stagehand, local_browser
    output = output.resolve()
    if not output.is_relative_to(ROOT/'.native-runtime') or output.exists():
        raise ValueError('Choose a new private result path')
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    async def forbidden(*args, **kwargs):
        raise AssertionError('This trial must not call a model')
    with tempfile.TemporaryDirectory(prefix='visual-controls-', dir=output.parent) as temporary:
        browser = await local_browser.launch(headless=True,
            user_data_dir=Path(temporary)/'profile', preserve_user_data_dir=False,
            accept_downloads=False, viewport_width=1100, viewport_height=900,
            args=['--disable-background-networking', '--disable-component-update',
                  '--js-flags=--expose-gc', '--enable-precise-memory-info'])
        client = None
        try:
            client = await Stagehand.create(browser=browser, model=forbidden)
            page = (await browser.context.pages())[0]
            await page.goto((ROOT/'benchmarks/visual_controls.html').as_uri())
            checks = await page.evaluate((ROOT/'tests/visual_controls_browser_checks.js').read_text())
            await page.reload()
            assert await page.evaluate("document.querySelector('[aria-selected=true]').textContent") == 'Original'
            assert await page.evaluate("document.querySelector('[data-chart-view=data]').getAttribute('aria-pressed')") == 'true'
            await page.evaluate("document.querySelector('[role=tab]').focus()")
            await page.key_press('ARROWRIGHT')
            assert await page.evaluate("document.activeElement.textContent") == 'Revised'
            await page.key_press('END')
            assert await page.evaluate("document.activeElement.textContent") == 'Diff'
            await page.evaluate("document.getElementById('command').value='show line chart';document.getElementById('command').focus()")
            await page.key_press('ENTER')
            assert await page.evaluate("document.getElementById('commandStatus').textContent") == 'Showing line.'
            performance = await page.evaluate("""(async () => {
              gc();const before=performance.memory.usedJSHeapSize,times=[];
              for(let i=0;i<6;i++) {
                const start=performance.now();
                GemmaVisualTrial.execute(i%2?'show bar chart':'show line chart');
                await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                times.push(performance.now()-start);
              }
              gc();return {command_to_two_frames_ms:times,
                retained_js_heap_delta_bytes:performance.memory.usedJSHeapSize-before};
            })()""")
            checks['checks'] += ['reload selections', 'real keyboard arrows/end/Enter']
            report = dict(architecture=platform.machine(), checks=checks, performance=performance,
                limits='Synthetic isolated page; JS heap excludes DOM/native/GPU/OS memory. External observer records process/host views. No full-app, live microphone or independent screen-reader acceptance.')
            with output.open('x') as stream:
                json.dump(report, stream, indent=2)
            print(json.dumps(report), flush=True)
        finally:
            try:
                if client:
                    await client.close()
            finally:
                await browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    asyncio.run(run(parser.parse_args().output))
