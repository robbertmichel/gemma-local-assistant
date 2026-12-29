"""Verify complete model bytes without filling Darwin's data cache first."""

import hashlib
from pathlib import Path
import sys


def model_sha256(path: Path) -> str:
    with Path(path).open('rb',buffering=0) as stream:
        if sys.platform == 'darwin':
            import fcntl
            # Installed Darwin sys/fcntl.h: per-descriptor read hints only.
            fcntl.fcntl(stream.fileno(),48,1)  # F_NOCACHE
            fcntl.fcntl(stream.fileno(),45,0)  # F_RDAHEAD
        return hashlib.file_digest(stream,'sha256').hexdigest()
