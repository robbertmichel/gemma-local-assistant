"""Preserve only explicitly selected test clips; normal dictation stays temporary."""

import hashlib
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "web/data/asr-tests"
FORMATS = {".webm", ".ogg", ".mp4", ".m4a", ".wav"}


def preserve_recording(source: Path) -> dict:
    if source.suffix.lower() not in FORMATS:
        raise ValueError("Unsupported test recording format")
    DIRECTORY.mkdir(parents=True, exist_ok=True, mode=0o700)
    DIRECTORY.chmod(0o700)
    saved = None
    try:
        with tempfile.NamedTemporaryFile(dir=DIRECTORY, prefix="owner-", suffix=source.suffix.lower(),
                                         delete=False) as target:
            saved = Path(target.name)
            with source.open("rb") as audio:
                shutil.copyfileobj(audio, target, length=64*1024)
        with saved.open("rb") as audio:
            digest = hashlib.file_digest(audio, "sha256").hexdigest()
        return {"file": saved.name, "sha256": digest, "bytes": saved.stat().st_size}
    except Exception:
        if saved is not None:
            saved.unlink(missing_ok=True)
        raise
