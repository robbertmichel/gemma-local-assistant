"""Reference-labelled browser roles keep renderer churn out of the main-PID oracle."""

import unittest
from benchmarks.browser_identity import missing, parse_snapshot


class BrowserIdentityTest(unittest.TestCase):
    def line(self,pid,executable,state='S',started='Mon Dec 21 20:30:14 2026'):
        return f'{pid} {state} {started} {executable}'

    def test_only_live_exact_main_executables_are_baselines(self):
        chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
        chromium='/Applications/Chromium.app/Contents/MacOS/Chromium'
        helper='/Applications/Google Chrome.app/Contents/Frameworks/Helpers/Google Chrome Helper.app/Contents/MacOS/Google Chrome Helper'
        values=[self.line(1,chrome),self.line(2,chromium),self.line(3,helper),
                self.line(4,chrome,'Z'),self.line(5,'/usr/bin/python')]
        self.assertEqual(set(parse_snapshot('\n'.join(values))),{'1','2'})

    def test_spaces_and_helper_suffixes_are_unambiguous(self):
        main='/Applications/Test Apps/Google Chrome.app/Contents/MacOS/Google Chrome'
        rows=parse_snapshot(self.line(10,main)+'\n'+self.line(11,main+' Helper (Renderer)'))
        self.assertEqual(rows,{'10':{'started':'Mon Dec 21 20:30:14 2026','executable':main}})

    def test_pid_reuse_disappearance_and_input_nonmutation(self):
        first={'1':{'started':'old','executable':'Chrome'}}
        self.assertEqual(missing(first,{}),['1'])
        self.assertEqual(missing(first,{'1':{'started':'new','executable':'Chrome'}}),['1'])
        self.assertEqual(missing(first,{'1':dict(first['1'])}),[])
        self.assertEqual(first,{'1':{'started':'old','executable':'Chrome'}})

    def test_duplicate_or_invalid_ids_are_rejected(self):
        main='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
        for pid in ('0','-1','01','not-a-pid'):
            with self.subTest(pid=pid),self.assertRaises(ValueError):parse_snapshot(self.line(pid,main))
        with self.assertRaises(ValueError):parse_snapshot(self.line(1,main)+'\n'+self.line(1,main))
        with self.assertRaises(ValueError):parse_snapshot(None)
        with self.assertRaises(ValueError):parse_snapshot('10 S '+main)
