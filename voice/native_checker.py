"""Bounded whisper.cpp checker adapter; no model downloads or compilation."""

import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zlib

from voice.build_native_checker import EXECUTABLE, MODEL


def available() -> bool:
    return EXECUTABLE.is_file() and MODEL.is_file()


def checked_result(result: dict) -> dict:
    if not isinstance(result, dict) or result.get("model") != "base" or not isinstance(result.get("segments"), list):
        raise ValueError("Invalid native checker result")
    texts = []
    reliable = bool(result["segments"])
    for segment in result["segments"]:
        if not isinstance(segment, dict) or not isinstance(segment.get("text"), str):
            raise ValueError("Invalid native checker segment")
        text = segment["text"]
        if re.fullmatch(r"\s*\[(?:BLANK_AUDIO|SILENCE|MUSIC)\]\s*", text, re.I):
            reliable = False
            continue
        silence, logprob = segment.get("no_speech_prob"), segment.get("avg_text_logprob")
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
               for value in (silence, logprob)):
            reliable = False
            continue
        if not 0 <= silence <= 1 or logprob > 0:
            raise ValueError("Invalid native checker confidence")
        if silence >= 0.6:
            reliable = False
            continue  # Do not present non-speech hallucinations as an alternate request.
        encoded = text.encode()
        compression = len(encoded) / len(zlib.compress(encoded))
        reliable = reliable and logprob >= -1.0 and compression <= 2.4
        texts.append(text)
    text = "".join(texts).strip()
    return {"text": text, "reliable": bool(text) and reliable, "model": "base",
            "backend": "whisper.cpp", "confidence_policy": "native-text-logprob-v1",
            "helper_peak_rss_bytes": result.get("peak_rss_bytes")}


def transcribe_file(path: Path, locale: str = "en-US", *, weights: Path | None = None) -> dict:
    weights = weights or MODEL
    if not EXECUTABLE.is_file() or not weights.is_file():
        raise RuntimeError("Native checker is missing. Rerun installation or select the Python checker.")
    if not re.fullmatch(r"[a-zA-Z]{2,3}(?:[-_][a-zA-Z0-9]{2,8})*", locale):
        raise ValueError("Choose a supported speech locale")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is missing; rerun installation")
    began = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="gemma-native-check-") as temporary:
        pcm = Path(temporary)/"input.f32"
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(path),
                        "-t", "601", "-ar", "16000", "-ac", "1", "-f", "f32le",
                        "-c:a", "pcm_f32le", str(pcm)], capture_output=True, check=True, timeout=30)
        normalized = time.perf_counter()
        reply = subprocess.run([str(EXECUTABLE), str(weights), str(pcm),
                                locale.split("-")[0].split("_")[0].lower()],
                               capture_output=True, text=True, check=True,
                               timeout=max(1, 120-(normalized-began)))
        result = checked_result(json.loads(reply.stdout))
    finished = time.perf_counter()
    return {**result, "total_ms": round((finished-began)*1000, 2),
            "timings": {"normalize_ms": round((normalized-began)*1000, 2),
                        "helper_ms": round((finished-normalized)*1000, 2)}}


if __name__ == "__main__":
    audio, weights, locale = sys.argv[1:]
    print(json.dumps(transcribe_file(Path(audio), locale, weights=Path(weights))))
