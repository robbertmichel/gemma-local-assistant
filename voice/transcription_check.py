"""Compare an Apple transcript with a separate multilingual Whisper base pass."""

from gemma_config import setting

import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE_WEIGHTS = Path.home() / ".cache" / "whisper" / "base.pt"


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def compare(primary: str, second: dict) -> dict:
    """Agreement is supporting evidence, not proof; a mismatch never replaces text."""
    alternative = second.get("text")
    if not isinstance(alternative, str) or not isinstance(second.get("reliable"), bool):
        raise ValueError("Whisper checker returned an invalid result")
    report = {"model": "base", "alternative": alternative,
              "backend": second.get("backend", "python"),
              "needs_clarification": False, "worker_ms": second.get("total_ms")}
    if not second["reliable"]:
        return {**report, "state": "uncertain", "needs_clarification": True}
    if words(primary) == words(alternative):
        return {**report, "state": "agree"}
    if re.findall(r"\d+(?:[.,]\d+)*", primary) != re.findall(r"\d+(?:[.,]\d+)*", alternative):
        return {**report, "state": "different", "needs_clarification": True}
    return {**report, "state": "wording", "meaning": "unassessed",
            "needs_clarification": True}


def check_file(path: Path, primary: str, locale: str) -> dict:
    try:
        backend = setting("asr", "checker_backend", "GEMMA_WHISPER_CHECK_BACKEND")
        if backend == "cpp":
            from voice.native_checker import transcribe_file
            return compare(primary, transcribe_file(path, locale))
        if backend != "python":
            raise ValueError("GEMMA_WHISPER_CHECK_BACKEND must be python or cpp")
        if not BASE_WEIGHTS.is_file():
            raise RuntimeError("Python Whisper base weights are missing; rerun installation.")
        reply = subprocess.run([sys.executable, "-m", "voice.whisper_check_worker",
                                str(path), str(BASE_WEIGHTS), locale], cwd=ROOT,
                               capture_output=True, text=True, timeout=120, check=True)
        second = json.loads(reply.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError("The local Whisper base check could not finish. Please review the Apple transcript.") from exc
    return compare(primary, second)


def availability_error() -> str | None:
    """Check selected assets without importing inference frameworks or building."""
    backend = setting("asr", "checker_backend", "GEMMA_WHISPER_CHECK_BACKEND")
    if backend == "cpp":
        from voice.native_checker import available
        return None if available() else "C++ Whisper checker files are missing. Rerun installation to build them locally; review the Apple transcript."
    if backend == "python":
        return None if BASE_WEIGHTS.is_file() else "Python Whisper base weights are missing. Review the Apple transcript."
    return "GEMMA_WHISPER_CHECK_BACKEND must be cpp or python. Review the Apple transcript."
