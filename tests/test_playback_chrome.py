"""Optional real Chrome/WebAudio Stop regression; no microphone, model or playback.

Run directly with .venv-stagehand315/bin/python tests/test_playback_chrome.py.
Chrome output is muted; an isolated localhost fixture serves the actual app.
"""

import asyncio
import base64
from http.server import ThreadingHTTPServer
import io
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import wave

_fixture = importlib.util.spec_from_file_location(
    'playback_fixture', Path(__file__).with_name('test_recording_chrome.py'))
_module = importlib.util.module_from_spec(_fixture)
_fixture.loader.exec_module(_module)
FixtureHandler, ROOT = _module.FixtureHandler, _module.ROOT


async def probe(url):
    from stagehand import Stagehand, local_browser
    async def forbidden(*args, **kwargs):
        raise AssertionError('No model calls in this browser regression')
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as wav:
        wav.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
        wav.writeframes(b'\x00\x00' * 24000)
    encoded = base64.b64encode(stream.getvalue()).decode()
    with tempfile.TemporaryDirectory(prefix='gemma-playback-chrome-') as name:
        browser = await local_browser.launch(headless=True, user_data_dir=Path(name)/'profile',
            args=['--autoplay-policy=no-user-gesture-required', '--mute-audio',
                  '--disable-background-networking', '--disable-component-update'])
        client = None
        try:
            client = await Stagehand.create(browser=browser, model=forbidden)
            page = (await browser.context.pages())[0]
            await page.goto(url)
            await page.wait_for_function("typeof queueAudio==='function' && typeof state!=='undefined'", timeout=5000)
            result = await page.evaluate("""(async()=>{
                const encoded=ENCODED;
                state.audioContext=new AudioContext();
                const button=document.getElementById('stopButton');
                let remoteStops=0;
                const original=window.fetch;
                window.fetch=async(url,...args)=>{if(url==='/api/chat/stop')remoteStops++;return original(url,...args);};
                setBusy(true);queueAudio(encoded);queueAudio(encoded);setBusy(false);
                await new Promise(resolve=>setTimeout(resolve,80));
                const visibleDuringPlayback=!button.classList.contains('hidden')&&!button.disabled;
                const playing=!!state.audioSource;
                button.click();await state.audioQueue;
                const stopped=!state.audioSource&&state.audioPending===0&&button.classList.contains('hidden');
                state.stopRequested=false;queueAudio(encoded);
                const freshVisible=!button.classList.contains('hidden');
                await state.audioQueue;
                const endedHidden=button.classList.contains('hidden');
                await state.audioContext.close();
                return {visibleDuringPlayback,playing,stopped,freshVisible,endedHidden,localStopOnly:remoteStops===0};
            })()""".replace('ENCODED', json.dumps(encoded)))
            assert all(result.values()) and len(result) == 6, result
            print(json.dumps({'status':'passed','checks':result,
                'scope':'Actual app DOM and Chrome WebAudio; synthetic muted WAV, no live model/microphone'}))
        finally:
            try:
                if client:
                    await client.close()
            finally:
                await browser.close()


def main():
    FixtureHandler.html = subprocess.check_output([str(ROOT/'.venv-app/bin/python'), '-c',
        'from web.app import app; app.config.update(TESTING=True,TEST_WEB_AUTH_BYPASS=True); print(app.test_client().get("/").data.decode())'], cwd=ROOT, timeout=15)
    server = ThreadingHTTPServer(('127.0.0.1', 0), FixtureHandler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        asyncio.run(probe(f'http://127.0.0.1:{server.server_port}'))
    finally:
        server.shutdown(); server.server_close(); worker.join(timeout=2)


if __name__ == '__main__':
    main()
