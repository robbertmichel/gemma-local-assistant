"""Resume abbreviation and regulation extraction from chapter Markdown files."""

import json
import re
import sys
import threading
import time
from pathlib import Path

from assistant import MODEL_NAME
from pdf_sections import PdfSection
from pdf_reference_lists import _add, _chapter_text, _extract
from web.task_store import update_task
from web.work_area import WORK


ROOT = Path(__file__).resolve().parent
CHAPTERS = ROOT / "Gemma Files" / "DAMA-DMBOK2R-ErikFransen chapters"
OUTPUT = WORK / "DAMA reference lists"
CHECKPOINT = WORK / "dama-chapter-extraction.json"
QUESTION = "List abbreviations with meanings and regulations with descriptions, PDF pages and subchapters."


def sections_from_markdown(path: Path) -> list[PdfSection]:
    text = path.read_text(encoding="utf-8")
    title = text.splitlines()[0].removeprefix("# ").strip()
    chunks: list[PdfSection] = []
    buffer = ""
    pages = re.findall(r"(?m)^\[Page (\d+)\]", text)
    first = last = int(pages[0]) if pages else 1
    for line in text.splitlines(keepends=True):
        page = re.match(r"\[Page (\d+)\]", line)
        if buffer and len(buffer) + len(line) > 7000:
            chunks.append(PdfSection(title, first, last, buffer))
            buffer = "" if page else f"[Page {last}]\n"
            first = int(page.group(1)) if page else last
        if page:
            last = int(page.group(1))
        if not buffer:
            first = last
        buffer += line
    if buffer:
        chunks.append(PdfSection(title, first, last, buffer))
    return chunks


def save_checkpoint(data: dict) -> None:
    CHECKPOINT.parent.mkdir(parents=True, exist_ok=True)
    temporary = CHECKPOINT.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False) + "\n")
    temporary.replace(CHECKPOINT)


def run(task_id: str) -> None:
    files = sorted(CHAPTERS.glob("*.md"))
    if not files:
        raise FileNotFoundError("No DAMA chapter Markdown files found")
    data = json.loads(CHECKPOINT.read_text()) if CHECKPOINT.exists() else {"sections": {}}
    OUTPUT.mkdir(exist_ok=True)
    update_task(task_id, state="doing", progress=f"Starting {len(files)} chapter files")
    heartbeat_stop = threading.Event()
    def pulse() -> None:
        while not heartbeat_stop.wait(15):
            update_task(task_id, heartbeat=True)
    heartbeat_thread = threading.Thread(target=pulse, daemon=True)
    heartbeat_thread.start()
    try:
        _run_sections(task_id, files, data)
    finally:
        heartbeat_stop.set()
        heartbeat_thread.join(timeout=1)


def _run_sections(task_id: str, files: list[Path], data: dict) -> None:
    total = sum(len(sections_from_markdown(path)) for path in files)
    done = 0
    for file in files:
        sections = sections_from_markdown(file)
        abbreviations: dict = {}
        regulations: dict = {}
        for index, section in enumerate(sections):
            key = f"{file.name}:{index}"
            if key not in data["sections"] or "error" in data["sections"][key]:
                for attempt in range(3):
                    try:
                        data["sections"][key] = _extract(section, QUESTION, MODEL_NAME)
                        save_checkpoint(data)
                        break
                    except Exception as exc:
                        if attempt == 2:
                            data["sections"][key] = {"abbreviations": [], "regulations": [],
                                                     "error": f"{type(exc).__name__}: {exc}"}
                            save_checkpoint(data)
                            break
                        time.sleep(2 ** attempt)
            result = data["sections"][key]
            _add(abbreviations, result.get("abbreviations"), "term", section)
            _add(regulations, result.get("regulations"), "name", section)
            done += 1
            update_task(task_id, progress=f"{done}/{total} sections · {file.stem}")
        block = _chapter_text(sections[0].title, abbreviations, regulations, False, {})
        (OUTPUT / file.name).write_text(block, encoding="utf-8")
    failures = sum("error" in item for item in data["sections"].values())
    if failures:
        update_task(task_id, state="error", progress=f"{failures} sections need retry; saved the rest in Gemma Files/work")
    else:
        update_task(task_id, state="done", progress=f"Saved {len(files)} chapter lists in Gemma Files/work")


if __name__ == "__main__":
    try:
        run(sys.argv[1])
    except Exception as exc:
        update_task(sys.argv[1], state="error", progress=str(exc))
        raise
