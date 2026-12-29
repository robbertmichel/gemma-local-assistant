"""Synthetic PTY checks; no administrator process or real password."""

import os
import select
import subprocess
import termios
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from benchmarks import terminal_auth as auth


class TerminalAuthTest(TestCase):
    def test_password_input_is_not_echoed_and_original_flags_are_restored(self):
        for initially_echoing in (False,True):
            for failure in (None,KeyboardInterrupt(),subprocess.TimeoutExpired('sudo',180)):
                with self.subTest(echo=initially_echoing,failure=type(failure).__name__):
                    master,slave=os.openpty()
                    try:
                        original=termios.tcgetattr(slave)
                        if initially_echoing:original[3] |= termios.ECHO|termios.ECHONL
                        else:original[3] &= ~(termios.ECHO|termios.ECHONL)
                        termios.tcsetattr(slave,termios.TCSADRAIN,original)
                        def child(*args,**kwargs):
                            self.assertFalse(termios.tcgetattr(slave)[3] & (termios.ECHO|termios.ECHONL))
                            os.write(master,b'synthetic-input\n')
                            self.assertEqual(os.read(slave,100),b'synthetic-input\n')
                            self.assertFalse(select.select([master],[],[],.02)[0])
                            if failure is not None:raise failure
                        with patch.object(auth.sys,'stdin',SimpleNamespace(fileno=lambda:slave)), \
                             patch.object(auth.subprocess,'run',side_effect=child) as run:
                            if failure is None:auth.authenticate()
                            else:
                                with self.assertRaises(type(failure)):auth.authenticate()
                            run.assert_called_once_with(['/usr/bin/sudo','-v'],check=True,timeout=180)
                        self.assertEqual(termios.tcgetattr(slave),original)
                    finally:
                        os.close(master);os.close(slave)

    def test_nonterminal_input_is_rejected_without_authentication(self):
        read,write=os.pipe()
        try:
            with patch.object(auth.sys,'stdin',SimpleNamespace(fileno=lambda:read)), \
                 patch.object(auth.subprocess,'run') as run:
                with self.assertRaises(ValueError):auth.authenticate()
                run.assert_not_called()
        finally:
            os.close(read);os.close(write)
