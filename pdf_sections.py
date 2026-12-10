"""Read a PDF in bounded sections, following its chapter bookmarks when possible."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

from pypdf import PdfReader

from attachments import MAX_BYTES, SECTION_CHARS


@dataclass(frozen=True)
class PdfSection:
    title: str
    first_page: int
    last_page: int
    text: str


def _chapter_starts(reader: PdfReader) -> dict[int, str]:
    starts: dict[int, str] = {}
    for item in reader.outline:
        if isinstance(item, list):
            continue
        try:
            page = reader.get_destination_page_number(item)
            if page is not None and page >= 0:
                starts[page] = str(item.title).strip()
        except (AttributeError, ValueError, KeyError):
            continue
    return starts


def pdf_sections(path: str, overrides: dict[int, str] | None = None,
                 figure_notes: Callable[[int], list[tuple[str, str]]] | None = None) -> Iterator[PdfSection]:
    """Yield every extractable page, splitting long chapters at 7,500 characters."""
    file = Path(path).expanduser().resolve(strict=True)
    if not file.is_file() or file.stat().st_size > MAX_BYTES:
        raise ValueError("Choose a PDF smaller than 50 MB")
    reader = PdfReader(file)
    starts = _chapter_starts(reader)
    title = "Opening pages"
    first_page = 1
    last_page = 1
    buffer = ""
    found_text = False
    for index, page in enumerate(reader.pages):
        page_number = index + 1
        page_text = ((overrides or {}).get(page_number)
                     if overrides is not None and page_number in overrides
                     else page.extract_text() or "").strip()
        if not page_text:
            continue
        if figure_notes:
            for caption, description in figure_notes(page_number):
                note = f"\nFigure description: {description}\n"
                page_text = (page_text.replace(caption, caption + note, 1)
                             if caption in page_text else page_text + note)
        found_text = True
        heading = re.match(r"(?im)^\s*((?:chapter|part)\s+\w+[^\n]{0,80})", page_text[:250])
        next_title = starts.get(index) or (heading.group(1).strip() if heading else None)
        if next_title and next_title != title and buffer:
            yield PdfSection(title, first_page, last_page, buffer.strip())
            buffer = ""
        if next_title:
            title = next_title
        while page_text:
            prefix = f"[Page {page_number}]\n"
            room = SECTION_CHARS - len(buffer) - len(prefix) - 1
            if room < 500:
                yield PdfSection(title, first_page, last_page, buffer.strip())
                buffer = ""
                room = SECTION_CHARS - len(prefix) - 1
            cut = min(room, len(page_text))
            if cut < len(page_text):
                break_at = page_text.rfind("\n", cut // 2, cut)
                if break_at > 0:
                    cut = break_at + 1
            if not buffer:
                first_page = page_number
            buffer += prefix + page_text[:cut] + "\n"
            last_page = page_number
            page_text = page_text[cut:].lstrip()
    if buffer:
        yield PdfSection(title, first_page, last_page, buffer.strip())
    if not found_text:
        raise ValueError("No selectable text found; this PDF needs OCR first")
