"""Kokoro v1.0 FP16 speech through a persistent MLX/Metal worker."""

import atexit
import json
import os
import subprocess
from pathlib import Path

from voice import DEFAULT_VOICE
from voice.speed import DEFAULT_SPEED, speech_speed


PROJECT_ROOT = Path(__file__).resolve().parent
WORKER_PYTHON = PROJECT_ROOT / ".venv-mlx315" / "bin" / "python"

class KokoroVoice:
    def __init__(self, lang_code: str | None = None, voice: str | None = None,
                 speed: float = DEFAULT_SPEED) -> None:
        self.voice = voice or os.getenv("KOKORO_VOICE", DEFAULT_VOICE)
        self.speed = speech_speed(speed)
        expected_language = {"af_heart": "a", "af_bella": "a", "bf_emma": "b"}.get(self.voice)
        self.lang_code = lang_code or expected_language
        if expected_language is None or self.lang_code != expected_language:
            raise ValueError("Choose af_heart, af_bella (American), or bf_emma (British)")
        if not WORKER_PYTHON.exists():
            raise RuntimeError("MLX environment missing; see README.md")
        self.worker_log = (PROJECT_ROOT / "voice" / "mlx-worker.log").open("a")
        self.worker = subprocess.Popen(
            [str(WORKER_PYTHON), "-u", "-m", "voice.mlx_worker"],
            cwd=str(PROJECT_ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.worker_log, text=True, bufsize=1,
        )
        ready = self.worker.stdout.readline()
        if not ready or not json.loads(ready).get("ready"):
            raise RuntimeError("MLX Kokoro worker did not start")
        atexit.register(self.close)

    def close(self) -> None:
        if self.worker.poll() is None:
            try:
                self.worker.stdin.write('{"close":true}\n')
                self.worker.stdin.flush()
                self.worker.wait(timeout=5)
            except Exception:
                self.worker.terminate()
        self.worker_log.close()

    def stop(self) -> None:
        """Stop current playback immediately, including queued worker input."""
        if self.worker.poll() is None:
            self.worker.terminate()
            try:
                self.worker.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.worker.kill()
                self.worker.wait()
        if not self.worker_log.closed:
            self.worker_log.close()

    def speak(self, text: str, return_audio: bool = False) -> str | None:
        """Speak locally or return a WAV for browser playback."""
        if not text.strip():
            return None
        print(f"Assistant: {text}")
        self.worker.stdin.write(json.dumps({"text": text, "voice": self.voice,
                                            "lang_code": self.lang_code,
                                            "speed": self.speed,
                                            "return_audio": return_audio}) + "\n")
        self.worker.stdin.flush()
        for _ in range(10):
            reply = self.worker.stdout.readline()
            if not reply:
                raise RuntimeError("MLX Kokoro worker exited unexpectedly")
            try:
                result = json.loads(reply)
            except json.JSONDecodeError:
                self.worker_log.write("Ignored worker stdout: " + reply[:200] + "\n")
                self.worker_log.flush()
                continue
            break
        else:
            raise RuntimeError("MLX Kokoro worker sent too many invalid responses")
        if not result.get("ok"):
            raise RuntimeError("MLX Kokoro error: " + result.get("error", "unknown"))
        return result.get("audio") if return_audio else None

if __name__ == "__main__":
    # This part allows you to test the engine manually
    engine = KokoroVoice()
    while True:
        user_input = input("\nType something for the assistant to say (or 'exit'): ")
        if user_input.lower() == 'exit':
            break
        engine.speak(user_input)
