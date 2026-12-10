"""Persistent Markdown notes that Gemma can keep in her local work folder."""

import re
from pathlib import Path

from web.library import FOLDER


WORK = FOLDER / "work"
MAX_NOTE_BYTES = 1_000_000


def _note(name: str) -> Path:
    relative = Path(name)
    if (relative.is_absolute() or len(name) > 200 or relative.suffix.lower() != ".md"
            or any(not re.fullmatch(r"[\w .-]{1,80}", part, re.UNICODE)
                   or part.startswith(".") for part in relative.parts)):
        raise ValueError("Use a Markdown filename such as notes.md")
    path = WORK / relative
    if not path.resolve().is_relative_to(WORK.resolve()):
        raise ValueError("Work file must stay in Gemma Files/work")
    return path


def work_command(prompt: str) -> str | None:
    """Handle explicit work-file commands without asking the model to invent file state."""
    text = prompt.strip()
    if re.fullmatch(r"/work(?: list)?|(?:list|show) (?:your )?work files\??", text, re.I):
        WORK.mkdir(parents=True, exist_ok=True)
        files = sorted(path.relative_to(WORK).as_posix() for path in WORK.rglob("*.md")
                       if path.is_file() and path.resolve().is_relative_to(WORK.resolve()))
        return "Work files: " + (", ".join(files) if files else "none yet")
    match = re.fullmatch(r"/work read\s+(.+)", text, re.I)
    if match:
        path = _note(match.group(1).strip())
        if not path.is_file():
            return f"I don't have {path.name} in my work folder."
        return path.read_text(encoding="utf-8")[:40_000]
    match = re.fullmatch(r"/work (save|append)\s+([^\n]+)\n([\s\S]+)", text, re.I)
    if match:
        path = _note(match.group(2).strip())
        content = match.group(3).strip() + "\n"
        if match.group(1).casefold() == "append" and path.exists():
            content = path.read_text(encoding="utf-8") + "\n" + content
        if len(content.encode("utf-8")) > MAX_NOTE_BYTES:
            raise ValueError("Work notes must be under 1 MB")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)
        return f"Saved {path.name} in Gemma Files/work."
    return None
