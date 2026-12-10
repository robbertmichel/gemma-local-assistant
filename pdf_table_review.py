"""Detect PDF tables whose extracted cell order needs human review."""

import hashlib
import json
import re
from pathlib import Path

import pymupdf
from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent
REVIEWS = ROOT / "reviews"


def _normalise(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip().lower()


def _review_path(pdf: str) -> Path:
    digest = hashlib.sha256()
    with Path(pdf).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return REVIEWS / (digest.hexdigest() + ".json")


def _table_reason(tables: list, raw: str) -> str | None:
    reasons = set()
    raw = _normalise(raw)
    for table in tables:
        cells = [_normalise(cell) for row in table.extract() for cell in row
                 if cell and len(_normalise(cell)) >= 5]
        if not cells:
            reasons.add("unreadable cells")
            continue
        positions = [raw.find(cell) for cell in cells]
        found = [position for position in positions if position >= 0]
        if len(found) < max(3, len(cells) * 0.6):
            reasons.add("cells missing from extracted text")
        if any(left > right for left, right in zip(found, found[1:])):
            reasons.add("cells out of row order")
    return "; ".join(sorted(reasons)) or None


def scan_pdf(pdf: str) -> tuple[Path, dict]:
    """Return cached uncertain pages, scanning the PDF once per file hash."""
    path = _review_path(pdf)
    if path.exists():
        return path, json.loads(path.read_text())
    issues = []
    with pymupdf.open(pdf) as visual:
        raw = PdfReader(pdf)
        for index, page in enumerate(visual):
            tables = [table for table in page.find_tables().tables
                      if table.row_count >= 2 and table.col_count >= 2]
            if not tables:
                continue
            reason = _table_reason(tables, raw.pages[index].extract_text() or "")
            if reason:
                issues.append({"page": index + 1, "reason": reason,
                               "tables": len(tables)})
    result = {"source": str(Path(pdf).resolve()), "issues": issues, "choices": {}}
    REVIEWS.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n")
    return path, result


def save_choice(pdf: str, page: int, mode: str, text: str = "") -> None:
    if mode not in {"rows", "original", "custom", "skip"}:
        raise ValueError("Invalid table reading choice")
    path, review = scan_pdf(pdf)
    if page not in {issue["page"] for issue in review["issues"]}:
        raise ValueError("This page has no flagged table")
    review["choices"][str(page)] = {"mode": mode, "text": text if mode == "custom" else ""}
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(review, indent=2) + "\n")
    temporary.replace(path)


def _spoken_table(table) -> str:
    rows = table.extract()
    if not rows:
        return ""
    headers = [re.sub(r"\s+", " ", cell or "").strip() for cell in rows[0]]
    lines = ["Table. Columns: " + "; ".join(header or f"column {index + 1}"
             for index, header in enumerate(headers)) + "."]
    for row_number, row in enumerate(rows[1:], 1):
        cells = []
        for index, value in enumerate(row):
            value = re.sub(r"\s+", " ", value or "").strip()
            if value:
                cells.append(f"{headers[index] or f'column {index + 1}'}: {value}")
        if cells:
            lines.append(f"Row {row_number}. " + "; ".join(cells) + ".")
    return "\n".join(lines)


def page_variants(pdf: str, page_number: int) -> tuple[str, str, bytes, list[tuple[float, ...]]]:
    """Return raw text, geometric row narration, page image, and table boxes."""
    with pymupdf.open(pdf) as document:
        page = document[page_number - 1]
        tables = [table for table in page.find_tables().tables
                  if table.row_count >= 2 and table.col_count >= 2]
        boxes = [tuple(table.bbox) for table in tables]
        groups: dict[tuple[int, int], list] = {}
        for word in page.get_text("words"):
            x0, y0, x1, y1, value, block, line, order = word[:8]
            centre = ((x0 + x1) / 2, (y0 + y1) / 2)
            if any(box[0] <= centre[0] <= box[2] and box[1] <= centre[1] <= box[3]
                   for box in boxes):
                continue
            groups.setdefault((block, line), []).append(word)
        items = []
        for words in groups.values():
            words.sort(key=lambda word: word[7])
            items.append((min(word[1] for word in words), min(word[0] for word in words),
                          " ".join(word[4] for word in words)))
        items.extend((box[1], box[0], _spoken_table(table))
                     for box, table in zip(boxes, tables))
        items.sort(key=lambda item: (round(item[0] / 4), item[1]))
        proposed = "\n".join(item[2] for item in items if item[2]).strip()
        image = page.get_pixmap(matrix=pymupdf.Matrix(1.2, 1.2), alpha=False).tobytes("png")
    raw = PdfReader(pdf).pages[page_number - 1].extract_text() or ""
    return raw, proposed, image, boxes


def reviewed_page_text(pdf: str) -> dict[int, str]:
    """Require decisions for uncertain pages and return chosen page text."""
    _, review = scan_pdf(pdf)
    pending = [issue["page"] for issue in review["issues"]
               if str(issue["page"]) not in review["choices"]]
    if pending:
        raise ValueError(f"{len(pending)} PDF table pages need review. Click Review PDF tables first.")
    overrides = {}
    for page, choice in review["choices"].items():
        number = int(page)
        if choice["mode"] == "rows":
            overrides[number] = page_variants(pdf, number)[1]
        elif choice["mode"] == "custom":
            overrides[number] = choice["text"]
        elif choice["mode"] == "skip":
            overrides[number] = ""
    return overrides
