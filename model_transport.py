"""Interrupt a private llama-server HTTP body read without unloading its model."""

from contextlib import contextmanager
import fcntl
import socket
import threading


@contextmanager
def cancellable_response(response, cancelled: threading.Event | None):
    if cancelled is None:
        yield response
        return
    if cancelled.is_set():
        raise InterruptedError("Gemma response cancelled")
    # urllib's plain HTTPResponse owns a SocketIO below its buffered reader.
    # Capture it before another thread finishes/closes the response. In-memory
    # test responses have no socket and still receive before/after flag checks.
    raw = getattr(getattr(response, "fp", None), "raw", None)
    transport = getattr(raw, "_sock", None)
    finished = threading.Event()
    def interrupt():
        while not finished.wait(0.05):
            if cancelled.is_set():
                try:
                    transport.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass  # The response may already have reached EOF.
                return
    watcher = None
    if transport is not None:
        watcher = threading.Thread(target=interrupt, name="gemma-response-cancel", daemon=True)
        watcher.start()
    try:
        yield response
        if cancelled.is_set():
            raise InterruptedError("Gemma response cancelled")
    except Exception:
        if cancelled.is_set():
            raise InterruptedError("Gemma response cancelled") from None
        raise
    finally:
        finished.set()
        if watcher is not None:
            watcher.join(timeout=1)


@contextmanager
def cancellable_lock(lock, cancelled: threading.Event | None):
    if cancelled is None:
        with lock:
            yield
        return
    while True:
        if cancelled.is_set():
            raise InterruptedError("Model wait cancelled")
        if lock.acquire(timeout=0.05):
            break
    try:
        if cancelled.is_set():
            raise InterruptedError("Model wait cancelled")
        yield
    finally:
        lock.release()


def acquire_file_lock(file, cancelled: threading.Event | None) -> None:
    if cancelled is None:
        fcntl.flock(file, fcntl.LOCK_EX)
        return
    while True:
        if cancelled.is_set():
            raise InterruptedError("Model wait cancelled")
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            cancelled.wait(0.05)
