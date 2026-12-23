"""Private durable execution metadata; raw arguments and cell values are excluded."""

from contextlib import contextmanager, closing
from datetime import datetime, timezone
import os
from pathlib import Path, PurePosixPath
import re

DATABASE = Path(__file__).parent/'data/execution-receipts/receipts.sqlite'
_ID = re.compile(r'[0-9a-f]{32}')
_HASH = re.compile(r'[0-9a-f]{64}')


class EvidenceError(ValueError):
    pass


def identifier(value):
    if type(value) is not str or not _ID.fullmatch(value):
        raise EvidenceError('Invalid execution identifier')
    return value


def digest(value):
    if type(value) is not str or not _HASH.fullmatch(value):
        raise EvidenceError('Invalid execution digest')
    return value


def _now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _database(create=True):
    import sqlite3

    try:
        if DATABASE.parent.is_symlink() or DATABASE.is_symlink():
            raise EvidenceError('Execution storage must not use symlinks')
        if not create and not DATABASE.exists():
            yield None
            return
        DATABASE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not DATABASE.exists():
            try:
                os.close(os.open(DATABASE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            except FileExistsError:
                pass
        if DATABASE.stat().st_mode & 0o077:
            raise EvidenceError('Execution storage must be private (mode 600)')
        target = DATABASE if create else DATABASE.resolve().as_uri()+'?mode=ro'
        with closing(sqlite3.connect(target, timeout=5, uri=not create)) as connection:
            connection.row_factory = sqlite3.Row
            if connection.execute('PRAGMA user_version').fetchone()[0] not in ((0, 1) if create else (1,)):
                raise EvidenceError('Unsupported execution storage version')
            if not create:
                yield connection
                return
            connection.execute('PRAGMA synchronous=FULL')
            with connection:
                connection.execute('CREATE TABLE IF NOT EXISTS requests '
                    '(id TEXT PRIMARY KEY, status TEXT NOT NULL, updated TEXT NOT NULL)')
                connection.execute('CREATE TABLE IF NOT EXISTS attempts '
                    '(request_id TEXT, sequence INTEGER, operation TEXT, arguments_sha256 TEXT, '
                    'source_id TEXT, source_sha256 TEXT, status TEXT, saved_as TEXT, '
                    'output_sha256 TEXT, item_count INTEGER, verified_at TEXT, updated TEXT, '
                    'PRIMARY KEY(request_id, sequence), '
                    'UNIQUE(request_id, operation, arguments_sha256))')
                connection.execute('PRAGMA user_version=1')
            with connection:
                yield connection
    except (OSError, sqlite3.Error) as error:
        raise EvidenceError('Execution evidence could not be stored or read') from error


def exists(request_id):
    identifier(request_id)
    with _database(create=False) as connection:
        return connection is not None and connection.execute(
            'SELECT 1 FROM requests WHERE id=?', (request_id,)).fetchone() is not None


def begin(request_id):
    identifier(request_id)
    with _database() as connection:
        connection.execute('INSERT INTO requests VALUES (?, ?, ?)',
                           (request_id, 'processing', _now()))


def start_attempt(request_id, operation, arguments_sha256, source_id, source_sha256):
    identifier(request_id)
    digest(arguments_sha256)
    if type(operation) is not str or operation not in {'write_cells', 'create_workbook'}:
        raise EvidenceError('Unknown execution operation')
    if operation == 'write_cells':
        if type(source_id) is not str or not 0 < len(source_id) <= 1024 or '\x00' in source_id:
            raise EvidenceError('Missing source identity')
        if source_id.startswith('@upload/'):
            identifier(source_id.removeprefix('@upload/'))
        else:
            path = PurePosixPath(source_id)
            if (path.is_absolute() or '..' in path.parts or path.suffix.lower() != '.xlsx'
                    or path.as_posix() != source_id):
                raise EvidenceError('Invalid source identity')
        digest(source_sha256)
    elif source_id is not None or source_sha256 is not None:
        raise EvidenceError('New workbooks must not claim an existing source')
    with _database() as connection:
        connection.execute('BEGIN IMMEDIATE')
        state = connection.execute('SELECT status FROM requests WHERE id=?', (request_id,)).fetchone()
        if state is None or state[0] != 'processing':
            raise EvidenceError('Execution request is absent or already finished')
        if connection.execute('SELECT 1 FROM attempts WHERE request_id=? AND status IN (?, ?)',
                              (request_id, 'pending', 'unverified')).fetchone():
            raise EvidenceError('An earlier write is uncertain; inspect saved files before more changes')
        sequence = connection.execute('SELECT COUNT(*) FROM attempts WHERE request_id=?',
                                      (request_id,)).fetchone()[0]+1
        if sequence > 40:
            raise EvidenceError('Execution attempt limit reached')
        connection.execute('INSERT INTO attempts VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, ?)',
            (request_id, sequence, operation, arguments_sha256, source_id, source_sha256, 'pending', _now()))
    return sequence


def verify_attempt(request_id, sequence, saved_as, output_sha256, count):
    identifier(request_id)
    digest(output_sha256)
    if type(sequence) is not int or not 1 <= sequence <= 40 or type(count) is not int or not 1 <= count <= 500:
        raise EvidenceError('Invalid verified attempt count or sequence')
    if type(saved_as) is not str or len(saved_as) > 1024:
        raise EvidenceError('Invalid saved output identity')
    path = PurePosixPath(saved_as)
    if (len(path.parts) != 2 or path.parts[0] != 'excel-output'
            or path.suffix.lower() != '.xlsx' or path.as_posix() != saved_as or '\x00' in saved_as):
        raise EvidenceError('Invalid saved output identity')
    with _database() as connection:
        changed = connection.execute('UPDATE attempts SET status=?, saved_as=?, output_sha256=?, '
            'item_count=?, verified_at=?, updated=? WHERE request_id=? AND sequence=? AND status=? '
            'AND (operation=? OR ?<=200) '
            'AND EXISTS (SELECT 1 FROM requests WHERE id=? AND status=?)',
            ('verified', saved_as, output_sha256, count, _now(), _now(), request_id, sequence,
             'pending', 'create_workbook', count, request_id, 'processing')).rowcount
        if changed != 1:
            raise EvidenceError('Missing, duplicate or finished execution attempt')


def read(request_id):
    identifier(request_id)
    with _database(create=False) as connection:
        if connection is None:
            return None
        connection.execute('BEGIN')
        request = connection.execute('SELECT * FROM requests WHERE id=?', (request_id,)).fetchone()
        if request is None:
            return None
        attempts = connection.execute('SELECT * FROM attempts WHERE request_id=? ORDER BY sequence',
                                      (request_id,)).fetchall()
        return dict(request, attempts=[dict(row) for row in attempts])


def invalidate(request_id, sequence, *, stale=False):
    identifier(request_id)
    if type(sequence) is not int or not 1 <= sequence <= 40 or type(stale) is not bool:
        raise EvidenceError('Invalid uncertain attempt')
    with _database() as connection:
        changed = connection.execute('UPDATE attempts SET status=?, updated=? '
            'WHERE request_id=? AND sequence=? AND status=?',
            ('stale' if stale else 'unverified', _now(), request_id, sequence,
             'verified' if stale else 'pending')).rowcount
        if changed != 1:
            row = connection.execute('SELECT status FROM attempts WHERE request_id=? AND sequence=?',
                                     (request_id, sequence)).fetchone()
            if row is None or row[0] != ('stale' if stale else 'unverified'):
                raise EvidenceError('Attempt cannot change to this evidence state')


def finish(request_id, *, failed=False):
    identifier(request_id)
    if type(failed) is not bool:
        raise EvidenceError('Execution failure flag must be boolean')
    with _database() as connection:
        connection.execute('BEGIN IMMEDIATE')
        request = connection.execute('SELECT status FROM requests WHERE id=?', (request_id,)).fetchone()
        if request is None or request[0] == 'stopped':
            raise EvidenceError('Missing or stopped execution request')
        rows = connection.execute('SELECT status FROM attempts WHERE request_id=?', (request_id,)).fetchall()
        verified = sum(row[0] == 'verified' for row in rows)
        status = ('verified' if verified and verified == len(rows) and not failed else
                  'partial' if verified else 'unverified')
        connection.execute('UPDATE requests SET status=?, updated=? WHERE id=?',
                           (status, _now(), request_id))
    return status, verified


def stop(request_id):
    identifier(request_id)
    with _database() as connection:
        if connection.execute('UPDATE requests SET status=?, updated=? WHERE id=?',
                              ('stopped', _now(), request_id)).rowcount != 1:
            raise EvidenceError('Missing execution request')
