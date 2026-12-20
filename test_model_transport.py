"""Stop must interrupt a stalled HTTP body without starting/unloading any model."""

from contextlib import contextmanager, nullcontext
from http.client import HTTPConnection, HTTPResponse
import io
import json
import fcntl
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

import local_gemma
from model_transport import cancellable_response, open_cancellable


@contextmanager
def response_pair():
    client, peer = socket.socketpair()
    response = None
    try:
        peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n")
        response = HTTPResponse(client)
        response.begin()
        yield response, peer
    finally:
        if response is not None:
            response.close()
        client.close()
        peer.close()


class ModelTransportTest(unittest.TestCase):
    def test_cancel_interrupts_partial_json_and_peer_sees_disconnect(self):
        with response_pair() as (response, peer):
            peer.sendall(b'{"partial":')
            cancelled = threading.Event()
            cancel = threading.Timer(0.02, cancelled.set)
            rescue = threading.Timer(1, lambda: peer.shutdown(socket.SHUT_RDWR))
            began = time.monotonic()
            try:
                with self.assertRaises(InterruptedError), cancellable_response(response, cancelled):
                    cancel.start()
                    rescue.start()
                    json.load(response)
                self.assertLess(time.monotonic()-began, 0.5)
                peer.settimeout(0.5)
                self.assertEqual(peer.recv(1), b"")
            finally:
                cancel.cancel(); rescue.cancel()
                if cancel.ident is not None: cancel.join(1)
                if rescue.ident is not None: rescue.join(1)
        self.assertFalse(any(t.name == "gemma-response-cancel" for t in threading.enumerate()))

    def test_normal_completion_preserves_json_and_ends_watcher(self):
        with response_pair() as (response, peer):
            peer.sendall(b'{"result":42}')
            peer.shutdown(socket.SHUT_WR)
            with cancellable_response(response, threading.Event()):
                self.assertEqual(json.load(response), {"result": 42})
        self.assertFalse(any(t.name == "gemma-response-cancel" for t in threading.enumerate()))

    def test_unrelated_errors_are_not_relabelled_as_cancellation(self):
        with response_pair() as (response, _peer):
            with self.assertRaisesRegex(ValueError, "original"), cancellable_response(response, threading.Event()):
                raise ValueError("original")

    def test_precancelled_chat_does_not_start_model_server(self):
        cancelled = threading.Event()
        cancelled.set()
        with patch.object(local_gemma, "ensure_server") as start:
            with self.assertRaises(InterruptedError):
                local_gemma.chat("test", [{"role": "user", "content": "Hi"}], stream=True, cancelled=cancelled)
            start.assert_not_called()


    def test_stream_cancel_preserves_first_token_then_interrupts_stalled_read(self):
        with response_pair() as (response, peer), \
             patch.object(local_gemma, "exclusive_model_runtime", lambda **_: nullcontext()), \
             patch.object(local_gemma, "ensure_server"), \
             patch.object(local_gemma, "stop_server") as unload, \
             patch.object(local_gemma, "_request", return_value=response):
            peer.sendall(b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n')
            cancelled = threading.Event()
            chunks = local_gemma.chat("test", [{"role": "user", "content": "Hi"}], stream=True, cancelled=cancelled)
            self.assertEqual(next(chunks)["message"]["content"], "Hello")
            cancelled.set()
            rescue = threading.Timer(1, lambda: peer.shutdown(socket.SHUT_RDWR))
            rescue.start()
            try:
                with self.assertRaises(InterruptedError):
                    next(chunks)
            finally:
                chunks.close()
                rescue.cancel()
                rescue.join(1)
            unload.assert_not_called()

    def test_reply_forwards_the_request_cancellation_event(self):
        from web.chat import SpeechQueue, _reply
        cancelled = threading.Event()
        with patch("web.chat.ollama.chat", return_value=[]) as chat, \
             patch("web.image_generation.assistant_draw_request", return_value=None):
            _reply([], lambda _: None, SpeechQueue("af_bella", False), cancelled)
        self.assertIs(chat.call_args.kwargs["cancelled"], cancelled)


class RuntimeLockTest(unittest.TestCase):
    def test_cancelled_thread_lock_wait_does_not_start_model(self):
        lock, entered, release = threading.RLock(), threading.Event(), threading.Event()
        def hold():
            with lock:
                entered.set()
                release.wait(2)
        holder = threading.Thread(target=hold)
        holder.start()
        self.assertTrue(entered.wait(1))
        cancelled = threading.Event()
        timer = threading.Timer(0.02, cancelled.set)
        timer.start()
        began = time.monotonic()
        try:
            with tempfile.TemporaryDirectory() as temporary, \
                 patch.multiple(local_gemma, _lock=lock, _runtime_locked=False, PID_FILE=Path(temporary)/"server.pid"), \
                 patch.object(local_gemma, "ensure_server") as start:
                with self.assertRaises(InterruptedError):
                    next(local_gemma.chat("test", [{"role": "user", "content": "Hi"}], stream=True, cancelled=cancelled))
                start.assert_not_called()
                self.assertFalse((Path(temporary)/"server.lock").exists())
            self.assertLess(time.monotonic()-began, 0.5)
        finally:
            timer.cancel(); timer.join(1)
            release.set(); holder.join(1)

    def test_cancelled_process_lock_wait_releases_thread_lock(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cancelled = threading.Event()
            with (root/"server.lock").open("a") as held:
                fcntl.flock(held, fcntl.LOCK_EX)
                timer = threading.Timer(0.02, cancelled.set)
                timer.start()
                try:
                    with patch.multiple(local_gemma, _lock=threading.RLock(), _runtime_locked=False, PID_FILE=root/"server.pid"):
                        with self.assertRaises(InterruptedError), local_gemma.exclusive_model_runtime(cancelled):
                            self.fail("Cancelled waiter entered the runtime")
                        self.assertFalse(local_gemma._runtime_locked)
                        acquired = []
                        def other_thread():
                            did_acquire = local_gemma._lock.acquire(timeout=0.1)
                            acquired.append(did_acquire)
                            if did_acquire: local_gemma._lock.release()
                        observer = threading.Thread(target=other_thread)
                        observer.start(); observer.join(0.5)
                        self.assertEqual(acquired, [True])
                finally:
                    timer.cancel(); timer.join(1)

    def test_nested_runtime_use_preserves_owner_and_releases_file_lock(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.multiple(local_gemma, _lock=threading.RLock(), _runtime_locked=False, PID_FILE=Path(temporary)/"server.pid"):
            with local_gemma.exclusive_model_runtime():
                with local_gemma.exclusive_model_runtime(threading.Event()):
                    self.assertTrue(local_gemma._runtime_locked)
            self.assertFalse(local_gemma._runtime_locked)
            with (Path(temporary)/"server.lock").open("a") as released:
                fcntl.flock(released, fcntl.LOCK_EX | fcntl.LOCK_NB)


class HeaderRequestTest(unittest.TestCase):
    def test_header_opener_preserves_normal_and_error_response_ownership(self):
        for status in (200, 503):
            with self.subTest(status=status):
                client, peer = socket.socketpair()
                observed = []
                def connect(connection):
                    observed.append(connection.timeout)
                    connection.sock = client
                def serve():
                    data = b""
                    while b"\r\n\r\n" not in data:
                        data += peer.recv(4096)
                    body = b'{"value":42}'
                    peer.sendall((f"HTTP/1.1 {status} Result\r\nContent-Length: {len(body)}\r\n\r\n").encode()+body)
                server = threading.Thread(target=serve)
                peer.settimeout(1)
                server.start()
                try:
                    with patch.object(HTTPConnection, "connect", connect):
                        if status == 200:
                            response = open_cancellable(Request("http://127.0.0.1/test"), timeout=2, cancelled=threading.Event())
                            with response:
                                self.assertEqual(json.load(response), {"value": 42})
                        else:
                            with self.assertRaises(HTTPError) as raised:
                                open_cancellable(Request("http://127.0.0.1/test"), timeout=2, cancelled=threading.Event())
                            self.assertFalse(raised.exception.fp.closed)
                            with raised.exception as failure:
                                self.assertEqual(json.load(failure), {"value": 42})
                    self.assertEqual(observed, [1.0])
                    self.assertEqual(client.fileno(), -1)
                finally:
                    peer.close(); client.close(); server.join(1)
                self.assertFalse(server.is_alive())

    def test_request_uses_cancellable_opener_when_stop_event_is_present(self):
        event = threading.Event()
        sentinel = object()
        with patch.object(local_gemma, "open_cancellable", return_value=sentinel) as opened, \
             patch.object(local_gemma, "urlopen", side_effect=AssertionError("uncancellable opener")):
            self.assertIs(local_gemma._request("/test", {"a": 1}, cancelled=event), sentinel)
            self.assertIs(opened.call_args.kwargs["cancelled"], event)
            self.assertEqual(json.loads(opened.call_args.args[0].data), {"a": 1})

    def test_error_body_read_is_bounded_closed_and_preserves_status(self):
        class ErrorBody(io.BytesIO):
            def read(self, size=-1):
                self.requested_size = size
                if size < 0: raise AssertionError("Unbounded error body")
                return super().read(size)
        body = ErrorBody(("é"*10000).encode())
        failure = HTTPError("http://127.0.0.1/test", 503, "Unavailable", {}, body)
        with patch.object(local_gemma, "urlopen", side_effect=failure):
            with self.assertRaises(local_gemma.ResponseError) as raised:
                local_gemma._request("/test")
        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(str(raised.exception), "é"*500)
        self.assertLessEqual(body.requested_size, 2000)
        self.assertTrue(body.closed)


class StartupCancellationTest(unittest.TestCase):
    def test_cancelled_wait_preserves_existing_server_and_discards_new_startup(self):
        for existing in (True, False):
            with self.subTest(existing=existing), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                target = root / "model.gguf"
                target.touch()
                cancelled = threading.Event()
                timer = threading.Timer(0.02, cancelled.set)
                with patch.multiple(local_gemma, PROFILES={}, TARGET=target, DRAFT=None,
                                    PID_FILE=root / "pid", LOG_FILE=root / "log", _process=None), \
                     patch.object(local_gemma, "_managed_pid", return_value=88 if existing else None), \
                     patch.object(local_gemma, "_healthy", return_value=False) as health, \
                     patch.object(local_gemma.shutil, "which", return_value="/fake/llama-server"), \
                     patch.object(local_gemma.subprocess, "Popen") as launch, \
                     patch.object(local_gemma, "stop_server") as stop:
                    launch.return_value.pid = 99
                    launch.return_value.poll.return_value = None
                    started = time.monotonic()
                    timer.start()
                    try:
                        with self.assertRaises(InterruptedError):
                            local_gemma.ensure_server(cancelled=cancelled)
                    finally:
                        timer.cancel()
                        timer.join(1)
                    self.assertLess(time.monotonic() - started, 0.4)
                    self.assertTrue(all(call.kwargs["cancelled"] is cancelled for call in health.call_args_list))
                    self.assertEqual(launch.call_count, 0 if existing else 1)
                    self.assertEqual(launch.return_value.terminate.call_count, 0 if existing else 1)
                    self.assertFalse((root / "pid").exists())
                    stop.assert_not_called()
                    self.assertFalse(local_gemma._runtime_locked)


if __name__ == "__main__":
    unittest.main()
