"""Optional observer checks; direct SDK-Python execution needs no app imports."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from benchmarks import litert_guard as guard
except ImportError:
    guard = None


@unittest.skipIf(guard is None, 'Observer psutil lives in the isolated SDK environment')
class CodingObserverTest(unittest.TestCase):
    def test_deadline_requires_bounded_exact_integer_before_launch(self):
        for value in (True, 0, 3601, 1.0, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                guard.run([], Path('/unused'), value)

    def test_existing_default_remains_six_hundred_seconds(self):
        with tempfile.TemporaryDirectory() as temporary, redirect_stdout(io.StringIO()):
            prefix = Path(temporary)/'quick'
            guard.run([sys.executable, '-c', "print('ready')"], prefix)
            result = json.loads(prefix.with_suffix('.json').read_text())
        self.assertEqual(result['deadline_seconds'], 600)
        self.assertEqual(result['exitcode'], 0)
        self.assertIsNone(result['stop_reason'])

    def test_short_deadline_stops_only_its_owned_process_group(self):
        with tempfile.TemporaryDirectory() as temporary, redirect_stdout(io.StringIO()):
            prefix = Path(temporary)/'expired'
            guard.run([sys.executable, '-c', 'import time; time.sleep(3)'], prefix, 1)
            result = json.loads(prefix.with_suffix('.json').read_text())
        self.assertEqual(result['stop_reason'], '1-second deadline')
        self.assertLess(result['exitcode'], 0)

    def test_observer_sigterm_cleans_its_worker_before_emitting_receipt(self):
        import os
        import subprocess
        import time
        with tempfile.TemporaryDirectory() as temporary:
            prefix, pidfile = Path(temporary)/'stop', Path(temporary)/'worker.pid'
            code = 'import os,time; from pathlib import Path; Path('+repr(str(pidfile))+').write_text(str(os.getpid())); time.sleep(30)'
            observer = subprocess.Popen([sys.executable, '-m', 'benchmarks.litert_guard',
                '--prefix', str(prefix), '--', sys.executable, '-c', code],
                cwd=Path(__file__).resolve().parents[1], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic()+5
                while not pidfile.exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertTrue(pidfile.exists())
            finally:
                if observer.poll() is None:
                    observer.terminate()
                observer.wait(timeout=10)
            result = json.loads(prefix.with_suffix('.json').read_text())
            self.assertLess(result['exitcode'], 0)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(pidfile.read_text()), 0)

    def test_worker_exit_also_cleans_a_remaining_owned_inference_child(self):
        import subprocess
        with tempfile.TemporaryDirectory() as temporary, redirect_stdout(io.StringIO()):
            prefix, pidfile = Path(temporary)/'orphan', Path(temporary)/'child.pid'
            child_code = 'import os,time; from pathlib import Path; Path('+repr(str(pidfile))+').write_text(str(os.getpid())); time.sleep(30)'
            parent_code = 'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",'+repr(child_code)+']); time.sleep(.3)'
            guard.run([sys.executable, '-c', parent_code], prefix)
            self.assertTrue(pidfile.exists())
            pid = int(pidfile.read_text())
            if guard.psutil.pid_exists(pid):
                self.assertEqual(guard.psutil.Process(pid).status(), guard.psutil.STATUS_ZOMBIE)

    def test_permission_error_only_confirms_cleanup_after_proving_group_empty(self):
        from unittest.mock import MagicMock, patch
        process = MagicMock(); process.pid = 123; process.poll.return_value = 0
        for listing, expected in (('999 456 S\n', True), ('999 123 R\n', False)):
            with (patch.object(guard.os, 'killpg', side_effect=PermissionError('denied')),
                  patch.object(guard.subprocess, 'check_output', return_value=listing)):
                confirmed, error = guard.cleanup_group(process)
            self.assertIs(confirmed, expected)
            self.assertEqual(error, 'PermissionError')

    def test_swap_stop_survives_post_exit_permission_error_with_full_receipt(self):
        import signal
        from types import SimpleNamespace
        from unittest.mock import patch
        original = guard.os.killpg
        def terminate(group, signum):
            if signum == signal.SIGKILL:
                raise PermissionError('post-exit group denied')
            return original(group, signum)
        samples = iter([0, 257*1024**2])
        def swap():
            return SimpleNamespace(used=next(samples, 257*1024**2))
        with tempfile.TemporaryDirectory() as temporary, redirect_stdout(io.StringIO()), \
             patch.object(guard.os, 'killpg', side_effect=terminate), \
             patch.object(guard.psutil, 'swap_memory', side_effect=swap):
            prefix = Path(temporary)/'memory-stop'
            guard.run([sys.executable, '-c', 'import time; time.sleep(3)'], prefix)
            result = json.loads(prefix.with_suffix('.json').read_text())
        self.assertEqual(result['stop_reason'], 'host swap grew by more than 256 MiB')
        self.assertTrue(result['cleanup_confirmed'])
        self.assertEqual(result['cleanup_error'], 'PermissionError')
        self.assertLess(result['exitcode'], 0)


if __name__ == '__main__':
    unittest.main()
