"""Compare exact float32 PCM conversion and full WAV output, without models."""

import argparse
import json
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import timeit
import tracemalloc
import warnings

import numpy as np

from voice.audio_pcm import pcm16, wav_audio


def process_memory(backend: str) -> dict:
    audio = np.random.default_rng(42).random(1440000, dtype=np.float32)
    audio *= 2.4
    audio -= 1.2
    divisor = 1024**2 if sys.platform == "darwin" else 1024
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor
    output = wav_audio([audio], 24000, backend)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor
    return {"backend": backend, "baseline_peak_rss_mib": round(before, 2),
            "peak_rss_mib": round(peak, 2), "wav_bytes": len(output)}


def metrics(action, repeats: int = 7, number: int = 100) -> dict:
    action()  # Load libraries/allocator separately from warm processing.
    samples = timeit.repeat(action, repeat=repeats, number=number)
    tracemalloc.start()
    result = action()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del result
    return {"median_us": round(statistics.median(samples)*1e6/number, 3),
            "min_us": round(min(samples)*1e6/number, 3),
            "max_us": round(max(samples)*1e6/number, 3),
            "peak_traced_bytes": peak}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measure-memory", choices=["numpy", "c", "rust"])
    args = parser.parse_args()
    if args.measure_memory:
        print(json.dumps(process_memory(args.measure_memory)))
        return
    rng = np.random.default_rng(42)
    edges = np.array([0, -0.0, -1, 1, -2, 2, np.inf, -np.inf, np.nan,
                      np.nextafter(np.float32(1), np.float32(0))], dtype=np.float32)
    check = np.concatenate([edges, rng.uniform(-2, 2, 1_000_000).astype(np.float32)])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        expected = pcm16(check, "numpy").tobytes()
    correctness = {backend: pcm16(check, backend).tobytes() == expected for backend in ("c", "rust")}
    if not all(correctness.values()):
        raise RuntimeError("Native PCM output differs; reject candidate")
    rows = []
    for samples in (24000, 240000, 1440000):
        audio = rng.uniform(-1.2, 1.2, samples).astype(np.float32)
        reference = wav_audio([audio], 24000, "numpy")
        for backend in ("numpy", "c", "rust"):
            if wav_audio([audio], 24000, backend) != reference:
                raise RuntimeError("WAV bytes differ; reject candidate")
            rows.append({"samples": samples, "backend": backend,
                         "pcm": metrics(lambda: pcm16(audio, backend)),
                         "wav": metrics(lambda: wav_audio([audio], 24000, backend), number=30)})
    memory = []
    for _ in range(3):
        for backend in ("numpy", "c", "rust"):
            child = subprocess.run([sys.executable, "-m", "benchmarks.pcm_comparison",
                                    "--measure-memory", backend], capture_output=True,
                                   text=True, check=True, timeout=30)
            memory.append(json.loads(child.stdout))
    report = {"platform": platform.platform(), "numpy": np.__version__, "repeats": 7,
              "fresh_process_memory": memory,
              "correctness": correctness, "rows": rows,
              "limits": "Warm local synthetic microbenchmark; includes ctypes call/output allocation. Traced Python/NumPy allocation excludes native code pages and allocator RSS. Not synthesis, IPC, playback or whole-app latency. Fixed backend order may bias small differences."}
    output = Path(__file__).with_name("pcm-comparison.json")
    output.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
