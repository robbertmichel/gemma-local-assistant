"""Bound local document passages to an exact source version and location."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile

from attachments import MAX_BYTES


def source_path(folder, name):
    if type(name) is not str or not 0 < len(name) <= 1024:
        raise ValueError('Invalid document source identity')
    relative = PurePosixPath(name)
    if (relative.is_absolute() or relative.as_posix() != name
            or any(part.startswith('.') for part in relative.parts) or '\x00' in name):
        raise ValueError('Invalid document source identity')
    path = folder / name
    if path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
        raise ValueError('Document source is outside the permitted folder')
    return path


def copy_digest(path, output=None, max_bytes=MAX_BYTES):
    """Stream a bounded regular file; optional output gets the exact hashed bytes."""
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError('Invalid source byte budget')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= max_bytes:
            raise ValueError('Document source is not a bounded regular file')
        digest = hashlib.sha256()
        total = 0
        while chunk := stream.read(min(256*1024, max_bytes+1-total)):
            total += len(chunk)
            if total > max_bytes:
                raise ValueError('Document grew beyond its source budget')
            digest.update(chunk)
            if output is not None:
                output.write(chunk)
        if total == 0:
            raise ValueError('Document source is empty')
        return digest.hexdigest()


@contextmanager
def snapshot(path, max_bytes=MAX_BYTES):
    with tempfile.TemporaryDirectory(prefix='gemma-document-snapshot-') as directory:
        target = Path(directory)/('input'+path.suffix)
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'wb') as output:
            digest = copy_digest(path, output, max_bytes)
        yield target, digest


def snapshot_stream(path, max_bytes=MAX_BYTES):
    """Transfer an anonymous temporary file to a response; closing frees it."""
    stream = tempfile.TemporaryFile()
    try:
        digest = copy_digest(path, stream, max_bytes)
        size = stream.tell()
        stream.seek(0)
        return stream, digest, size
    except BaseException:
        stream.close()
        raise


def bind_passage(folder, row, expected_sha256, fingerprints):
    name, page, location, excerpt = row
    if (page is not None and (type(page) is not int or page < 1)
            or type(location) is not str or not 0 < len(location) <= 256
            or type(excerpt) is not str or not 0 < len(excerpt) <= 1400):
        raise ValueError('Malformed document passage metadata')
    path = source_path(folder, name)
    if name not in fingerprints:
        fingerprints[name] = copy_digest(path)
    if fingerprints[name] != expected_sha256:
        raise ValueError('Indexed document source changed')
    excerpt_sha256 = hashlib.sha256(excerpt.encode('utf-8')).hexdigest()
    identity = json.dumps([name, expected_sha256, page, location, excerpt_sha256], ensure_ascii=True)
    return {'file': name, 'page': page, 'location': location, 'excerpt': excerpt,
            'source_sha256': expected_sha256, 'excerpt_sha256': excerpt_sha256,
            'source_id': 'D'+hashlib.sha256(identity.encode('utf-8')).hexdigest()[:24]}
