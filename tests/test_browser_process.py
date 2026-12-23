"""Exercise real owned subprocess Stop/timeout without a browser or model."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
import unittest
from unittest.mock import patch

from browser_agent.process import run_agent


class BrowserProcessTests(unittest.TestCase):
    def test_pre_cancel_does_not_launch(self):
        stop = Event()
        stop.set()
        with patch("browser_agent.process.subprocess.Popen") as launch:
            with self.assertRaises(InterruptedError):
                run_agent([sys.executable], cwd=Path.cwd(), env=os.environ.copy(), cancelled=stop)
        launch.assert_not_called()

    def test_success_and_failure_preserve_protocol_output(self):
        for code in (0, 7):
            result = run_agent([sys.executable, "-c",
                                f"import sys; print('answer'); print('detail',file=sys.stderr); sys.exit({code})"],
                               cwd=Path.cwd(), env=os.environ.copy())
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (code, "answer\n", "detail\n"))

    def test_stop_and_timeout_run_cleanup_and_leave_unrelated_process_alone(self):
        for timeout in (False, True):
            with self.subTest(timeout=timeout), tempfile.TemporaryDirectory() as name:
                folder = Path(name)
                stop = Event()
                code = ("import os,time,subprocess,sys; from pathlib import Path; "
                        f"p=Path({name!r}); "
                        "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(20)']); "
                        "p.joinpath('child').write_text(str(child.pid)); "
                        "p.joinpath('ready').write_text(str(os.getpid()))\n"
                        "try:\n while True: time.sleep(.05)\n"
                        "finally:\n"
                        " alive=child.poll() is None\n"
                        " child.terminate(); child.wait()\n"
                        " p.joinpath('closed').write_text('yes' if alive else 'child interrupted too early')")
                sibling = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
                def cancel():
                    deadline = time.monotonic() + 3
                    while not (folder / "ready").exists() and time.monotonic() < deadline:
                        time.sleep(.01)
                    if not timeout:
                        stop.set()
                watcher = Thread(target=cancel)
                watcher.start()
                try:
                    with self.assertRaises(subprocess.TimeoutExpired if timeout else InterruptedError):
                        run_agent([sys.executable, "-c", code], cwd=folder, env=os.environ.copy(),
                                  cancelled=stop, timeout=1 if timeout else 5)
                    self.assertEqual((folder / "closed").read_text(), "yes")
                    pid = int((folder / "ready").read_text())
                    with self.assertRaises(ProcessLookupError):
                        os.kill(pid, 0)
                    with self.assertRaises(ProcessLookupError):
                        os.kill(int((folder / "child").read_text()), 0)
                    self.assertIsNone(sibling.poll())
                finally:
                    watcher.join(timeout=4)
                    sibling.terminate()
                    sibling.wait(timeout=3)
