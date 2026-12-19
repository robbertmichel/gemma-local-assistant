"""Bound the local speech worker's small readiness handshake, including partial lines."""

import json
import os
import selectors
import time


def read_ready(stream, *, timeout: float = 45, cancelled=None) -> dict:
    deadline = time.monotonic()+timeout
    data = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(stream, selectors.EVENT_READ)
        while b"\n" not in data:
            if cancelled is not None and cancelled.is_set():
                raise InterruptedError("Speech worker startup cancelled")
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                raise RuntimeError("Kokoro worker startup timed out; check the local voice environment and model files.")
            if not selector.select(min(remaining, 0.1) if cancelled is not None else remaining):
                continue
            chunk = os.read(stream.fileno(), min(4096, 4097-len(data)))
            if not chunk:
                raise RuntimeError("Kokoro worker exited before reporting readiness; check voice/mlx-worker.log.")
            data.extend(chunk)
            if len(data) > 4096:
                raise RuntimeError("Kokoro worker sent an oversized readiness message.")
    line, _, extra = data.partition(b"\n")
    try:
        result = json.loads(line)
    except (ValueError, UnicodeError) as exc:
        raise RuntimeError("Kokoro worker sent an invalid readiness message.") from exc
    if extra.strip() or not isinstance(result, dict) or result.get("ready") is not True:
        raise RuntimeError("Kokoro worker did not report readiness; check voice/mlx-worker.log.")
    return result


class ResponseReader:
    """One outstanding JSON request; keep partial/log lines between bounded reads."""

    def __init__(self, stream, cancelled=None):
        self.stream, self.cancelled = stream, cancelled
        self.pending = bytearray()

    def read(self, *, timeout: float = 120, limit: int = 16*1024*1024, on_ignored=None) -> dict:
        deadline = time.monotonic()+timeout
        ignored, search_from = 0, 0
        with selectors.DefaultSelector() as selector:
            selector.register(self.stream, selectors.EVENT_READ)
            while True:
                if self.cancelled is not None and self.cancelled.is_set():
                    raise InterruptedError("Speech response cancelled")
                if len(self.pending) > limit:
                    raise RuntimeError("Kokoro worker response exceeds the audio size limit")
                end = self.pending.find(b"\n", search_from)
                if end >= 0:
                    raw = self.pending[:end]
                    self.pending = self.pending[end+1:]
                    search_from = 0
                    try:
                        line = raw.decode("utf-8")
                    except UnicodeError as exc:
                        raise RuntimeError("Kokoro worker sent invalid UTF-8") from exc
                    del raw
                    try:
                        result = json.loads(line)
                    except ValueError:
                        ignored += 1
                        if on_ignored:
                            on_ignored(line[:200])
                        if ignored >= 10:
                            raise RuntimeError("MLX Kokoro worker sent too many invalid responses")
                        continue
                    if not isinstance(result, dict):
                        raise RuntimeError("Kokoro worker sent an invalid response object")
                    return result
                search_from = len(self.pending)
                remaining = deadline-time.monotonic()
                if remaining <= 0:
                    raise RuntimeError("Kokoro worker synthesis response timed out")
                if not selector.select(min(remaining, 0.1) if self.cancelled is not None else remaining):
                    continue
                chunk = os.read(self.stream.fileno(), min(65536, limit+1-len(self.pending)))
                if not chunk:
                    raise RuntimeError("MLX Kokoro worker exited unexpectedly")
                self.pending.extend(chunk)
