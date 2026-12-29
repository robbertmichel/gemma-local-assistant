"""Keep a fresh browser profile owned by the bridge even if its agent dies."""

from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time


def _browser_groups(profile):
    # Chrome has its own process group. Match the exact, newly created profile
    # as well as the browser executable; never kill browsers by name alone.
    output = subprocess.check_output(
        ["/bin/ps", "-axo", "pid=,pgid=,command="], text=True, timeout=3)
    flag = re.compile(r"(?:^|\s)--user-data-dir=" + re.escape(str(profile)) + r"(?:\s|$)")
    groups = set()
    for line in output.splitlines():
        fields = line.strip().split(None, 2)
        if len(fields) != 3:
            continue
        pid, group, command = fields
        if (flag.search(command) and
                re.search(r"/Contents/MacOS/(?:Google Chrome|Chromium)(?= --|$)", command)):
            if pid != group or int(group) == os.getpgrp():
                raise RuntimeError("Owned Chrome does not have an isolated process group")
            groups.add(int(group))
    return groups


def close_profile(profile):
    for sig, grace in ((signal.SIGTERM, 3), (signal.SIGKILL, 2)):
        groups = _browser_groups(profile)
        if not groups:
            break
        for group in groups:
            try:
                os.killpg(group, sig)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + grace
        while time.monotonic() < deadline:
            if not _browser_groups(profile):
                break
            time.sleep(.05)
    if _browser_groups(profile):
        raise RuntimeError("Owned Chrome did not exit; its profile is retained")
    if profile.exists():
        shutil.rmtree(profile)


@contextmanager
def browser_environment(environment):
    profile = Path(tempfile.mkdtemp(prefix="gemma-browser-"))
    owned = dict(environment, GEMMA_BROWSER_PROFILE=str(profile))
    try:
        yield owned
    finally:
        try:
            close_profile(profile)
        except (OSError, subprocess.SubprocessError) as error:
            raise RuntimeError("Owned browser cleanup is unconfirmed; its profile is retained") from error
