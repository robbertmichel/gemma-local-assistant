"""Interrupt a private llama-server HTTP body read without unloading its model."""

from contextlib import contextmanager
import fcntl
from http.client import HTTPConnection
import socket
import threading
from urllib.error import HTTPError
from urllib.request import HTTPHandler, ProxyHandler, build_opener


@contextmanager
def _socket_cancellation(socket_getter, cancelled: threading.Event | None):
    if cancelled is None:
        yield
        return
    if cancelled.is_set():
        raise InterruptedError("Gemma response cancelled")
    finished = threading.Event()
    def interrupt():
        while not finished.wait(0.05):
            if cancelled.is_set():
                transport = socket_getter()
                if transport is None:
                    continue
                try:
                    transport.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass  # The response may already have reached EOF.
                return
    watcher = threading.Thread(target=interrupt, name="gemma-response-cancel", daemon=True)
    watcher.start()
    try:
        yield
        if cancelled.is_set():
            raise InterruptedError("Gemma response cancelled")
    except Exception:
        if cancelled.is_set():
            raise InterruptedError("Gemma response cancelled") from None
        raise
    finally:
        finished.set()
        watcher.join(timeout=1)


@contextmanager
def cancellable_response(response, cancelled: threading.Event | None):
    # urllib's plain HTTPResponse owns a SocketIO below its buffered reader.
    # Capture it before another thread finishes/closes the response. In-memory
    # test responses still receive before/after cancellation checks.
    raw = getattr(getattr(response, "fp", None), "raw", None)
    transport = getattr(raw, "_sock", None)
    with _socket_cancellation(lambda: transport, cancelled):
        yield response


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


def open_cancellable(request, *, timeout: float, cancelled: threading.Event):
    """Private plain-HTTP opening, interruptible before response headers arrive."""
    transport = [None]
    class Connection(HTTPConnection):
        def connect(self):
            if cancelled.is_set():
                raise InterruptedError("Gemma response cancelled")
            original = self.timeout
            self.timeout = min(timeout, 1.0)
            try:
                super().connect()
            finally:
                self.timeout = original
            self.sock.settimeout(timeout)
            transport[0] = self.sock
            if cancelled.is_set():
                self.close()
                raise InterruptedError("Gemma response cancelled")
    class Handler(HTTPHandler):
        def http_open(self, request):
            return self.do_open(Connection, request)
    response = None
    try:
        with _socket_cancellation(lambda: transport[0], cancelled):
            try:
                # Private model traffic always goes directly to its loopback server.
                response = build_opener(ProxyHandler({}), Handler()).open(request, timeout=timeout)
            except HTTPError as error:
                response = error
                raise
        return response
    except HTTPError:
        raise  # Preserve urllib's error-body ownership for the caller.
    except BaseException:
        if response is not None:
            response.close()
        raise
