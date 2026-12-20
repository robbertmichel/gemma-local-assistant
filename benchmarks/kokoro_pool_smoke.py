"""Bounded real production-pool reuse/Stop recovery, WAVs only, no playback."""

import base64
import contextlib
import io
import json
import sys
import threading
import time
import wave

from benchmarks.inference_runtime import footprint
from benchmarks.kokoro_retention_worker import LONG
from voice.retention import acquire_voice, release_idle, warm_enabled
from web.chat import SpeechQueue


def run():
    assert warm_enabled(), 'Run only on a configured16GiB+ Mac'
    processes, engines, rows, audio = [], [], [], []
    def remember(engine):
        if engine not in engines:
            engines.append(engine); processes.append(engine.worker)
    def turn(text, old=None):
        began = time.perf_counter()
        queue = SpeechQueue('af_bella', True, on_audio=audio.append)
        try:
            queue._load_engine()
            engine = queue.engine.engine
            remember(engine)
            if old is not None:
                old.cancel()
            queue.add(text)
        finally:
            queue.close()
        rows.append(dict(text=text, wav_ready_ms=(time.perf_counter()-began)*1000,
                         pid=engine.worker.pid, idle_worker=footprint(engine.worker.pid)))
        return queue
    try:
        first = turn('Hello. I am ready to help.')
        second = turn('Hello. I am ready to help.', old=first)
        assert rows[0]['pid'] == rows[1]['pid'] and len(audio) == 2
        for encoded in audio:
            with wave.open(io.BytesIO(base64.b64decode(encoded, validate=True)), 'rb') as wav:
                assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 24000)
                assert wav.getnframes() > 0
        event, entered, errors = threading.Event(), threading.Event(), []
        lease = acquire_voice(voice='af_bella', speed=1.2, cancelled=event)
        remember(lease.engine)
        def synthesize():
            entered.set()
            try: lease.speak(LONG*12, return_audio=True)
            except BaseException as exc:
                errors.append(dict(type=type(exc).__name__, message=str(exc)))
        thread = threading.Thread(target=synthesize)
        thread.start()
        assert entered.wait(1)
        time.sleep(0.1)
        assert thread.is_alive(), 'Stop must exercise an in-flight call'
        began = time.perf_counter()
        event.set(); lease.stop(); thread.join(3); lease.close()
        stop_ms = (time.perf_counter()-began)*1000
        assert not thread.is_alive() and errors
        assert errors[0]['type'] == 'InterruptedError' or errors[0] == dict(
            type='RuntimeError', message='MLX Kokoro worker exited unexpectedly')
        assert processes[0].poll() is not None
        turn('Recovered and ready to help.')
        assert rows[-1]['pid'] != rows[0]['pid']
        return dict(status='passed', rows=rows, stop_join_ms=stop_ms,
                    stop_error=errors, worker_count=len(processes),
                    limits='One speech-only production-pool smoke on24GiB/M5. WAV ready, not acoustic onset; no full-chat/Intel/16GiB/energy/quality-equivalence qualification.')
    finally:
        release_idle()
        assert all(process.poll() is not None for process in processes)
        assert all(stream.closed for engine in engines for stream in
                   (engine.worker.stdin, engine.worker.stdout, engine.worker_log))


if __name__ == '__main__':
    with contextlib.redirect_stdout(sys.stderr):
        result = run()
    result['all_workers_reaped_and_handles_closed'] = True
    print(json.dumps(result))
