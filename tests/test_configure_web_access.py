"""Private password verification must never rewrite credentials or disclose them."""

import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import configure_web_access as setup
from gemma_config import load


class VerifyPasswordTest(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path=Path(self.directory.name)/'gemma.ini'
        self.password='synthetic local browser passphrase'
        setup.set_password(self.path,self.password)
        self.original=self.path.read_bytes()
        self.environment=patch.dict(os.environ,{'GEMMA_CONFIG':str(self.path)})
        self.environment.start();self.addCleanup(self.environment.stop)
        self.addCleanup(load.cache_clear)

    def run_verify(self,password):
        output=io.StringIO()
        with patch('sys.argv',['configure_web_access.py','--verify']), \
             patch('sys.stdin.isatty',return_value=True), \
             patch('configure_web_access.getpass.getpass',return_value=password), \
             contextlib.redirect_stdout(output):
            try:setup.main();code=0
            except SystemExit as error:code=error.code
        self.assertEqual(self.path.read_bytes(),self.original)
        self.assertNotIn(password,output.getvalue())
        return code,output.getvalue()

    def test_correct_password_matches_without_rewriting_credentials(self):
        code,output=self.run_verify(self.password)
        self.assertEqual(code,0)
        self.assertIn('Password matches',output)

    def test_incorrect_password_returns_failure_without_resetting_credentials(self):
        code,output=self.run_verify('different synthetic passphrase')
        self.assertEqual(code,1)
        self.assertIn('does not match',output)

    def test_noninteractive_verification_never_reads_password(self):
        with patch('sys.argv',['configure_web_access.py','--verify']), \
             patch('sys.stdin.isatty',return_value=False), \
             patch('configure_web_access.getpass.getpass') as prompt, \
             contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as error:
            setup.main()
        self.assertEqual(error.exception.code,2);prompt.assert_not_called()
        self.assertEqual(self.path.read_bytes(),self.original)

    def test_unconfigured_password_reports_failure_without_creating_credentials(self):
        self.path.unlink();load.cache_clear()
        with patch('sys.argv',['configure_web_access.py','--verify']), \
             patch('sys.stdin.isatty',return_value=True), \
             patch('configure_web_access.getpass.getpass') as prompt, \
             contextlib.redirect_stdout(io.StringIO()),self.assertRaises(SystemExit) as error:
            setup.main()
        self.assertEqual(error.exception.code,1);prompt.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_installer_preserves_existing_credentials_without_prompting(self):
        with (patch('sys.argv', ['configure_web_access.py', '--install']),
              patch('configure_web_access.getpass.getpass') as prompt):
            setup.main()
        prompt.assert_not_called()
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_unattended_new_install_stays_locked_without_password_input(self):
        self.path.unlink()
        load.cache_clear()
        output = io.StringIO()
        with (patch('sys.argv', ['configure_web_access.py', '--install']),
              patch('sys.stdin.isatty', return_value=False),
              patch('configure_web_access.getpass.getpass') as prompt,
              contextlib.redirect_stdout(output)):
            setup.main()
        prompt.assert_not_called()
        self.assertFalse(self.path.exists())
        self.assertIn('Browser access stays locked', output.getvalue())

    def test_interactive_new_install_saves_only_private_credentials(self):
        self.path.unlink()
        load.cache_clear()
        output = io.StringIO()
        with (patch('sys.argv', ['configure_web_access.py', '--install']),
              patch('sys.stdin.isatty', return_value=True),
              patch('configure_web_access.getpass.getpass', return_value=self.password) as prompt,
              contextlib.redirect_stdout(output)):
            setup.main()
        self.assertEqual(prompt.call_count, 2)
        self.assertNotIn(self.password, output.getvalue())
        self.assertNotIn(self.password, self.path.read_text())
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertTrue(load(self.path)['web']['password_hash'])
