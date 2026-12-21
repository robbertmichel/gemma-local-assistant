"""Optional real-browser regression: synthetic audio only, never a microphone.

Run from the repository root with .venv-stagehand315/bin/python -m tests.test_recording_chrome.
Uses installed Chrome, the real app HTML/JS and loopback-only fake API replies.
"""

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import subprocess
import tempfile
import threading
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
PRIMARY = "Hey Gemma, what can you tell me about city builder games?"
ALTERNATIVE = "Hey Gemma, what can you tell me about 2T Builder games?"

SYNTHETIC_MEDIA = """(() => {
  localStorage.setItem('gemma.speak','false');
  localStorage.setItem('gemma.internet','false');
  Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>{
    const context=new AudioContext(), oscillator=context.createOscillator(), gain=context.createGain();
    const destination=context.createMediaStreamDestination();
    gain.gain.value=0.03;
    oscillator.connect(gain);gain.connect(destination);oscillator.start();
    await context.resume();
    gain.gain.setValueAtTime(0,context.currentTime+0.9);
    window.__recordProbe={context,oscillator,stream:destination.stream};
    return destination.stream;
  }}});
})();"""


class FixtureHandler(BaseHTTPRequestHandler):
    html = b""
    def log_message(self, *_args):
        pass

    def reply(self, body: bytes, kind: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self.reply(self.html, "text/html; charset=utf-8")
        elif path.startswith("/assets/"):
            base = ROOT/"web/static"
            source = (base/path.removeprefix("/assets/")).resolve()
            if not source.is_relative_to(base.resolve()) or not source.is_file():
                self.send_error(404)
                return
            self.reply(source.read_bytes(), mimetypes.guess_type(source.name)[0] or "application/octet-stream")
        elif path == "/api/library":
            self.reply(b'{"files":[]}', "application/json")
        elif path == "/api/jobs/check":
            self.reply(json.dumps({"state":"done", "result":{"state":"wording", "needs_clarification":True,
                        "alternative":ALTERNATIVE}}).encode(), "application/json")
        else:
            self.send_error(404)

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path != "/api/transcribe":
            self.send_error(404)
            return
        self.reply(json.dumps({"text":PRIMARY,"check":{"state":"running","job":"check"}}).encode(), "application/json")


async def probe(url: str) -> None:
    from stagehand import Stagehand, local_browser
    async def forbidden_model(*_args, **_kwargs):
        raise AssertionError("This browser regression must not invoke a model")
    with tempfile.TemporaryDirectory(prefix="gemma-recording-chrome-") as temporary:
        browser = await local_browser.launch(headless=True, user_data_dir=Path(temporary)/"profile",
            preserve_user_data_dir=False, accept_downloads=False,
            args=["--autoplay-policy=no-user-gesture-required", "--mute-audio",
                  "--disable-background-networking", "--disable-component-update"])
        client = None
        try:
            client = await Stagehand.create(browser=browser, model=forbidden_model)
            page = (await browser.context.pages())[0]
            await page.add_init_script(SYNTHETIC_MEDIA)
            await page.goto(url)
            await page.evaluate("document.getElementById('micButton').click()")
            try:
                await page.wait_for_function("document.getElementById('prompt').value.includes('city builder')", timeout=12000)
            except Exception:
                diagnostic = await page.evaluate("""({
                    prompt:document.getElementById('prompt').value,
                    button:document.getElementById('micButton').textContent,
                    toast:document.getElementById('toast').textContent,
                    diff:typeof window.GemmaTranscriptionReview?.changedWords,
                    probe:window.__recordProbe ? {state:window.__recordProbe.context.state,
                        time:window.__recordProbe.context.currentTime} : null
                })""")
                print(json.dumps({"failure_context":diagnostic}))
                raise
            await page.wait_for_function("document.getElementById('transcriptionCheck').textContent.includes('🤬 Whisper heard:')", timeout=5000)
            result = await page.evaluate("""({
                prompt:document.getElementById('prompt').value,
                review:document.getElementById('transcriptionCheck').textContent,
                recording:document.getElementById('micButton').classList.contains('recording'),
                track:window.__recordProbe.stream.getAudioTracks()[0].readyState
            })""")
            assert result["prompt"] == PRIMARY, result
            assert not result["recording"] and result["track"] == "ended", result
            assert "🤬 Whisper heard: 2T" in result["review"], result
            assert "🤬 Whisper heard: "+ALTERNATIVE not in result["review"], result
            assert "Second pass:" not in result["review"] and "First pass:" not in result["review"], result
            await page.evaluate("[...document.querySelectorAll('#transcriptionCheck button')].find(button=>button.textContent==='Use Whisper text').click()")
            assert await page.evaluate("document.getElementById('prompt').value") == ALTERNATIVE
            saved = [{"role":"user", "content":PRIMARY, "speechAlternative":ALTERNATIVE}]
            await page.evaluate("state.history="+json.dumps(saved)+";restoreChat()")
            restored = await page.evaluate("document.querySelector('#messages .message-content').textContent")
            assert restored == PRIMARY+"\n\n🤬 Whisper heard: 2T", restored
            await page.evaluate("window.__recordProbe.oscillator.stop();window.__recordProbe.context.close()")
            print(json.dumps({"passed":True,"scope":"Real Chrome MediaRecorder/WebAudio with synthetic stream and fake ASR API; no microphone/model", "result":result}))
        finally:
            try:
                if client:
                    await client.close()
            finally:
                await browser.close()


def main() -> None:
    command = [str(ROOT/".venv-app/bin/python"), "-c",
               "from web.app import app; print(app.test_client().get('/',base_url='http://127.0.0.1:8765').data.decode())"]
    FixtureHandler.html = subprocess.check_output(command, cwd=ROOT, timeout=15)
    assert b"<!doctype html>" in FixtureHandler.html.lower()
    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        asyncio.run(probe(f"http://127.0.0.1:{server.server_port}"))
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


if __name__ == "__main__":
    main()
