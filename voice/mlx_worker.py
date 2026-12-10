"""Persistent MLX/Metal Kokoro worker; one JSON request per line."""

import contextlib
import base64
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import mlx.core as mx
import numpy as np
from mlx_audio.tts.utils import load_model

from model_profiles import SMALL, active_profile
from voice import DEFAULT_VOICE
from voice.speed import DEFAULT_SPEED, speech_speed


MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "kokoro-82m-v1.0-fp16"


def send(value: dict) -> None:
    sys.stdout.write(json.dumps(value) + "\n")
    sys.stdout.flush()


def wav_audio(chunks: list[np.ndarray], sample_rate: int) -> bytes:
    """Encode a spoken sentence for playback by the browser or desktop."""
    if not chunks:
        return b""
    audio = np.concatenate(chunks)
    samples = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    output_bytes = io.BytesIO()
    with wave.open(output_bytes, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(samples.tobytes())
    return output_bytes.getvalue()


def _stop_worker(_signum, _frame):
    raise SystemExit(0)


def play_audio(wav: bytes, *, direct: bool = False) -> None:
    if not wav:
        return
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temporary:
        path = temporary.name
        temporary.write(wav)
    command = ["/usr/bin/afplay", path]
    if not direct:
        command = ["launchctl", "asuser", str(os.getuid()), *command]
    previous_handler = signal.signal(signal.SIGTERM, _stop_worker)
    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
    finally:
        signal.signal(signal.SIGTERM, previous_handler)
        os.unlink(path)



def main() -> None:
    small = active_profile() == SMALL
    if small:
        mx.set_cache_limit(0)
    with contextlib.redirect_stdout(sys.stderr):
        model = load_model(str(MODEL_PATH))
    if mx.default_device() != mx.gpu:
        raise RuntimeError("MLX is not using the Metal GPU")
    send({"ready": True, "sample_rate": model.sample_rate})
    for line in sys.stdin:
        try:
            with contextlib.redirect_stdout(sys.stderr):
                request = json.loads(line)
                if request.get("close"):
                    break
                text = request["text"].strip()
                if text:
                    voice = request.get("voice", DEFAULT_VOICE)
                    chunks = [np.asarray(result.audio, dtype=np.float32).reshape(-1)
                              for result in model.generate(
                                  text, voice=voice,
                                  lang_code=request.get("lang_code", "b" if voice.startswith("bf_") else "a"),
                                  speed=speech_speed(request.get("speed", DEFAULT_SPEED)))]
                    wav = wav_audio(chunks, model.sample_rate)
                    if request.get("return_audio"):
                        response = {"ok": True, "audio": base64.b64encode(wav).decode("ascii")}
                    else:
                        play_audio(wav, direct=small)
                        response = {"ok": True}
                else:
                    response = {"ok": True, "audio": ""}
            send(response)
        except Exception as exc:
            send({"ok": False, "error": str(exc)})


if __name__ == "__main__":
    main()
