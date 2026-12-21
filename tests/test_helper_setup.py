"""Saved host/self facts should avoid unnecessary installer questions."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import helper_setup as setup


class HostSelectionTest(unittest.TestCase):
    def setUp(self):
        self.fields={'ssh_host':'','ssh_project':'','client_id':'','client_address':''}
        self.peers=[{'id':'host','address':'owner@host.invalid','project':'/host/project','label':'Known host'}]
        for target,value in (('setting',lambda _,key:self.fields[key]),('directory',lambda:self.peers)):
            patcher=patch.object(setup,target,side_effect=value);patcher.start();self.addCleanup(patcher.stop)

    def args(self,**values):
        result=dict(local=False,ssh_host=None,remote_root=None,client_address=None,choose_host=False)
        result.update(values);return SimpleNamespace(**result)

    def test_saved_host_and_self_are_reused_without_questions(self):
        self.fields.update(ssh_host='owner@host.invalid',ssh_project='/host/project',
                           client_id='self',client_address='owner@self.invalid')
        self.peers += [{'id':'self','address':'owner@self.invalid','project':'/self','label':'Self'},
                       {'id':'alias','address':'owner@self.invalid','project':'/self','label':'Alias'}]
        self.assertEqual(len(setup.known_hosts()),1)
        args=self.args()
        with patch('builtins.input',side_effect=AssertionError('Unexpected repeated question')):
            self.assertTrue(setup.choose_connection(args,interactive=True))
        self.assertEqual((args.ssh_host,args.remote_root,args.client_address),
                         ('owner@host.invalid','/host/project','owner@self.invalid'))

    def test_new_client_selects_known_host_and_detects_self_without_prompting(self):
        args=self.args()
        with patch('builtins.input',side_effect=['y','2']) as prompt, \
             patch.object(setup.getpass,'getuser',return_value='owner'), \
             patch.object(setup.socket,'getfqdn',return_value='client.invalid'):
            self.assertTrue(setup.choose_connection(args,interactive=True))
        self.assertEqual(prompt.call_count,2)
        self.assertEqual((args.ssh_host,args.remote_root),('owner@host.invalid','/host/project'))
        self.assertEqual(args.client_address,'owner@client.invalid')

    def test_unknown_choice_does_not_silently_select_local(self):
        self.fields.update(client_id='self',client_address='owner@self.invalid')
        args=self.args(choose_host=True)
        with patch('builtins.input',side_effect=['','banana','2']):
            self.assertTrue(setup.choose_connection(args,interactive=True))
        self.assertFalse(args.local)
        self.assertEqual(args.ssh_host,'owner@host.invalid')

    def test_explicit_override_reuses_known_root_in_unattended_setup(self):
        args=self.args(ssh_host='owner@host.invalid',client_address='owner@override.invalid')
        with patch('builtins.input',side_effect=AssertionError('No unattended prompts')):
            self.assertTrue(setup.choose_connection(args,interactive=False))
        self.assertEqual(args.remote_root,'/host/project')
        self.assertEqual(args.client_address,'owner@override.invalid')
        with self.assertRaisesRegex(ValueError,'remote-root'):
            setup.choose_connection(self.args(ssh_host='owner@unknown.invalid'),interactive=False)

    def test_explicit_new_host_asks_only_missing_connection_facts(self):
        self.fields.update(client_id='self',client_address='owner@self.invalid')
        args=self.args(choose_host=True)
        with patch('builtins.input',side_effect=['3','owner@new.invalid','/new/project']) as prompt:
            self.assertTrue(setup.choose_connection(args,interactive=True))
        self.assertEqual(prompt.call_count,3)
        self.assertEqual((args.ssh_host,args.remote_root),('owner@new.invalid','/new/project'))
        self.assertEqual(args.client_address,'owner@self.invalid')

    def test_explicit_host_choice_needs_no_second_opt_in_and_keeps_path_override(self):
        args=self.args(choose_host=True,remote_root='/override',client_address='owner@client.invalid')
        with patch('builtins.input',side_effect=['2']) as prompt:
            self.assertTrue(setup.choose_connection(args,interactive=True))
        self.assertEqual(prompt.call_count,1)
        self.assertEqual(args.remote_root,'/override')
        self.assertEqual(args.ssh_host,'owner@host.invalid')
