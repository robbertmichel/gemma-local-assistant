"""Durable chapter checkpoints for long local PDF tasks."""

import hashlib
import json
import threading
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent / "web" / "data" / "pdf-checkpoints"
_lock = threading.RLock()
MODES = {"references", "discussion"}


def _file_hash(path: str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _location(file_hash: str, question: str, mode: str, review_hash: str | None = None) -> Path:
    identity = mode + "\n" + question.strip().casefold()
    if review_hash is not None:
        identity += "\nreview:" + review_hash
    task_hash = hashlib.sha256(identity.encode()).hexdigest()
    return ROOT / f"{file_hash}-{task_hash}.json"


def open_checkpoint(path: str, question: str, mode: str, *,
                    page_overrides: dict[int, str] | None = None) -> tuple[Path, dict]:
    if mode not in MODES:
        raise ValueError("Unknown PDF task mode")
    review_hash = None
    if page_overrides is not None:
        if (type(page_overrides) is not dict or any(type(page) is not int or page < 1
                or type(text) is not str for page, text in page_overrides.items())):
            raise ValueError('Invalid approved page narration')
        canonical = json.dumps(page_overrides, sort_keys=True, ensure_ascii=False)
        review_hash = hashlib.sha256(canonical.encode()).hexdigest()
    source = str(Path(path).expanduser().resolve(strict=True))
    file_hash = _file_hash(source)
    location = _location(file_hash, question, mode, review_hash)
    with _lock:
        if location.exists():
            saved = json.loads(location.read_text())
            if (saved.get("file_hash") == file_hash and saved.get("question") == question
                    and saved.get('review_hash') == review_hash):
                saved["source"] = source
                return location, saved
        return location, {"source": source, "file_hash": file_hash,
                          "review_hash": review_hash,
                          "question": question, "mode": mode, "chapters": [],
                          "complete": False, "updated": ""}


def save_checkpoint(location: Path, data: dict) -> None:
    with _lock:
        ROOT.mkdir(parents=True, exist_ok=True)
        data["updated"] = datetime.now().astimezone().isoformat()
        temporary = location.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        temporary.replace(location)


def latest_checkpoint(path: str | None = None) -> dict | None:
    if not ROOT.exists():
        return None
    if path and not Path(path).is_file():
        return None
    file_hash = _file_hash(path) if path else None
    candidates = []
    with _lock:
        for location in ROOT.glob("*.json"):
            try:
                data = json.loads(location.read_text())
                if (not data.get("complete") and Path(data["source"]).is_file()
                        and (file_hash is None or data.get("file_hash") == file_hash)):
                    candidates.append((location.stat().st_mtime, data))
            except (OSError, KeyError, ValueError, json.JSONDecodeError):
                continue
    return max(candidates, key=lambda item: item[0])[1] if candidates else None
