"""Transcribe an explicitly recorded browser microphone clip locally."""

import tempfile
import threading
import os
import shutil
from pathlib import Path

from flask import Blueprint, request


speech_api = Blueprint("speech_api", __name__)
_model = None
_lock = threading.Lock()
FORMATS = {".webm", ".ogg", ".mp4", ".m4a", ".wav"}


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
        with _lock:
            if _model is None:
                import whisper

                _model = whisper.load_model("small")
            try:
                options = {"fp16": False}
                if request.form.get("wake") == "1":
                    options.update(initial_prompt="Hey Gemma. Bye Gemma.",
                                   condition_on_previous_text=False)
                text = _model.transcribe(str(path), **options)["text"].strip()
            except FileNotFoundError as exc:
                if exc.filename == "ffmpeg":
                    return {"error": "FFmpeg could not be started. Restart Gemma and try again."}, 503
                raise
        return {"text": text}
    finally:
        path.unlink(missing_ok=True)
