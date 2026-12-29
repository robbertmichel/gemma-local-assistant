"""Persistent Kokoro speech through MLX or isolated CPU ONNX workers."""

import atexit
import base64
import json
import os
import subprocess
import tempfile
from pathlib import Path
from threading import Event

from gemma_config import path_setting, setting
from voice import DEFAULT_VOICE
from voice.speed import DEFAULT_SPEED, speech_speed
from voice.worker_protocol import ResponseReader, read_ready


PROJECT_ROOT = Path(__file__).resolve().parent
WORKER_PYTHON = path_setting("tts", "worker_python")
ONNX_WORKER_PYTHON = path_setting("tts", "onnx_worker_python")
ONNX_MODEL = path_setting("tts", "onnx_model")
ONNX_VOICES = path_setting("tts", "onnx_voices")

class KokoroVoice:
    def __init__(self, lang_code: str | None = None, voice: str | None = None,
                 speed: float = DEFAULT_SPEED, cancelled: Event | None = None) -> None:
        self.voice = voice or setting("tts", "voice", "KOKORO_VOICE")
        self.speed = speech_speed(speed)
        expected_language = {"af_heart": "a", "af_bella": "a", "bf_emma": "b"}.get(self.voice)
        self.lang_code = lang_code or expected_language
        if expected_language is None or self.lang_code != expected_language:
            raise ValueError("Choose af_heart, af_bella (American), or bf_emma (British)")
        self.onnx = setting("tts", "runtime", "KOKORO_RUNTIME").lower() == "onnx"
        self.worker = None
        if cancelled is not None and cancelled.is_set():
            raise InterruptedError("Speech worker startup cancelled")
        if self.onnx:
            if ONNX_WORKER_PYTHON.is_file():
                self._start_worker(ONNX_WORKER_PYTHON, "voice.onnx_worker", cancelled)
            else:
                self._start_onnx()
            atexit.register(self.close)
            return
        if not WORKER_PYTHON.exists():
            raise RuntimeError("MLX environment missing; see README.md")
        self._start_worker(WORKER_PYTHON, "voice.mlx_worker", cancelled)
        atexit.register(self.close)

    def _start_worker(self, python, module, cancelled):
        self.worker_log = (PROJECT_ROOT / "voice" / ("onnx-worker.log" if self.onnx else "mlx-worker.log")).open("a")
        try:
            self.worker = subprocess.Popen(
                [str(python), "-u", "-m", module],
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
        if self.onnx and self.worker is None:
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
        if self.onnx and self.worker is None:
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
        if self.onnx and self.worker is None:
            language = "en-gb" if self.lang_code == "b" else "en-us"
            audio, sample_rate = self.engine.create(
                text, voice=self.voice, speed=self.speed, lang=language)
            wav = self._onnx_wav(audio, sample_rate)
            if return_audio:
                return base64.b64encode(wav).decode("ascii")
            self._play_wav(wav)
            return None
        def ignored(line: str) -> None:
            self.worker_log.write("Ignored worker stdout: " + line[:200] + "\n")
            self.worker_log.flush()
        try:
            self.worker.stdin.write(json.dumps({"text": text, "voice": self.voice,
                "lang_code": self.lang_code, "speed": self.speed, "return_audio": return_audio or self.onnx}) + "\n")
            self.worker.stdin.flush()
            result = self.response_reader.read(on_ignored=ignored)
        except BaseException:
            self.stop()
            raise
        if not result.get("ok"):
            raise RuntimeError("Kokoro error: " + result.get("error", "unknown"))
        if self.onnx and not return_audio:
            self._play_wav(base64.b64decode(result['audio'], validate=True))
        return result.get("audio") if return_audio else None

    def _play_wav(self, wav):
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temporary:
            path = temporary.name
            temporary.write(wav)
        try:
            subprocess.run(["/usr/bin/afplay", path], check=True,
                           capture_output=True, text=True)
        finally:
            os.unlink(path)

if __name__ == "__main__":
    # This part allows you to test the engine manually
    engine = KokoroVoice()
    while True:
        user_input = input("\nType something for the assistant to say (or 'exit'): ")
        if user_input.lower() == 'exit':
            break
        engine.speak(user_input)
