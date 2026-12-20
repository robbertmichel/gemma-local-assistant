"""Optional Apple SpeechAnalyzer adapter; never downloads assets implicitly."""

import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import time

from gemma_config import setting
from voice.build_apple_speech import EXECUTABLE


class AppleSpeechError(RuntimeError):
    """An actionable setup or analysis failure from the native helper."""


def configured_backend() -> str:
    """Prefer Apple on modern Macs; keep an explicit compatibility override."""
    major = platform.mac_ver()[0].split(".")[0]
    modern_mac = platform.system() == "Darwin" and major.isdigit() and int(major) >= 26
    value = setting("asr", "backend", "GEMMA_STT_BACKEND")
    return ("apple" if modern_mac else "whisper") if value == "auto" else value


def run_helper(arguments: list[str], timeout: float = 120) -> dict:
    if platform.system() != "Darwin" or int(platform.mac_ver()[0].split(".")[0] or 0) < 26:
        raise AppleSpeechError("Apple speech requires macOS 26 or newer. Use the Whisper backend.")
    if not EXECUTABLE.is_file():
        raise AppleSpeechError("Apple speech helper is missing. Rerun installation or python -m native_build --apple-speech on this Mac.")
    try:
        reply = subprocess.run([str(EXECUTABLE), *arguments], capture_output=True,
                               text=True, timeout=timeout, check=False)
        result = json.loads(reply.stdout)
    except subprocess.TimeoutExpired as exc:
        raise AppleSpeechError("Apple speech timed out. Check installed language models or use Whisper.") from exc
    except (OSError, ValueError) as exc:
        raise AppleSpeechError("Apple speech helper could not return a valid result. Rebuild it on this Mac.") from exc
    if not isinstance(result, dict) or result.get("ok") is not True or reply.returncode:
        detail = result.get("error") if isinstance(result, dict) else None
        raise AppleSpeechError(detail if isinstance(detail, str) else "Apple speech helper failed.")
    return result


def transcribe_file(path: Path, *, locale: str = "en-US", engine: str = "auto",
                    retention: str = "while-in-use") -> dict:
    """Normalize browser audio, then invoke a bounded file-only analysis process."""
    if not re.fullmatch(r"[a-zA-Z]{2,3}(?:[-_][a-zA-Z0-9]{2,8})*", locale):
        raise AppleSpeechError("Choose a supported Apple speech locale such as en-US or nl-NL.")
    if engine not in {"auto", "transcriber", "dictation"}:
        raise AppleSpeechError("Apple speech engine must be auto, transcriber or dictation.")
    if retention not in {"while-in-use", "lingering"}:
        raise AppleSpeechError("Apple recording retention must be while-in-use or lingering.")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AppleSpeechError("FFmpeg is missing; install it before transcribing browser recordings.")
    began = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="gemma-apple-speech-") as temporary:
        wav = Path(temporary) / "input.wav"
        try:
            subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(path),
                            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
                           capture_output=True, timeout=60, check=True)
        except (OSError, subprocess.SubprocessError) as exc:
            raise AppleSpeechError("The recording could not be decoded as audio.") from exc
        normalized = time.perf_counter()
        result = run_helper(["transcribe", str(wav), locale, engine, retention])
    if not isinstance(result.get("text"), str) or result.get("engine") not in {"transcriber", "dictation"}:
        raise AppleSpeechError("Apple speech helper returned an invalid transcript result.")
    return {"text": result["text"], "backend": "apple-" + result["engine"],
            "retention": retention,
            "locale": result.get("locale", locale), "timings": {
                "normalize_ms": round((normalized-began)*1000, 2),
                "helper_ms": round((time.perf_counter()-normalized)*1000, 2),
                "total_ms": round((time.perf_counter()-began)*1000, 2)},
            "analysis_timings": result.get("timings", {})}
