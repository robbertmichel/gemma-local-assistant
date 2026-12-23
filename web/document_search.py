"""Incremental local full-text index for files in Gemma Files."""

import os
import re
import sqlite3
import threading
from pathlib import Path

import pymupdf

from attachments import MAX_BYTES, read_attachment
from web.library import FOLDER
from web.document_evidence import bind_passage, copy_digest, snapshot


DB = Path(__file__).resolve().parent / "data" / "document-search.sqlite"
SUFFIXES = {".pdf", ".md", ".txt", ".docx", ".csv", ".html", ".htm", ".xml"}
PAGE_MARKER = re.compile(r"(?m)^\[Page (\d+)\]\s*$")
WORDS = re.compile(r"[\w]{3,}", re.UNICODE)
STOP = {"about", "after", "also", "and", "are", "can", "dama", "define", "definition", "does", "explain", "for", "from", "have", "how", "into", "its", "mean", "means", "my", "our", "say", "search", "show", "that", "the", "their", "there", "these", "this", "what", "when", "where", "which", "with", "your", "files", "documents", "gemma"}
_lock = threading.Lock()


def _connection() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB, timeout=30)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("CREATE TABLE IF NOT EXISTS documents (path TEXT PRIMARY KEY, mtime_ns INTEGER, size INTEGER, source_sha256 TEXT NOT NULL DEFAULT '')")
    if 'source_sha256' not in {row[1] for row in connection.execute('PRAGMA table_info(documents)')}:
        connection.commit()
        with connection:
            connection.execute('BEGIN IMMEDIATE')
            if 'source_sha256' not in {row[1] for row in connection.execute('PRAGMA table_info(documents)')}:
                connection.execute("ALTER TABLE documents ADD COLUMN source_sha256 TEXT NOT NULL DEFAULT ''")
    connection.execute("CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(path UNINDEXED, page UNINDEXED, location UNINDEXED, content, tokenize='unicode61')")
    connection.commit()
    return connection


def _files() -> dict[str, Path]:
    found = {}
    FOLDER.mkdir(exist_ok=True)
    root = FOLDER.resolve()
    pending = [FOLDER]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                if entry.name.startswith(".") or entry.is_symlink():
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(Path(entry.path))
                        continue
                    path = Path(entry.path)
                    if path.suffix.lower() not in SUFFIXES or not entry.is_file(follow_symlinks=False):
                        continue
                    if (not path.resolve().is_relative_to(root)
                            or not 0 < entry.stat(follow_symlinks=False).st_size <= MAX_BYTES):
                        continue
                    found[path.relative_to(FOLDER).as_posix()] = path
                except FileNotFoundError:
                    continue  # A concurrent deletion must not break every search.
    return found


def _chunks(text: str, size: int = 1400, overlap: int = 180):
    clean = re.sub(r"\s+", " ", text).strip()
    start = 0
    while start < len(clean):
        end = min(start + size, len(clean))
        if end < len(clean):
            space = clean.rfind(" ", start + size // 2, end)
            if space > start:
                end = space
        chunk = clean[start:end].strip()
        if chunk:
            yield chunk
        if end == len(clean):
            break
        start = max(start + 1, end - overlap)


def _sections(path: Path):
    if path.suffix.lower() == ".pdf":
        with pymupdf.open(path) as document:
            for number, page in enumerate(document, 1):
                text = page.get_text("text")
                if text.strip():
                    yield number, f"PDF page {number}", text
    else:
        text = read_attachment(str(path), max_chars=None)
        if path.suffix.lower() == ".md" and PAGE_MARKER.search(text):
            matches = list(PAGE_MARKER.finditer(text))
            for index, match in enumerate(matches):
                end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
                section = text[match.end():end]
                if section.strip():
                    page = int(match.group(1))
                    yield page, f"Page {page}", section
        else:
            lines = text.splitlines()
            for start in range(0, len(lines), 27):
                section = "\n".join(lines[start:start + 30])
                if section.strip():
                    yield None, f"Lines {start + 1}–{min(start + 30, len(lines))}", section


def refresh_index(force=()) -> dict:
    """Index changed files and remove deleted files; keep source locations."""
    with _lock:
        files = _files()
        connection = _connection()
        changed = 0
        try:
            recorded = {row[0]: (row[1], row[2], row[3]) for row in connection.execute("SELECT path, mtime_ns, size, source_sha256 FROM documents")}
            for name in set(recorded) - set(files):
                with connection:
                    connection.execute("DELETE FROM passages WHERE path=?", (name,))
                    connection.execute("DELETE FROM documents WHERE path=?", (name,))
            for name, path in files.items():
                try:
                    stat = path.stat()
                    fingerprint = copy_digest(path, max_bytes=MAX_BYTES)
                except (OSError, ValueError):
                    continue
                previous = recorded.get(name)
                if (name not in force and previous and previous[2] == fingerprint
                        and previous[:2] == (stat.st_mtime_ns, stat.st_size)):
                    continue
                rows = []
                try:
                    with snapshot(path, MAX_BYTES) as (frozen, source_sha256):
                        for page, location, content in _sections(frozen):
                            for chunk in _chunks(content):
                                rows.append((name, page, location, chunk))
                    if copy_digest(path, max_bytes=MAX_BYTES) != source_sha256:
                        continue
                except (ValueError, UnicodeError, OSError):
                    continue
                with connection:
                    connection.execute("DELETE FROM passages WHERE path=?", (name,))
                    connection.executemany("INSERT INTO passages(path,page,location,content) VALUES (?,?,?,?)", rows)
                    connection.execute("INSERT OR REPLACE INTO documents(path,mtime_ns,size,source_sha256) VALUES (?,?,?,?)",
                                       (name, stat.st_mtime_ns, stat.st_size, source_sha256))
                changed += 1
            count = connection.execute("SELECT count(*) FROM passages").fetchone()[0]
            return {"files": len(files), "passages": count, "updated": changed}
        finally:
            connection.close()


def search_documents(query: str, limit: int = 6) -> list[dict]:
    if type(query) is not str or not query.strip() or len(query) > 2000:
        raise ValueError('Provide a document question under 2,001 characters')
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError('Use an integer document limit from 1 to 10')
    terms = [word.casefold() for word in WORDS.findall(query) if word.casefold() not in STOP]
    terms = list(dict.fromkeys(terms))[:10]
    if not terms:
        raise ValueError("Give me a topic to search for")
    quoted = [f'"{term}"' for term in terms]
    expression = " AND ".join(quoted)
    refresh_index()
    for attempt in range(2):
        rows = _query_rows(expression, " OR ".join(quoted), limit)
        fingerprints, result, stale, identities = {}, [], set(), {}
        for row in rows:
            try:
                checked = bind_passage(FOLDER, row[:4], row[4], fingerprints)
                previous = identities.get(checked['source_id'])
                if previous is not None and previous != checked:
                    raise ValueError('Ambiguous document source identity')
                if previous is None:
                    result.append(checked)
                    identities[checked['source_id']] = checked
            except (OSError, ValueError):
                stale.add(row[0])
        if not stale:
            return result
        if attempt == 0:
            refresh_index(force=stale)
    raise ValueError('Document sources changed during search; inspect the files and search again')


def _query_rows(expression, fallback, count):
    connection = _connection()
    try:
        statement = ("SELECT passages.path,page,location,content,source_sha256 FROM passages "
                     "JOIN documents ON documents.path=passages.path WHERE passages MATCH ? "
                     "ORDER BY CASE WHEN passages.path LIKE 'work/%' THEN 1 ELSE 0 END, "
                     "bm25(passages), passages.path, page, location LIMIT ?")
        rows = connection.execute(statement, (expression, count)).fetchall()
        if not rows:
            rows = connection.execute(statement, (fallback, count)).fetchall()
        return rows
    finally:
        connection.close()
