"""File-only Kokoro startup/response and C-backed JSON/base64 transport baselines."""

import argparse
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import resource
import signal
import statistics
import subprocess
import sys
import time
import tracemalloc
import wave

ROOT = Path(__file__).resolve().parents[1]
TEXT = "Please keep the invoice for seventeen euros and fifty cents, and move the appointment to Monday."


def child() -> dict:
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", KOKORO_RUNTIME="mlx")
    from voice_engine import KokoroVoice
    began = time.perf_counter()
    engine = KokoroVoice(voice="af_bella", speed=1.2)
    ready = time.perf_counter()
    rows = []
    try:
        for index in range(2):
            started = time.perf_counter()
            with contextlib.redirect_stdout(io.StringIO()):
                encoded = engine.speak(TEXT, return_audio=True)
            elapsed = (time.perf_counter()-started)*1000
            data = base64.b64decode(encoded, validate=True)
            with wave.open(io.BytesIO(data), "rb") as audio:
                seconds = audio.getnframes()/audio.getframerate()
                assert audio.getnchannels() == 1 and audio.getsampwidth() == 2
            rows.append({"request": index+1, "synthesize_and_ipc_ms": round(elapsed, 2),
                         "audio_bytes": len(data), "audio_seconds": seconds})
    finally:
        engine.close()
    scale = 1024**2 if sys.platform == "darwin" else 1024
    return {"startup_ms": round((ready-began)*1000, 2), "requests": rows,
            "process_peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/scale,
            "largest_child_peak_rss_mib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/scale,
            "worker_exited": engine.worker.poll() is not None}


def transport(seconds: int) -> dict:
    # Same response shape, without synthesis/model imports; timed before allocation probe.
    with io.BytesIO() as data:
        with wave.open(data, "wb") as audio:
            audio.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            audio.writeframes(bytes(seconds*24000*2))
        wav = data.getvalue()
    def roundtrip():
        wire = json.dumps({"ok": True, "audio": base64.b64encode(wav).decode("ascii")})
        return base64.b64decode(json.loads(wire)["audio"], validate=True)
    assert roundtrip() == wav
    samples = []
    for _ in range(5):
        began = time.perf_counter()
        for _ in range(10): roundtrip()
        samples.append((time.perf_counter()-began)*100)
    tracemalloc.start()
    assert roundtrip() == wav
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"audio_seconds": seconds, "wav_bytes": len(wav),
            "median_codec_ms": round(statistics.median(samples), 3), "peak_traced_bytes": peak,
            "limits": "Warm C-backed base64/JSON encode/decode only; no pipe, SSE, browser or model. Synthetic PCM bytes preserved."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--transport-only", action="store_true")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("tts-boundary-results.json"))
    args = parser.parse_args()
    if args.child:
        print(json.dumps(child()))
        return
    if args.runs < 1:
        parser.error("--runs must be positive")
    rows = []
    if not args.transport_only:
        for _ in range(args.runs):
            process = subprocess.Popen([sys.executable, "-m", "benchmarks.tts_boundary", "--child"],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
            try:
                stdout, stderr = process.communicate(timeout=90)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
                raise
            if process.returncode:
                raise RuntimeError("Kokoro boundary trial failed: "+stderr[-1000:])
            rows.append(json.loads(stdout))
    report = {"voice": "af_bella", "speed": 1.2, "runs": rows,
              "transport": [transport(seconds) for seconds in (1, 10, 60)],
              "limits": "Sequential fresh parent/MLX worker per trial, two same-text requests each. Existing local Bella only; no playback, microphone, download, model/voice selection change or parallel Gemma. First/warm utterances differ in backend cache state. RSS high-water excludes total physical/GPU memory. Transport baseline alone is not a Rust/C++ ranking."}
    if rows:
        report["medians"] = {key: round(statistics.median(row[key] for row in rows), 2)
            for key in ("startup_ms", "process_peak_rss_mib", "largest_child_peak_rss_mib")}
        report["medians"].update({name: round(statistics.median(row["requests"][index]["synthesize_and_ipc_ms"] for row in rows), 2)
            for index, name in enumerate(("first_request_ms", "second_request_ms"))})
    args.output.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report.get("medians", report["transport"]), indent=2))


if __name__ == "__main__":
    main()
