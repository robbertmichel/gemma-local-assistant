"""Schedule at most one temporary speech-check worker without delaying Apple text."""

import os
from pathlib import Path
import shutil
import tempfile
import threading

from voice.transcription_check import availability_error, check_file
from web.jobs import start_job

_slot = threading.BoundedSemaphore(1)


def start_check(path: Path, primary: str, locale: str) -> dict:
    if os.getenv("GEMMA_TRANSCRIPTION_CHECK", "1") == "0":
        return {"state": "disabled"}
    unavailable = availability_error()
    if unavailable:
        return {"state": "unavailable", "message": unavailable}
    if not _slot.acquire(blocking=False):
        return {"state": "unavailable", "message": "Another recording is being checked. Review and confirm this transcript."}
    copy = None
    try:
        with tempfile.NamedTemporaryFile(prefix="gemma-check-", suffix=path.suffix, delete=False) as handle:
            copy = Path(handle.name)
        shutil.copyfile(path, copy)

        def run(_identifier: str) -> dict:
            try:
                return check_file(copy, primary, locale)
            finally:
                copy.unlink(missing_ok=True)
                _slot.release()

        identifier = start_job("transcription-check", run, ttl=300)
        return {"state": "running", "job": identifier}
    except Exception:
        if copy:
            copy.unlink(missing_ok=True)
        _slot.release()
        raise
