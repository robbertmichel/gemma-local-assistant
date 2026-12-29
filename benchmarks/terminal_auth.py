"""Authenticate in the owner's Terminal without reading or echoing a password."""

import os
import subprocess
import sys
import termios


def authenticate() -> None:
    descriptor=sys.stdin.fileno()
    if not os.isatty(descriptor):
        raise ValueError('Authenticate only in your own Terminal')
    original=termios.tcgetattr(descriptor)
    hidden=list(original)
    hidden[3] &= ~(termios.ECHO|termios.ECHONL)
    try:
        termios.tcsetattr(descriptor,termios.TCSADRAIN,hidden)
        subprocess.run(['/usr/bin/sudo','-v'],check=True,timeout=180)
    finally:
        termios.tcsetattr(descriptor,termios.TCSADRAIN,original)
