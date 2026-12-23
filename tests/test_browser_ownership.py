"""Fresh browser ownership must not expand to unrelated Chrome sessions."""

import os
from pathlib import Path
import signal
import tempfile
import unittest
from unittest.mock import patch

from browser_agent.ownership import _browser_groups, browser_environment, close_profile


class BrowserOwnershipTests(unittest.TestCase):
    def test_exact_profile_and_main_executable_match(self):
        profile = Path('/tmp/test profile')
        command = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
        lines = [f'200 200 {command} --user-data-dir={profile} --headless',
                 f'201 201 {command} --user-data-dir={profile}-other --headless',
                 f'202 202 python --user-data-dir={profile}',
                 f'203 200 {command} Helper --user-data-dir={profile}',
                 f'204 204 {command} --user-data-dir=/tmp/unrelated']
        with patch('browser_agent.ownership.subprocess.check_output', return_value='\n'.join(lines)):
            self.assertEqual(_browser_groups(profile), {200})

    def test_nonisolated_browser_is_not_signalled(self):
        command = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
        with (patch('browser_agent.ownership.subprocess.check_output',
                    return_value=f'200 {os.getpgrp()} {command} --user-data-dir=/tmp/test'),
              patch('browser_agent.ownership.os.killpg') as kill):
            with self.assertRaises(RuntimeError):
                close_profile(Path('/tmp/test'))
            kill.assert_not_called()

    def test_context_owns_private_profile_and_preserves_input_environment(self):
        environment = {'KEEP': 'value'}
        with patch('browser_agent.ownership._browser_groups', return_value=set()):
            with self.assertRaises(InterruptedError):
                with browser_environment(environment) as owned:
                    profile = Path(owned['GEMMA_BROWSER_PROFILE'])
                    self.assertEqual(profile.stat().st_mode & 0o777, 0o700)
                    (profile / 'test').write_text('owned')
                    self.assertEqual(owned['KEEP'], 'value')
                    raise InterruptedError('Stop')
            self.assertFalse(profile.exists())
        self.assertEqual(environment, {'KEEP': 'value'})

    def test_cleanup_signals_only_exact_owned_group(self):
        with tempfile.TemporaryDirectory() as name:
            profile = Path(name) / 'owned'
            profile.mkdir()
            with (patch('browser_agent.ownership._browser_groups', side_effect=[{200}, set(), set(), set()]),
                  patch('browser_agent.ownership.os.killpg') as kill):
                close_profile(profile)
            kill.assert_called_once_with(200, signal.SIGTERM)
            self.assertFalse(profile.exists())

    def test_failed_termination_keeps_profile_for_recovery(self):
        with tempfile.TemporaryDirectory() as name:
            profile = Path(name) / 'owned'
            profile.mkdir()
            (profile / 'recovery').write_text('preserve')
            with (patch('browser_agent.ownership._browser_groups', return_value={200}),
                  patch('browser_agent.ownership.os.killpg') as kill,
                  patch('browser_agent.ownership.time.monotonic', side_effect=[0, 4, 5, 8])):
                with self.assertRaisesRegex(RuntimeError, 'profile is retained'):
                    close_profile(profile)
            self.assertEqual([call.args for call in kill.call_args_list],
                             [(200, signal.SIGTERM), (200, signal.SIGKILL)])
            self.assertEqual((profile / 'recovery').read_text(), 'preserve')
