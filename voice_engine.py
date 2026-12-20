"""Kokoro v1.0 FP16 speech through a persistent MLX/Metal worker."""

import atexit
import base64
import json
import os
import subprocess
import tempfile
from pathlib import Path
from threading import Event

from voice import DEFAULT_VOICE
from voice.speed import DEFAULT_SPEED, speech_speed
from voice.worker_protocol import ResponseReader, read_ready


PROJECT_ROOT = Path(__file__).resolve().parent
WORKER_PYTHON = PROJECT_ROOT / ".venv-mlx315" / "bin" / "python"
ONNX_MODEL = PROJECT_ROOT / "models" / "kokoro-onnx" / "kokoro-v1.0.onnx"
ONNX_VOICES = PROJECT_ROOT / "models" / "kokoro-onnx" / "voices-v1.0.bin"

class KokoroVoice:
    def __init__(self, lang_code: str | None = None, voice: str | None = None,
                 speed: float = DEFAULT_SPEED, cancelled: Event | None = None) -> None:
        self.voice = voice or os.getenv("KOKORO_VOICE", DEFAULT_VOICE)
        self.speed = speech_speed(speed)
        expected_language = {"af_heart": "a", "af_bella": "a", "bf_emma": "b"}.get(self.voice)
        self.lang_code = lang_code or expected_language
        if expected_language is None or self.lang_code != expected_language:
            raise ValueError("Choose af_heart, af_bella (American), or bf_emma (British)")
        self.onnx = os.getenv("KOKORO_RUNTIME", "mlx").lower() == "onnx"
        if cancelled is not None and cancelled.is_set():
            raise InterruptedError("Speech worker startup cancelled")
        if self.onnx:
            self._start_onnx()
            atexit.register(self.close)
            return
        if not WORKER_PYTHON.exists():
            raise RuntimeError("MLX environment missing; see README.md")
        self.worker_log = (PROJECT_ROOT / "voice" / "mlx-worker.log").open("a")
        self.worker = None
        try:
            self.worker = subprocess.Popen(
                [str(WORKER_PYTHON), "-u", "-m", "voice.mlx_worker"],
                cwd=str(PROJECT_ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=self.worker_log, text=True, bufsize=1,
            )
            read_ready(self.worker.stdout, cancelled=cancelled)
            self.response_reader = ResponseReader(self.worker.stdout, cancelled=cancelled)
        except BaseException:
            if self.worker is not None:
                self.stop()
            else:
                self.worker_log.close()
            raise
        atexit.register(self.close)

    def _start_onnx(self) -> None:
        if not ONNX_MODEL.is_file() or not ONNX_VOICES.is_file():
            raise RuntimeError("ONNX Kokoro files are missing; run Install_intel.sh")
        from kokoro_onnx import Kokoro

        self.engine = Kokoro(str(ONNX_MODEL), str(ONNX_VOICES))
        self.worker = None
        self.worker_log = None

    def _onnx_wav(self, audio, sample_rate: int) -> bytes:
        from voice.audio_pcm import wav_audio
        return wav_audio([audio], sample_rate)

    def close(self) -> None:
        # Bound exit callbacks retain self, including a closed ONNX session.
        atexit.unregister(self.close)
        if self.onnx:
            engine, self.engine = self.engine, None
            voices = getattr(engine, "voices", None)
            close = getattr(voices, "close", None)
            if close:
                close()
            return
        if self.worker.poll() is None:
            try:
                self.worker.stdin.write('{"close":true}\n')
                self.worker.stdin.flush()
                self.worker.wait(timeout=5)
            except Exception:
                self.stop()
                return
        self._release_worker_handles()

    def _release_worker_handles(self) -> None:
        atexit.unregister(self.close)
        for stream in (self.worker.stdin, self.worker.stdout):
            if stream is not None:
                stream.close()
        self.worker_log.close()

    def stop(self) -> None:
        """Stop current playback immediately, including queued worker input."""
        if self.onnx:
            return
        try:
            if self.worker.poll() is None:
                self.worker.terminate()
                try:
                    self.worker.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.worker.kill()
                    self.worker.wait(timeout=2)
        finally:
            self._release_worker_handles()

    def speak(self, text: str, return_audio: bool = False) -> str | None:
        """Speak locally or return a WAV for browser playback."""
        if not text.strip():
            return None
        print(f"Assistant: {text}")
        if self.onnx:
            language = "en-gb" if self.lang_code == "b" else "en-us"
            audio, sample_rate = self.engine.create(
                text, voice=self.voice, speed=self.speed, lang=language)
            wav = self._onnx_wav(audio, sample_rate)
            if return_audio:
                return base64.b64encode(wav).decode("ascii")
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temporary:
                path = temporary.name
                temporary.write(wav)
            try:
                subprocess.run(["/usr/bin/afplay", path], check=True,
                               capture_output=True, text=True)
            finally:
                os.unlink(path)
            return None
        def ignored(line: str) -> None:
            self.worker_log.write("Ignored worker stdout: " + line[:200] + "\n")
            self.worker_log.flush()
        try:
            self.worker.stdin.write(json.dumps({"text": text, "voice": self.voice,
                "lang_code": self.lang_code, "speed": self.speed, "return_audio": return_audio}) + "\n")
            self.worker.stdin.flush()
            result = self.response_reader.read(on_ignored=ignored)
        except BaseException:
            self.stop()
            raise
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
