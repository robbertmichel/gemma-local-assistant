"""Persist Gemma's tasks and inspect this project's installed schedules."""

import json
import plistlib
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from uuid import uuid4


TASKS_FILE = Path(__file__).resolve().parent / "data" / "tasks.json"
LAUNCH_AGENTS = Path.home() / "Library" / "LaunchAgents"
_lock = threading.RLock()
STATES = {"todo", "doing", "done", "stopped", "error"}


def _read() -> list[dict]:
    if not TASKS_FILE.exists():
        return []
    return json.loads(TASKS_FILE.read_text())


def _write(tasks: list[dict]) -> None:
    TASKS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = TASKS_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(TASKS_FILE)


def list_tasks() -> list[dict]:
    with _lock:
        return _read()


def add_task(title: str, source: str = "You", state: str = "todo") -> dict:
    title = title.strip()
    if not title or len(title) > 200 or state not in STATES:
        raise ValueError("Give a task title under 200 characters")
    now = datetime.now().astimezone().isoformat()
    task = {"id": uuid4().hex, "title": title, "source": source,
            "state": state, "progress": "", "updated": now,
            "heartbeat_at": now if state == "doing" else None,
            "progress_at": None}
    with _lock:
        tasks = _read()
        tasks.insert(0, task)
        _write(tasks[:500])
    return task


def update_task(identifier: str, *, state: str | None = None,
                progress: str | None = None, heartbeat: bool = False) -> dict:
    if state is not None and state not in STATES:
        raise ValueError("Unknown task state")
    with _lock:
        tasks = _read()
        task = next((item for item in tasks if item["id"] == identifier), None)
        if task is None:
            raise ValueError("Unknown task")
        now = datetime.now().astimezone().isoformat()
        if state is not None:
            task["state"] = state
        if progress is not None:
            new_progress = progress.strip()[:240]
            if new_progress != task.get("progress"):
                task["progress_at"] = now
            task["progress"] = new_progress
        if heartbeat or progress is not None or state == "doing":
            task["heartbeat_at"] = now
        task["updated"] = now
        _write(tasks)
        return task


def delete_task(identifier: str) -> None:
    with _lock:
        tasks = _read()
        remaining = [item for item in tasks if item["id"] != identifier]
        if len(remaining) == len(tasks):
            raise ValueError("Unknown task")
        _write(remaining)


def scheduled_jobs() -> list[dict]:
    jobs = []
    paths = sorted({*LAUNCH_AGENTS.glob("com.gemma.*.plist"),
                    *LAUNCH_AGENTS.glob("com.*.gemma-*.plist")})
    for path in paths:
        try:
            with path.open("rb") as source:
                data = plistlib.load(source)
            label = str(data["Label"])
            calendar = data.get("StartCalendarInterval", {})
            if isinstance(calendar, dict) and calendar.get("Day"):
                schedule = (f"Monthly on day {calendar['Day']} at "
                            f"{calendar.get('Hour', 0):02d}:{calendar.get('Minute', 0):02d}")
            else:
                schedule = "Schedule configured in macOS"
            result = subprocess.run(["launchctl", "list", label],
                                    capture_output=True, timeout=3)
            jobs.append({"label": label, "title": "Pi-hole hosts refresh" if "pihole" in label else label,
                         "schedule": schedule, "active": result.returncode == 0})
        except (OSError, KeyError, ValueError, plistlib.InvalidFileException,
                subprocess.TimeoutExpired):
            continue
    return jobs
