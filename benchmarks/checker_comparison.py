"""Offline base-checker comparison; existing weights/binary only, no capture.

Each measurement has a fresh supervisor so RUSAGE_CHILDREN is not a cumulative
maximum from previously measured backends. Transcripts stay in temporary files.
Run with .venv-app/bin/python -m benchmarks.checker_comparison --help.
"""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import resource
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / ".native-runtime/whisper.cpp"


def signature(text: str) -> str:
    normalized = " ".join(re.findall(r"\w+", text.casefold()))
    return hashlib.sha256(normalized.encode()).hexdigest()


def measure(args: argparse.Namespace) -> dict:
    with tempfile.TemporaryDirectory(prefix="gemma-checker-bench-") as temporary:
        output = Path(temporary) / "transcript"
        if args.measure in {"python", "bridge"}:
            module = "voice.whisper_check_worker" if args.measure == "python" else "voice.native_checker"
            weights = args.weights if args.measure == "python" else args.native_weights
            command = [sys.executable, "-m", module, str(args.audio), str(weights), args.locale]
        else:
            command = [str(args.binary), "-m", str(args.native_weights), "-t", "2",
                       "-ng", "-nf", "-bs", "1", "-bo", "1", "-mc", "0",
                       "-l", args.locale.split("-")[0].split("_")[0].lower(),
                       "-oj", "-of", str(output), "-f", str(args.audio)]
            if args.measure == "rust":
                command = [str(args.rust_launcher), *command]
        began = time.perf_counter()
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                check=True, timeout=120)
        wall_ms = (time.perf_counter()-began)*1000
        rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        if args.measure in {"python", "bridge"}:
            data = json.loads(result.stdout)
            text = data["text"]
            details = {"timings": data["timings"], "reliable": data["reliable"]}
            if args.measure == "bridge":
                details["helper_peak_rss_mib"] = round(data["helper_peak_rss_bytes"]/1024**2, 2)
        else:
            data = json.loads(output.with_suffix(".json").read_text())
            text = "".join(segment["text"] for segment in data["transcription"]).strip()
            details = {"timing_log": [line for line in result.stderr.splitlines()
                                      if "whisper_print_timings:" in line],
                       "reliable": None}
        return {"backend": args.measure, "wall_ms": round(wall_ms, 2),
                "peak_child_rss_mib": round(rss / (1024**2 if sys.platform == "darwin" else 1024), 2),
                "nonempty": bool(text.strip()), "word_count": len(re.findall(r"\w+", text)),
                "normalized_sha256": signature(text), **details}


def compare_runs(args: argparse.Namespace) -> None:
    rows = []
    backends = ["python", "native"]
    if args.rust_launcher.is_file():
        backends.append("rust")
    if (ROOT/".native-runtime/whisper-checker/GemmaWhisperCheck").is_file():
        backends.append("bridge")
    for index in range(args.runs):
        # Rotate first backend so every implementation starts a round.
        offset = index % len(backends)
        order = backends[offset:] + backends[:offset]
        for backend in order:
            command = [sys.executable, "-m", "benchmarks.checker_comparison",
                       "--measure", backend, "--audio", str(args.audio),
                       "--weights", str(args.weights), "--native-weights", str(args.native_weights),
                       "--binary", str(args.binary), "--locale", args.locale,
                       "--rust-launcher", str(args.rust_launcher)]
            child = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                   check=True, timeout=130)
            rows.append({"round": index+1, **json.loads(child.stdout)})
    summary = {}
    for backend in backends:
        samples = [row for row in rows if row["backend"] == backend]
        summary[backend] = {
            "median_wall_ms": round(statistics.median(row["wall_ms"] for row in samples), 2),
            "median_peak_child_rss_mib": round(statistics.median(row["peak_child_rss_mib"] for row in samples), 2)}
    report = {"platform": platform.platform(), "python": platform.python_version(),
              "locale": args.locale, "threads": 2, "device": "cpu", "model": "multilingual base",
              "audio_sha256": hashlib.sha256(args.audio.read_bytes()).hexdigest(),
              "rust_scope": "Rust exec launcher over identical whisper.cpp binary; not Rust inference kernels",
              "all_normalized_outputs_equal": len({row["normalized_sha256"] for row in rows}) == 1,
              "summary": summary, "runs": rows,
              "limits": ["Fresh processes; OS file/model caches may already be warm. No retained-model warm measurement.",
                         "PyTorch FP32 execution versus converted default F16 native weights; not a language-only comparison.",
                         "Both temperature zero, greedy, no fallback, locale hint and no prior-text context; implementations differ.",
                         "Child process peak RSS excludes the app, Apple services, browser and chat; not physical footprint.",
                         "Native CLI lacks equivalent confidence fields. Equal text does not qualify checker reliability.",
                         "Transcript hashes compare outputs, not correctness. No transcript retained in report."]}
    args.output.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({"summary": summary,
                      "all_normalized_outputs_equal": report["all_normalized_outputs_equal"]}, indent=2))


def probe_nonspeech(output: Path) -> None:
    import math
    import random
    import struct
    import wave
    from voice.native_checker import transcribe_file
    rng = random.Random(42)
    cases = {"quiet_noise": [rng.randint(-30, 30) for _ in range(48000)],
             "tone": [int(3000*math.sin(2*math.pi*440*i/16000)) for i in range(48000)]}
    rows = []
    with tempfile.TemporaryDirectory(prefix="gemma-noise-probe-") as temporary:
        for name, samples in cases.items():
            path = Path(temporary)/f"{name}.wav"
            with wave.open(str(path), "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(16000)
                audio.writeframes(struct.pack("<"+"h"*len(samples), *samples))
            child = subprocess.run([sys.executable, "-m", "voice.whisper_check_worker", str(path),
                                    str(Path.home()/".cache/whisper/base.pt"), "en-US"],
                                   cwd=ROOT, capture_output=True, text=True, check=True, timeout=120)
            for backend, data in (("python", json.loads(child.stdout)), ("bridge", transcribe_file(path))):
                rows.append({"input": name, "backend": backend, "nonempty": bool(data["text"]),
                             "reliable": data["reliable"], "normalized_sha256": signature(data["text"])})
    report = {"seed": 42, "sample_rate": 16000, "frames": 48000, "format": "mono PCM16",
              "noise": "uniform integer -30..30", "tone": "int(3000*sin(2*pi*440*i/16000))",
              "cases": rows, "limits": "One synthetic trial each; not real-room VAD or broad no-speech qualification. Text omitted."}
    output.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--probe-nonspeech", action="store_true", help="Compare deterministic noise/tone confidence")
    parser.add_argument("--weights", type=Path, default=Path.home()/".cache/whisper/base.pt")
    parser.add_argument("--native-weights", type=Path, default=NATIVE/"models/gemma-base/ggml-model.bin")
    parser.add_argument("--binary", type=Path, default=NATIVE/"build-cpu/bin/whisper-cli")
    parser.add_argument("--rust-launcher", type=Path,
                        default=ROOT/".native-runtime/pcm-rust-target/release/checker_launcher")
    parser.add_argument("--locale", default="en-US")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--measure", choices=["python", "native", "rust", "bridge"], help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.probe_nonspeech:
        if not args.output:
            parser.error("--probe-nonspeech requires --output")
        probe_nonspeech(args.output)
        return
    if not args.audio:
        parser.error("--audio is required for a timing comparison")
    args.rust_launcher = args.rust_launcher.resolve()
    if args.measure == "rust" and not args.rust_launcher.is_file():
        parser.error("Build the local Rust assessment launcher first")
    for name in ("audio", "weights", "native_weights", "binary"):
        value = getattr(args, name).resolve()
        if not value.is_file():
            parser.error(f"Missing local {name}: {value}; no downloads are performed")
        setattr(args, name, value)
    if args.runs < 1:
        parser.error("runs must be positive")
    if args.measure:
        print(json.dumps(measure(args)))
        return
    if not args.output:
        parser.error("--output is required")
    compare_runs(args)


if __name__ == "__main__":
    main()
