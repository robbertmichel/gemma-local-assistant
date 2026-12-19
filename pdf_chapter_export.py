"""Export readable PDF chapters as local Markdown files."""

import re
from pathlib import Path
from typing import Callable

from pdf_sections import pdf_sections
from pdf_table_review import reviewed_page_text
from web.library import FOLDER


def _safe_title(title: str) -> str:
    value = re.sub(r"[^\w .-]+", "", title, flags=re.UNICODE).strip(" .-")
    return re.sub(r"\s+", " ", value)[:70] or "Chapter"


def export_chapters(path: str, progress: Callable[[str], None] | None = None) -> list[Path]:
    """Write each chapter once, collecting bounded PDF sections in page order."""
    source = Path(path).expanduser().resolve(strict=True)
    output = FOLDER / f"{_safe_title(source.stem)} chapters"
    output.mkdir(parents=True, exist_ok=True)
    overrides = reviewed_page_text(str(source))
    written: list[Path] = []
    title = ""
    parts: list[str] = []
    first_page = last_page = 0

    def finish() -> None:
        if not parts:
            return
        number = len(written) + 1
        target = output / f"{number:02d} - {_safe_title(title)}.md"
        temporary = target.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as stream:
            stream.write(f"# {title}\n\nSource: {source.name}\n"
                         f"PDF pages: {first_page}–{last_page}\n\n")
            for index, part in enumerate(parts):
                if index:
                    stream.write("\n\n")
                stream.write(part)
            stream.write("\n")
        temporary.replace(target)
        written.append(target)
        if progress:
            progress(f"Saved {target.name}")

    for section in pdf_sections(str(source), overrides):
        if section.title != title:
            finish()
            title = section.title
            parts = []
            first_page = section.first_page
        parts.append(section.text)
        last_page = section.last_page
    finish()
    return written
