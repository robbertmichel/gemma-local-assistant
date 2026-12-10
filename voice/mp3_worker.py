"""Stream local Kokoro audio through FFmpeg into one MP3 file."""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import mlx.core as mx
import numpy as np
from mlx_audio.tts.utils import load_model

from voice.mlx_worker import MODEL_PATH
from voice.speed import DEFAULT_SPEED, speech_speed


def export() -> Path:
    settings = json.loads(sys.stdin.readline())
    speed = speech_speed(settings.get("speed", DEFAULT_SPEED))
    destination = Path(settings["output"]).expanduser().resolve()
    if destination.suffix.lower() != ".mp3" or not destination.parent.is_dir():
        raise ValueError("Choose an MP3 path in an existing folder")
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    if not Path(ffmpeg).exists():
        raise RuntimeError("FFmpeg is missing; install it with brew install ffmpeg")
    with contextlib.redirect_stdout(sys.stderr):
        model = load_model(str(MODEL_PATH))
    if mx.default_device() != mx.gpu:
        raise RuntimeError("MLX is not using the Metal GPU")
    handle = tempfile.NamedTemporaryFile(suffix=".mp3", dir=destination.parent, delete=False)
    temporary = Path(handle.name)
    handle.close()
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "f32le",
               "-ar", str(model.sample_rate), "-ac", "1", "-i", "pipe:0",
               "-codec:a", "libmp3lame", "-b:a", "128k", str(temporary)]
    try:
        encoder = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        count = 0
        try:
            for line in sys.stdin:
                text = json.loads(line).get("text", "").strip()
                if not text:
                    continue
                count += 1
                with contextlib.redirect_stdout(sys.stderr):
                    for result in model.generate(text, voice=settings["voice"],
                                                 lang_code=settings["lang_code"],
                                                 speed=speed):
                        encoder.stdin.write(np.asarray(result.audio, dtype=np.float32).tobytes())
                encoder.stdin.write(np.zeros(int(model.sample_rate * 0.12),
                                             dtype=np.float32).tobytes())
        except Exception:
            encoder.kill()
            raise
        finally:
            encoder.stdin.close()
        error = encoder.stderr.read().decode(errors="replace")
        if encoder.wait() or not count:
            raise RuntimeError(error or "No speech was generated")
        os.replace(temporary, destination)
        return destination
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        path = export()
        print(json.dumps({"ok": True, "path": str(path)}))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        raise SystemExit(1)
