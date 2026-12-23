"""Own one browser-agent process and allow its async cleanup on Stop."""

import os
import signal
import subprocess
import time


def check_cancelled(cancelled):
    if cancelled is not None and cancelled.is_set():
        raise InterruptedError("Browser cancelled")


def _close(process):
    # asyncio.run handles SIGINT by cancelling the main task. Its finally
    # blocks close Stagehand's separately owned Chrome session/profile.
    # Never signal a pre-existing browser or use a process-name kill.
    for sig, grace in ((signal.SIGINT, 10), (signal.SIGTERM, 2), (signal.SIGKILL, 2)):
        if process.poll() is None:
            try:
                # Keep the SDK worker alive while Python runs its finally
                # blocks; interrupting the whole group breaks its close RPC.
                if sig == signal.SIGINT:
                    os.kill(process.pid, sig)
                else:
                    os.killpg(process.pid, sig)
            except ProcessLookupError:
                pass
        try:
            process.communicate(timeout=grace)
            return
        except subprocess.TimeoutExpired:
            continue
    raise RuntimeError("Browser worker did not close within the cleanup limit")


def run_agent(command, *, cwd, env, cancelled=None, timeout=300):
    check_cancelled(cancelled)
    deadline = time.monotonic() + timeout
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        while True:
            check_cancelled(cancelled)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            try:
                stdout, stderr = process.communicate(timeout=min(0.1, remaining))
            except subprocess.TimeoutExpired:
                continue
            check_cancelled(cancelled)
            return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    except BaseException:
        _close(process)
        raise
