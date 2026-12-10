"""Track long local exports and update checks without blocking the browser."""

import threading
from collections.abc import Callable
from uuid import uuid4


_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def start_job(kind: str, action: Callable[[str], object]) -> str:
    identifier = uuid4().hex
    with _lock:
        _jobs[identifier] = {"kind": kind, "state": "running"}

    def worker() -> None:
        try:
            result = action(identifier)
            update = {"state": "done", "result": result}
        except Exception as exc:
            update = {"state": "error", "error": str(exc)}
        with _lock:
            _jobs[identifier].update(update)

    threading.Thread(target=worker, daemon=True).start()
    return identifier


def get_job(identifier: str) -> dict | None:
    with _lock:
        item = _jobs.get(identifier)
        return dict(item) if item else None
