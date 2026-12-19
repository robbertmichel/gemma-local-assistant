"""Track long local exports and update checks without blocking the browser."""

import threading
import time
from collections.abc import Callable
from uuid import uuid4


_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def _expire_jobs() -> None:
    now = time.monotonic()
    expired = [identifier for identifier, item in _jobs.items()
               if (deadline := item.get("expires_at")) is not None and deadline <= now]
    for identifier in expired:
        del _jobs[identifier]


def start_job(kind: str, action: Callable[[str], object], *, ttl: float | None = None) -> str:
    identifier = uuid4().hex
    with _lock:
        _expire_jobs()
        _jobs[identifier] = {"kind": kind, "state": "running"}

    def worker() -> None:
        try:
            result = action(identifier)
            update = {"state": "done", "result": result}
        except Exception as exc:
            update = {"state": "error", "error": str(exc)}
        with _lock:
            if ttl is not None:
                update["expires_at"] = time.monotonic() + ttl
            _jobs[identifier].update(update)

    threading.Thread(target=worker, daemon=True).start()
    return identifier


def get_job(identifier: str) -> dict | None:
    with _lock:
        _expire_jobs()
        item = _jobs.get(identifier)
        return dict(item) if item else None
