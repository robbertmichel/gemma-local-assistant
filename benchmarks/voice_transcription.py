"""Offline Whisper baseline; cached weights only, no microphone or downloads.

Run from the repository root with .venv-app/bin/python -m
benchmarks.voice_transcription --output /private/tmp/voice-baseline.json
Optional --audio supplies a consented recording; output contains no transcript.
"""

import argparse
import json
from pathlib import Path
import platform
import resource
import time


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path,
                        default=Path.home() / ".cache/whisper/small.pt")
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.weights.is_file():
        parser.error("Cached weights missing; this benchmark never downloads models")
    if args.runs < 1 or args.threads < 1:
        parser.error("runs and threads must be positive")
    if args.audio and not args.audio.is_file():
        parser.error("Audio file missing")
    started = time.perf_counter()
    import numpy as np
    import whisper
    import torch
    from voice.transcription import wake_text

    imported = time.perf_counter()
    torch.set_num_threads(args.threads)
    model = whisper.load_model(str(args.weights), device="cpu")
    loaded = time.perf_counter()
    audio = whisper.load_audio(str(args.audio)) if args.audio else np.zeros(48000, dtype=np.float32)
    rows = []
    for _ in range(args.runs):
        began = time.perf_counter()
        result = model.transcribe(audio, fp16=False, temperature=0.0,
                                  initial_prompt="Hey Gemma. Bye Gemma.",
                                  condition_on_previous_text=False)
        rows.append({"transcribe_ms": round((time.perf_counter()-began)*1000, 2),
                     "raw_nonempty": bool(result["text"].strip()),
                     "filtered_nonempty": bool(wake_text(result))})
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report = {"platform": platform.platform(), "machine": platform.machine(),
              "python": platform.python_version(), "whisper": whisper.__version__,
              "device": "cpu", "threads": args.threads, "weights": args.weights.name,
              "input": "provided recording" if args.audio else "synthetic silence",
              "audio_seconds": len(audio)/16000,
              "imports_ms": round((imported-started)*1000,2),
              "model_load_ms": round((loaded-imported)*1000,2),
              "peak_process_rss_mib": round(rss/(1024**2 if platform.system()=="Darwin" else 1024),2),
              "runs": rows,
              "limits": "Process high-water RSS, not physical footprint or total app memory. CPU only; no playback, chat, capture or accuracy assessment."}
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
