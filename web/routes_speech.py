"""Transcribe an explicitly recorded browser microphone clip locally."""

import tempfile
import threading
from pathlib import Path

from flask import Blueprint, request


speech_api = Blueprint("speech_api", __name__)
_model = None
_lock = threading.Lock()
FORMATS = {".webm", ".ogg", ".mp4", ".m4a", ".wav"}


@speech_api.post("/api/transcribe")
def transcribe():
    global _model
    audio = request.files.get("audio")
    if audio is None:
        return {"error": "No recording received"}, 400
    suffix = Path(audio.filename or "recording.webm").suffix.lower()
    if suffix not in FORMATS:
        return {"error": "Unsupported recording format"}, 400
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        path = Path(handle.name)
        audio.save(handle)
    try:
        with _lock:
            if _model is None:
                import whisper

                _model = whisper.load_model("small")
            text = _model.transcribe(str(path), fp16=False)["text"].strip()
        return {"text": text}
    finally:
        path.unlink(missing_ok=True)
