"""PCM/WAV conversion; native libraries are built only during installation."""

import ctypes
from functools import lru_cache
import io
from pathlib import Path
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BACKEND = "c"


@lru_cache(maxsize=2)
def converter(backend: str):
    if backend not in {"c", "rust"}:
        raise ValueError("Native PCM backend must be c or rust")
    path = ROOT / ".native-runtime/audio-pcm" / f"libgemma_pcm_{backend}.dylib"
    try:
        library = ctypes.CDLL(str(path))
    except OSError as exc:
        raise RuntimeError(f"Native PCM is missing or incompatible; rerun installation on this Mac ({backend}).") from exc
    function = library.gemma_pcm16
    function.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
    function.restype = None
    function._library = library  # Keep the library loaded as long as its function.
    return function


def pcm16(audio: np.ndarray, backend: str = DEFAULT_BACKEND) -> np.ndarray:
    """Never mutate input; preserve the existing NumPy path for other dtypes."""
    if backend not in {"numpy", "c", "rust"}:
        raise ValueError("PCM backend must be numpy, c or rust")
    if backend == "numpy" or audio.dtype != np.float32 or not audio.flags.c_contiguous:
        return (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    output = np.empty(audio.shape, dtype="<i2")
    if audio.size:
        converter(backend)(audio.ctypes.data, output.ctypes.data, audio.size)
    return output


def wav_audio(chunks: list[np.ndarray], sample_rate: int,
              backend: str = DEFAULT_BACKEND) -> bytes:
    if not chunks:
        return b""
    audio = chunks[0] if len(chunks) == 1 else np.concatenate(chunks)
    samples = pcm16(audio, backend)
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(sample_rate)
        stream.writeframes(samples.tobytes())
    return output.getvalue()
