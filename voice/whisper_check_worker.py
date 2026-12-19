"""One-shot multilingual Whisper base checker; existing local weights only."""

import json
from pathlib import Path
import sys
import time


def transcribe_file(audio: str, weights: str, locale: str) -> dict:
    """Keep the worker boundary testable without importing a model in Flask."""
    if not Path(weights).is_file():
        raise RuntimeError("Cached Whisper base weights are missing")
    began = time.perf_counter()
    import torch
    import whisper

    imported = time.perf_counter()
    torch.set_num_threads(2)
    model = whisper.load_model(weights, device="cpu")
    loaded = time.perf_counter()
    result = model.transcribe(audio, language=locale.split("-")[0].split("_")[0].lower(),
                              temperature=0.0, fp16=False,
                              condition_on_previous_text=False, verbose=None)
    decoded = time.perf_counter()
    segments = result.get("segments", [])
    reliable = bool(segments) and all(
        item.get("no_speech_prob", 1) < 0.6 and
        item.get("avg_logprob", -99) >= -1.0 and
        item.get("compression_ratio", 99) <= 2.4 for item in segments)
    return {"text": result["text"].strip(), "reliable": reliable,
                      "model": "base", "total_ms": round((time.perf_counter()-began)*1000, 2),
                      "timings": {"imports_ms": round((imported-began)*1000, 2),
                                  "load_ms": round((loaded-imported)*1000, 2),
                                  "decode_ms": round((decoded-loaded)*1000, 2)}}


def main() -> None:
    print(json.dumps(transcribe_file(*sys.argv[1:])))


if __name__ == "__main__":
    main()
