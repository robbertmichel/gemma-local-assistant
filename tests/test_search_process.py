"""Search transport owns its browser profile across errors and timeouts."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

from browser_agent import search_process as search


class SearchProcessTest(unittest.TestCase):
    def row(self,**changes):
        return {'title':'Fraction documentation','url':'https://docs.python.org/3/library/fractions.html','provider':'Google'} | changes

    def call(self,body,*,exitcode=0,blocked=None):
        with (patch('browser_agent.ownership._browser_groups',return_value=set()),
              patch.object(search,'run_agent',return_value=subprocess.CompletedProcess([],exitcode,body,'')) as run):
            value=search.google(Path('/python'),Path('/project'),'--literal query','WEB',blocked or set())
            profile=Path(run.call_args.kwargs['env']['GEMMA_BROWSER_PROFILE'])
            self.assertFalse(profile.exists())
            self.assertEqual(run.call_args.args[0][-3:],['--','--literal query','WEB'])
            self.assertEqual(run.call_args.kwargs['timeout'],15)
            return value

    def test_success_and_blocklist(self):
        self.assertEqual(self.call(json.dumps([self.row()])),[self.row()])
        self.assertEqual(self.call(json.dumps([self.row()]),blocked={'python.org'}),[])

    def test_bad_output_has_no_partial_acceptance(self):
        values=[None,True,{},1,[None],[self.row(title=False)],[self.row(url='file:///tmp/x')],
                [self.row(url='https://[broken/')],[self.row(provider='unknown')],
                [self.row(extra=True)],[self.row(title='')],[self.row()]*11]
        for value in values:
            with self.subTest(value=str(value)[:100]):self.assertEqual(self.call(json.dumps(value)),[])
        self.assertEqual(self.call('not json'),[])
        self.assertEqual(self.call('[{"title":"a","title":"b","url":"https://example.com","provider":"Google"}]'),[])

    def test_nonzero_exit_is_not_a_success(self):
        self.assertEqual(self.call(json.dumps([self.row()]),exitcode=1),[])

    def test_timeout_removes_owned_profile(self):
        profile=None
        def fail(*args,**kwargs):
            nonlocal profile
            profile=Path(kwargs['env']['GEMMA_BROWSER_PROFILE']);self.assertTrue(profile.is_dir())
            raise subprocess.TimeoutExpired(args[0],15)
        with (patch('browser_agent.ownership._browser_groups',return_value=set()),
              patch.object(search,'run_agent',side_effect=fail)):
            self.assertEqual(search.google(Path('/python'),Path('/project'),'query','WEB',set()),[])
        self.assertFalse(profile.exists())

    def test_uncertain_cleanup_propagates_and_preserves_profile(self):
        with (patch('browser_agent.ownership.close_profile',side_effect=OSError('inspection failed')) as close,
              patch.object(search,'run_agent',return_value=subprocess.CompletedProcess([],0,'[]',''))):
            try:
                with self.assertRaisesRegex(RuntimeError,'cleanup'):
                    search.google(Path('/python'),Path('/project'),'query','WEB',set())
                self.assertTrue(close.call_args.args[0].exists())
            finally:
                if close.called:shutil.rmtree(close.call_args.args[0])

    def test_invalid_queries_never_launch(self):
        with patch.object(search,'browser_environment') as owned:
            for query,kind in [(None,'WEB'),(False,'WEB'),(' ','WEB'),('query',None),('query',True),('query','OTHER')]:
                self.assertEqual(search.google(Path('/python'),Path('/project'),query,kind,set()),[])
            owned.assert_not_called()
