"""Extract local document text for a single chat message."""

from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import pymupdf
from pypdf import PdfReader

from model_profiles import FULL
from model_runtime import CONTEXT_TOKENS


MAX_BYTES = 50 * 1024 * 1024
MAX_CHARS = 48_000 * CONTEXT_TOKENS // FULL.context
SECTION_CHARS = 18_000 * CONTEXT_TOKENS // FULL.context
TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".html", ".htm", ".xml", ".py"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def read_image_attachment(path: str) -> bytes:
    """Render one local image as a bounded PNG for Gemma vision."""
    file = Path(path).expanduser().resolve(strict=True)
    if file.suffix.lower() not in IMAGE_SUFFIXES or not 0 < file.stat().st_size <= MAX_BYTES:
        raise ValueError("Choose a PNG, JPG, or WebP image under 50 MB")
    with pymupdf.open(file) as image:
        if len(image) != 1 or image[0].rect.is_empty:
            raise ValueError("Choose a readable, single-frame image")
        page = image[0]
        scale = min(1.0, 1600 / max(page.rect.width, page.rect.height))
        return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")


def _read_bounded_text(file: Path, limit: int) -> str:
    """Retain a prefix, still validating the entire UTF-8 input and strip boundary."""
    parts: list[str] = []
    retained = total = trimmed_size = 0
    started = False
    with file.open(encoding="utf-8-sig") as source:
        while chunk := source.read(64 * 1024):
            if not started:
                chunk = chunk.lstrip()
                if not chunk:
                    continue
                started = True
            meaningful = chunk.rstrip()
            if meaningful:
                trimmed_size = total + len(meaningful)
            if retained < limit:
                prefix = chunk[:limit-retained]
                parts.append(prefix)
                retained += len(prefix)
            total += len(chunk)
    if not started:
        raise ValueError("No readable text found in this file")
    content = "".join(parts)
    if trimmed_size > limit:
        return content + f"\n[Document truncated at {limit:,} characters]"
    return content.rstrip()


def read_attachment(path: str, max_chars: int | None = MAX_CHARS) -> str:
    """Return supported file text, refusing oversized or empty documents."""
    file = Path(path).expanduser().resolve(strict=True)
    if not file.is_file() or (file_bytes := file.stat().st_size) > MAX_BYTES:
        raise ValueError("Choose a file smaller than 50 MB")
    suffix = file.suffix.lower()
    if suffix in TEXT_SUFFIXES:
        if max_chars is not None and max_chars >= 0 and file_bytes > 64 * 1024:
            return _read_bounded_text(file, max_chars)
        content = file.read_text(encoding="utf-8-sig")
    elif suffix == ".pdf":
        content = "\n".join(page.extract_text() or "" for page in PdfReader(file).pages)
    elif suffix == ".docx":
        with ZipFile(file) as archive:
            if archive.getinfo("word/document.xml").file_size > 256 * 1024:
                from docx_text import read_docx
                return read_docx(file, max_chars)
            document = ElementTree.fromstring(archive.read("word/document.xml"))
        paragraphs = document.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p")
        content = "\n".join("".join(node.text or "" for node in paragraph.iter(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")) for paragraph in paragraphs)
    else:
        raise ValueError("Supported files: TXT, MD, CSV, JSON, HTML, XML, PY, PDF, DOCX")
    content = content.strip()
    if not content:
        raise ValueError("No readable text found in this file")
    if max_chars is not None and len(content) > max_chars:
        content = content[:max_chars] + f"\n[Document truncated at {max_chars:,} characters]"
    return content
