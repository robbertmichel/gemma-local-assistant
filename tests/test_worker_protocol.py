"""Readiness must remain bounded for partial frames and release failed processes."""

import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from voice.worker_protocol import ResponseReader, read_ready
from voice_engine import KokoroVoice


@contextlib.contextmanager
def pipe():
    reader, writer = os.pipe()
    with os.fdopen(reader, "rb", buffering=0) as stream:
        try:
            yield stream, writer
        finally:
            os.close(writer)


class HandshakeTest(unittest.TestCase):
    def test_fragmented_readiness_and_eof(self):
        with pipe() as (stream, writer):
            os.write(writer, b'{"ready":')
            thread = threading.Thread(target=lambda: os.write(writer, b'true}\n'))
            thread.start()
            self.assertTrue(read_ready(stream, timeout=1)["ready"])
            thread.join(1)
            self.assertFalse(stream.closed)
        reader, writer = os.pipe()
        os.close(writer)
        with os.fdopen(reader, "rb") as stream:
            with self.assertRaisesRegex(RuntimeError, "exited"):
                read_ready(stream, timeout=1)

    def test_partial_line_times_out_and_can_be_cancelled(self):
        with pipe() as (stream, writer):
            os.write(writer, b'{"ready":')
            began = time.monotonic()
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                read_ready(stream, timeout=0.03)
            self.assertLess(time.monotonic()-began, 1)
        with pipe() as (stream, writer):
            event = threading.Event()
            timer = threading.Timer(0.02, event.set)
            timer.start()
            try:
                with self.assertRaises(InterruptedError):
                    read_ready(stream, timeout=5, cancelled=event)
            finally:
                timer.cancel()
                timer.join(1)

    def test_malformed_and_oversized_frames_are_rejected(self):
        for data in (b'garbage\n', b'{"ready":false}\n', b'[]\n',
                     b'{"ready":true}\nextra', b'x'*4097):
            with self.subTest(data=data[:30]), pipe() as (stream, writer):
                os.write(writer, data)
                with self.assertRaises(RuntimeError):
                    read_ready(stream, timeout=1)


class ResponseTest(unittest.TestCase):
    def test_log_lines_and_buffered_following_frames_preserve_audio(self):
        with pipe() as (stream, writer):
            os.write(writer, b'log notice\n{"ok":true,"audio":"first"}\n{"ok":true,"audio":"second"}\n')
            reader, ignored = ResponseReader(stream), []
            self.assertEqual(reader.read(timeout=1, on_ignored=ignored.append)["audio"], "first")
            self.assertEqual(reader.read(timeout=1)["audio"], "second")
            self.assertEqual(ignored, ["log notice"])

    def test_partial_response_timeout_and_size_cap_are_bounded(self):
        with pipe() as (stream, writer):
            os.write(writer, b'{"ok":true,"audio":"partial')
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                ResponseReader(stream).read(timeout=0.03)
        with pipe() as (stream, writer):
            os.write(writer, b'x'*65)
            with self.assertRaisesRegex(RuntimeError, "size limit"):
                ResponseReader(stream).read(timeout=1, limit=64)

    def test_invalid_unicode_objects_and_excess_stdout_are_rejected(self):
        for data in (b'{"ok":"\xff"}\n', b'[]\n', b'invalid\n'*10):
            with self.subTest(data=data), pipe() as (stream, writer):
                os.write(writer, data)
                with self.assertRaises(RuntimeError):
                    ResponseReader(stream).read(timeout=1)

    def test_cancelled_response_is_not_returned_even_when_buffered(self):
        with pipe() as (stream, writer):
            os.write(writer, b'{"ok":true,"audio":"stale"}\n')
            event = threading.Event()
            event.set()
            with self.assertRaises(InterruptedError):
                ResponseReader(stream, event).read(timeout=1)


@contextlib.contextmanager
def worker_fixture(code):
    real_spawn = subprocess.Popen
    children = []
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root/"voice").mkdir()
        def spawn(_command, **kwargs):
            child = real_spawn([sys.executable, "-u", "-c", code], **kwargs)
            children.append((child, kwargs["stderr"]))
            return child
        try:
            with patch("voice_engine.PROJECT_ROOT", root), \
                 patch("voice_engine.WORKER_PYTHON", Path(sys.executable)), \
                 patch("voice_engine.subprocess.Popen", side_effect=spawn), \
                 patch("voice_engine.atexit.register"), \
                 patch.dict("os.environ", {"KOKORO_RUNTIME": "mlx"}):
                yield children
        finally:
            for child, log in children:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=2)
                child.stdin.close()
                child.stdout.close()
                log.close()


class WorkerLifecycleTest(unittest.TestCase):
    def test_partial_synthesis_timeout_reaps_process_and_releases_handles(self):
        code = ('import sys,time; print(\'{"ready":true}\',flush=True); sys.stdin.readline(); '
                'sys.stdout.write(\'{"ok":true,"audio":"partial\'); sys.stdout.flush(); time.sleep(30)')
        original_read = ResponseReader.read
        def short_read(reader, **kwargs):
            return original_read(reader, timeout=0.03, **kwargs)
        with worker_fixture(code) as children, patch.object(ResponseReader, "read", short_read):
            engine = KokoroVoice()
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, "timed out"):
                engine.speak("A test sentence.", return_audio=True)
            child, log = children[0]
            self.assertIsNotNone(child.poll())
            self.assertTrue(child.stdout.closed and child.stdin.closed and log.closed)

    def test_cancel_during_startup_reaps_the_stalled_worker(self):
        event = threading.Event()
        def wait(stream, **kwargs):
            self.assertIs(kwargs["cancelled"], event)
            timer = threading.Timer(0.02, event.set)
            timer.start()
            try:
                return read_ready(stream, **kwargs)
            finally:
                timer.cancel()
                timer.join(1)
        with worker_fixture("import time; time.sleep(30)") as children, \
             patch("voice_engine.read_ready", side_effect=wait):
            with self.assertRaises(InterruptedError):
                KokoroVoice(cancelled=event)
            child, log = children[0]
            self.assertIsNotNone(child.poll())
            self.assertTrue(child.stdout.closed and log.closed)

    def test_bad_readiness_reaps_process_and_closes_handles(self):
        code = "import time; print('invalid readiness',flush=True); time.sleep(30)"
        with worker_fixture(code) as children:
            with self.assertRaisesRegex(RuntimeError, "invalid readiness"):
                KokoroVoice()
            child, log = children[0]
            self.assertIsNotNone(child.poll())
            self.assertTrue(child.stdin.closed and child.stdout.closed and log.closed)

    def test_normal_shutdown_is_reaped_and_idempotent(self):
        code = 'import sys; print(\'{"ready":true}\\n\',end="",flush=True); sys.stdin.readline()'
        with worker_fixture(code) as children:
            engine = KokoroVoice()
            engine.close()
            engine.close()
            child, log = children[0]
            self.assertEqual(child.poll(), 0)
            self.assertTrue(child.stdin.closed and child.stdout.closed and log.closed)

    def test_shutdown_escalates_to_kill_with_bounded_waits(self):
        from unittest.mock import Mock
        engine = KokoroVoice.__new__(KokoroVoice)
        engine.onnx = False
        engine.worker = Mock()
        engine.worker.poll.return_value = None
        engine.worker.wait.side_effect = [subprocess.TimeoutExpired("close", 5),
                                         subprocess.TimeoutExpired("stop", 2), 0]
        engine.worker_log = Mock()
        engine.close()
        engine.worker.terminate.assert_called_once()
        engine.worker.kill.assert_called_once()
        self.assertEqual([call.kwargs["timeout"] for call in engine.worker.wait.call_args_list], [5, 2, 2])
        engine.worker.stdout.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
