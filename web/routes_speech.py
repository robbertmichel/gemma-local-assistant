"""Transcribe an explicitly recorded browser microphone clip locally."""

import tempfile
import threading
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from flask import Blueprint, request
from voice.transcription import wake_text
from voice.apple_transcription import AppleSpeechError, configured_backend, run_helper, transcribe_file
from web.transcription_checks import start_check
from web.asr_test_recordings import preserve_recording


speech_api = Blueprint("speech_api", __name__)
_model = None
_lock = threading.Lock()
FORMATS = {".webm", ".ogg", ".mp4", ".m4a", ".wav"}


@speech_api.get("/api/speech/status")
def speech_status():
    backend = configured_backend()
    if backend == "whisper":
        from voice.small_transcription import available, configured_backend as small_backend
        try:
            native = small_backend() == "cpp"
        except ValueError as exc:
            return {"error": str(exc)}, 503
        return {"backend": backend, "engine": "whisper.cpp-small" if native else "whisper-python",
                "model_loaded": False if native else _model is not None,
                **({"native_ready": available()} if native else {})}
    if backend != "apple":
        return {"error": "GEMMA_STT_BACKEND must be whisper or apple"}, 503
    arguments = ["status"]
    if "locale" in request.args:
        locale = request.args["locale"]
        engine = request.args.get("engine", "auto")
        if not re.fullmatch(r"[a-zA-Z]{2,3}(?:[-_][a-zA-Z0-9]{2,8})*", locale) or engine not in {"auto", "transcriber", "dictation"}:
            return {"error": "Choose a valid locale and auto, transcriber or dictation engine."}, 400
        arguments.extend([locale, engine])
    try:
        return {"backend": backend, "apple": run_helper(arguments, timeout=15)}
    except AppleSpeechError as exc:
        return {"error": str(exc)}, 503


def ensure_ffmpeg() -> bool:
    """Find Homebrew FFmpeg when Finder launches the app with a minimal PATH."""
    if shutil.which("ffmpeg"):
        return True
    for directory in ("/opt/homebrew/bin", "/usr/local/bin"):
        executable = Path(directory) / "ffmpeg"
        if executable.is_file() and os.access(executable, os.X_OK):
            os.environ["PATH"] = directory + os.pathsep + os.environ.get("PATH", "")
            return True
    return False


@speech_api.post("/api/transcribe")
def transcribe():
    global _model
    started = time.perf_counter()
    audio = request.files.get("audio")
    if audio is None:
        return {"error": "No recording received"}, 400
    suffix = Path(audio.filename or "recording.webm").suffix.lower()
    if suffix not in FORMATS:
        return {"error": "Unsupported recording format"}, 400
    if not ensure_ffmpeg():
        return {"error": "FFmpeg is missing. Install it with brew install ffmpeg, then restart Gemma."}, 503
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        path = Path(handle.name)
        audio.save(handle)
    try:
        saved = None
        if request.form.get("keep_for_tests") == "1" and request.form.get("wake") != "1":
            try:
                saved = preserve_recording(path)
            except OSError:
                return {"error": "The test recording could not be saved. Transcription was not started."}, 503
        backend = configured_backend()
        if backend not in {"whisper", "apple"}:
            return {"error": "GEMMA_STT_BACKEND must be whisper or apple"}, 503
        if backend == "apple":
            if request.form.get("wake") == "1":
                return {"error": "Apple wake listening is not qualified yet. Use Record for reviewed dictation."}, 409
            with _lock:
                try:
                    result = transcribe_file(path, locale=os.getenv("GEMMA_APPLE_LOCALE", "en-US"),
                                             engine=os.getenv("GEMMA_APPLE_SPEECH_ENGINE", "auto"),
                                             retention=os.getenv("GEMMA_APPLE_RETENTION", "while-in-use"))
                except AppleSpeechError as exc:
                    return {"error": str(exc)}, 503
            try:
                result["check"] = start_check(path, result["text"], result.get("locale", "en-US"))
            except Exception:
                result["check"] = {"state": "unavailable", "message": "The second pass could not start. Review and confirm the transcript."}
            if saved:
                result["test_recording"] = saved
            return result
        with _lock:
            acquired = time.perf_counter()
            cold = _model is None or getattr(_model, "loads_per_request", False) is True
            try:
                if _model is None:
                    from voice.small_transcription import load_transcriber
                    _model = load_transcriber()
                native = getattr(_model, "loads_per_request", False) is True
                loaded = time.perf_counter()
                options = {"fp16": False}
                if request.form.get("wake") == "1":
                    options.update(initial_prompt="Hey Gemma. Bye Gemma.",
                                   condition_on_previous_text=False)
                wake = request.form.get("wake") == "1"
                if wake:
                    options.update(temperature=0.0)
                result = _model.transcribe(str(path), **options)
                text = wake_text(result) if wake else result["text"].strip()
                finished = time.perf_counter()
            except FileNotFoundError as exc:
                if exc.filename == "ffmpeg":
                    return {"error": "FFmpeg could not be started. Restart Gemma and try again."}, 503
                raise
            except (RuntimeError, ValueError, subprocess.SubprocessError) as exc:
                return {"error": str(exc)}, 503
            native_times = result.get("timings", {}) if native else {}
            model_ms = native_times.get("model_load_ms", 0) if native else (loaded-acquired)*1000
        return {"text": text, "backend": result.get("backend", "whisper-python"),
            **({"test_recording": saved} if saved else {}), "timings": {
            "cold_model": cold,
            "prepare_and_queue_ms": round((acquired - started) * 1000, 2),
            "model_load_ms": round(model_ms, 2),
            "transcribe_ms": round((finished-loaded)*1000-(model_ms if native else 0), 2),
            **({"native_stages": native_times} if native else {}),
            "total_ms": round((finished - started) * 1000, 2)}}
    finally:
        path.unlink(missing_ok=True)
