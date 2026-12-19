"""Compare existing text readline with bounded JSON framing on real local pipes."""

import argparse
import base64
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import threading
import time
import tracemalloc

from voice.worker_protocol import ResponseReader


def transfer(backend: str, wire: bytes) -> dict:
    reader, writer = os.pipe()
    errors = []
    def send():
        try:
            data, offset = memoryview(wire), 0
            while offset < len(data):
                offset += os.write(writer, data[offset:])
        except OSError as exc:
            errors.append(str(exc))
        finally:
            os.close(writer)
    sender = threading.Thread(target=send)
    sender.start()
    try:
        with os.fdopen(reader, "r", encoding="utf-8") as stream:
            result = json.loads(stream.readline()) if backend == "readline" else ResponseReader(stream).read(timeout=5)
    finally:
        sender.join(timeout=2)
    if sender.is_alive() or errors:
        raise RuntimeError("Pipe sender did not finish cleanly")
    return result


def measure(backend: str, seconds: int) -> dict:
    payload = base64.b64encode(bytes(seconds*24000*2)).decode("ascii")
    wire = (json.dumps({"ok": True, "audio": payload})+"\n").encode()
    assert transfer(backend, wire)["audio"] == payload
    samples = []
    for _ in range(5):
        began = time.perf_counter()
        for _ in range(3):
            assert transfer(backend, wire)["audio"] == payload
        samples.append((time.perf_counter()-began)*1000/3)
    scale = 1024**2 if sys.platform == "darwin" else 1024
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/scale
    tracemalloc.start()
    assert transfer(backend, wire)["audio"] == payload
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"backend": backend, "audio_seconds": seconds, "wire_bytes": len(wire),
            "median_ms": round(statistics.median(samples), 3), "peak_traced_bytes": peak,
            "process_peak_rss_mib": round(rss, 2), "payload_equal": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["readline", "bounded"])
    parser.add_argument("--seconds", type=int, choices=[1, 10, 60], default=1)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.backend:
        print(json.dumps(measure(args.backend, args.seconds)))
        return
    if args.runs < 1:
        parser.error("--runs must be positive")
    rows = []
    backends = ("readline", "bounded")
    for seconds in (1, 10, 60):
        for index in range(args.runs):
            for backend in backends[index%2:]+backends[:index%2]:
                result = subprocess.run([sys.executable, "-m", "benchmarks.worker_ipc", "--backend", backend,
                    "--seconds", str(seconds)], cwd=Path(__file__).resolve().parents[1],
                    capture_output=True, text=True, timeout=30, check=True)
                rows.append({**json.loads(result.stdout), "round": index+1})
    summary = {str(seconds): {backend: {key: statistics.median(row[key] for row in rows
        if row["backend"] == backend and row["audio_seconds"] == seconds)
        for key in ("median_ms", "peak_traced_bytes", "process_peak_rss_mib")}
        for backend in backends} for seconds in (1, 10, 60)}
    report = {"rows": rows, "summary": summary,
        "limits": "Synthetic PCM16 24kHz mono-sized base64 response, real pipe and writer thread. Three fresh processes per option/size, alternating first backend; five warm batches per process. No model/playback/SSE/browser or Rust/C++ implementation. Codec payload must match exactly. RSS includes fixture/interpreter and is sampled before tracemalloc; traced values omit native allocations."}
    Path(__file__).with_name("worker-ipc-results.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
