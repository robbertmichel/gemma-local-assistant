"""Bounded source-copy recovery; no real connection, enrolment or installer."""

import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from bootstrap_install import launch
from bootstrap_install.commands import TransferError


class BootstrapRetryTest(unittest.TestCase):
    def invoke(self,answers,transfer):
        iterator=iter(answers);messages=[]
        def ask(_):
            try:return next(iterator)
            except StopIteration:raise EOFError
        with tempfile.TemporaryDirectory() as temporary:
            home=Path(temporary)/'home'
            with patch.object(launch,'verify',return_value={'host':'host.invalid',
                    'commit':'a'*40,'fingerprint':'synthetic'}), \
                    patch.object(launch,'installation',return_value={'profile':'small'}), \
                    patch.object(launch,'fetch',side_effect=transfer) as fetch:
                result=launch.run(Path(temporary)/'source.app',ask=ask,tell=messages.append,
                                  facts={},home=home)
            self.assertFalse(home.exists(),'Mocked transfer must not create real state')
        return result,fetch,messages

    def test_explicit_retry_reuses_same_pinned_source_destination_and_state(self):
        expected={'stage':'source-ready','installer_started':False}
        result,fetch,messages=self.invoke(['','COPY','RETRY'],[TransferError('offline'),expected])
        self.assertEqual(result,expected);self.assertEqual(fetch.call_count,2)
        self.assertEqual(fetch.call_args_list[0],fetch.call_args_list[1])
        self.assertTrue(fetch.call_args.kwargs['approved'])
        self.assertTrue(any('fingerprint' in text for text in messages))

    def test_stop_eof_and_nonexact_retry_preserve_pending_state(self):
        for answer in ([],[''],['retry'],['yes']):
            with self.subTest(answer=answer):
                result,fetch,_=self.invoke(['','COPY',*answer],TransferError('offline'))
                self.assertEqual(result,dict(stage='retry-pending',attempts=1,
                                            installer_started=False,keys_enrolled=False))
                self.assertEqual(fetch.call_count,1)

    def test_three_attempt_limit_has_no_automatic_fourth_copy(self):
        result,fetch,messages=self.invoke(['','COPY','RETRY','RETRY','RETRY'],TransferError('offline'))
        self.assertEqual(fetch.call_count,3);self.assertEqual(result['attempts'],3)
        self.assertEqual(result['stage'],'retry-pending')
        self.assertTrue(any('Setup paused' in text for text in messages))

    def test_timeout_can_resume_with_same_receipt(self):
        result,fetch,_=self.invoke(['','COPY','RETRY'],[
            subprocess.TimeoutExpired(['git'],1),{'stage':'source-ready'}])
        self.assertEqual(result['stage'],'source-ready');self.assertEqual(fetch.call_count,2)

    def test_success_on_final_attempt_never_falls_through_to_paused_state(self):
        result,fetch,messages=self.invoke(['','COPY','RETRY','RETRY'],[
            TransferError('offline'),TransferError('still offline'),{'stage':'source-ready'}])
        self.assertEqual(fetch.call_count,3);self.assertEqual(result['stage'],'source-ready')
        self.assertFalse(any('Setup paused' in text for text in messages))

    def test_ownership_configuration_and_programming_errors_are_not_retried(self):
        for error in (ValueError('owner changed'),RuntimeError('unexpected invariant'),
                      FileNotFoundError('missing git'),KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__),self.assertRaises(type(error)):
                self.invoke(['','COPY'],error)

    def test_paused_setup_is_not_reported_as_success_exit(self):
        for stage,expected in [('source-ready',0),('declined',0),('retry-pending',1),('unknown',1)]:
            with self.subTest(stage=stage),patch.object(launch,'run',return_value={'stage':stage}):
                self.assertEqual(launch.main(),expected)
