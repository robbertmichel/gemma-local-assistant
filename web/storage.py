"""Keep browser uploads and generated MP3s inside the local project."""

import re
from pathlib import Path
from uuid import uuid4

from werkzeug.utils import secure_filename
import pymupdf

from attachments import IMAGE_SUFFIXES, MAX_BYTES, TEXT_SUFFIXES


ROOT = Path(__file__).resolve().parent / "data"
UPLOADS = ROOT / "uploads"
EXPORTS = ROOT / "exports"
ALLOWED = TEXT_SUFFIXES | {".pdf", ".docx", ".xlsx"} | IMAGE_SUFFIXES
IDENTIFIER = re.compile(r"^[0-9a-f]{32}$")


def save_upload(file) -> tuple[str, str]:
    name = secure_filename(file.filename or "")
    if not name or Path(name).suffix.lower() not in ALLOWED:
        raise ValueError("Choose a supported document or PNG, JPG, or WebP image")
    identifier = uuid4().hex
    folder = UPLOADS / identifier
    folder.mkdir(parents=True)
    target = folder / name
    file.save(target, buffer_size=256 * 1024)
    if not target.stat().st_size or target.stat().st_size > MAX_BYTES:
        target.unlink(missing_ok=True)
        folder.rmdir()
        raise ValueError("Choose a nonempty file under 50 MB")
    if target.suffix.lower() in IMAGE_SUFFIXES:
        try:
            with target.open("rb") as stream:
                header = stream.read(12)
            suffix = target.suffix.lower()
            valid_header = (header.startswith(b"\x89PNG\r\n\x1a\n") if suffix == ".png"
                            else header.startswith(b"\xff\xd8\xff") if suffix in {".jpg", ".jpeg"}
                            else header.startswith(b"RIFF") and header[8:12] == b"WEBP")
            if not valid_header:
                raise ValueError("Image format does not match the filename")
            with pymupdf.open(target) as image:
                if len(image) != 1 or image[0].rect.is_empty:
                    raise ValueError("Choose a readable, single-frame image")
        except (pymupdf.FileDataError, pymupdf.EmptyFileError, ValueError):
            target.unlink(missing_ok=True)
            folder.rmdir()
            raise ValueError("Choose a readable PNG, JPG, or WebP image") from None
    return identifier, name


def uploaded_path(identifier: str) -> Path:
    if not IDENTIFIER.fullmatch(identifier):
        raise ValueError("Unknown attachment")
    folder = UPLOADS / identifier
    files = list(folder.iterdir()) if folder.is_dir() else []
    if len(files) != 1 or not files[0].is_file():
        raise ValueError("Attachment is no longer available")
    return files[0]


def export_path(identifier: str) -> Path:
    if not IDENTIFIER.fullmatch(identifier):
        raise ValueError("Unknown export")
    EXPORTS.mkdir(parents=True, exist_ok=True)
    return EXPORTS / f"{identifier}.mp3"
