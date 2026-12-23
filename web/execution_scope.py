"""App-owned execution state shared by one HTTP worker and its async tools."""

from contextlib import contextmanager
from contextvars import ContextVar
from asyncio import CancelledError
from uuid import uuid4

from web import execution_store as store

_CURRENT = ContextVar('gemma_execution', default=None)


class Execution:
    def __init__(self, request_id=None, cancelled=None):
        self.id = store.identifier(request_id if request_id is not None else uuid4().hex)
        self.cancelled = cancelled
        self.started = False
        self.status = None
        self.verified_count = 0
        self.storage_failed = False

    def check_cancelled(self):
        if self.cancelled is not None and self.cancelled.is_set():
            raise InterruptedError('Chat request cancelled')

    def begin(self):
        self.check_cancelled()
        if not self.started:
            try:
                store.begin(self.id)
            except store.EvidenceError:
                self.storage_failed = True
                raise
            self.started = True

    def finish(self, *, failed=False):
        self.begin()
        try:
            self.status, self.verified_count = store.finish(self.id, failed=failed)
        except store.EvidenceError:
            self.storage_failed = True
            raise

    def interrupt(self):
        self.status = 'stopped'
        if self.started:
            try:
                store.stop(self.id)
            except store.EvidenceError:
                self.storage_failed = True

    def task_status(self):
        if self.storage_failed:
            return 'error', 'Execution evidence unavailable; inspect saved files before retrying.'
        if self.status == 'verified':
            return 'done', f'Verified {self.verified_count} saved workbook(s).'
        if self.status == 'partial':
            return 'error', f'Partially verified: {self.verified_count} saved workbook(s); other changes unfinished.'
        if self.status == 'unverified':
            return 'error', 'Requested work remains unverified; inspect any saved outputs before retrying.'
        if self.status == 'stopped':
            return 'stopped', 'Stopped; existing saved files and execution evidence retained.'
        return 'done', 'Reply finished; no external action confirmed.'


def current_execution():
    return _CURRENT.get() or Execution()


@contextmanager
def execution_scope(request_id, cancelled=None):
    execution = Execution(request_id, cancelled)
    token = _CURRENT.set(execution)
    try:
        yield execution
    except (InterruptedError, CancelledError) as error:
        execution.interrupt()
        if isinstance(error, CancelledError):
            raise InterruptedError('Chat request cancelled') from error
        raise
    except Exception as error:
        if execution.cancelled is not None and execution.cancelled.is_set():
            execution.interrupt()
            raise InterruptedError('Chat request cancelled') from error
        if execution.started:
            try:
                execution.finish(failed=True)
            except (store.EvidenceError, InterruptedError):
                execution.storage_failed = True
        raise
    finally:
        _CURRENT.reset(token)
