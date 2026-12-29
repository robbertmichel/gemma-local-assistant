"""Manual app-context diagnostics stay private and never change availability."""

import subprocess
from unittest import TestCase
from unittest.mock import patch

import helper_presence as presence


class PresenceNetworkTest(TestCase):
    peer={'id':'saved','label':'Saved','address':'owner@peer.invalid','project':'/project'}
    config={'command':'ssh','args':['-T','owner@peer.invalid','remote -m web.gemma_helper_mcp_server']}

    def test_only_opted_in_network_failures_run_comparison(self):
        for enabled in (False,True):
            for stderr in ('ssh: connect to host peer.invalid port 22: No route to host',
                           'Permission denied (publickey).'):
                with self.subTest(enabled=enabled,stderr=stderr), \
                     patch.object(presence,'connection',return_value=self.config), \
                     patch.object(presence.subprocess,'run',return_value=subprocess.CompletedProcess([],255,'',stderr)), \
                     patch('helper_network_diagnostics.connection_check',return_value={'connected':True}) as check:
                    diagnostics={}
                    value=presence.probe(self.peer,diagnostics=diagnostics,tcp_diagnostic=enabled)
                    should_run=enabled and 'No route' in stderr
                    self.assertEqual(check.call_count,int(should_run))
                    self.assertFalse(value['available']);self.assertFalse(value['ready'])
                    self.assertEqual(value['status'],'network_unreachable' if 'No route' in stderr else 'ssh_auth')
                    self.assertNotIn('tcp_comparison',value)
                    self.assertEqual('tcp_comparison' in diagnostics['saved'],should_run)

    def test_no_diagnostic_sink_means_no_extra_connection(self):
        with patch.object(presence,'connection',return_value=self.config), \
             patch.object(presence.subprocess,'run',return_value=subprocess.CompletedProcess([],255,'','No route to host')), \
             patch('helper_network_diagnostics.connection_check') as check:
            presence.probe(self.peer,tcp_diagnostic=True)
            check.assert_not_called()

    def test_force_flag_is_passed_to_background_refresh_without_blocking_ui(self):
        for force in (False,True):
            with self.subTest(force=force), \
                 patch.object(presence,'saved_servers',return_value=[]), \
                 patch.object(presence,'_running',False), \
                 patch.object(presence,'_updated',0), \
                 patch.object(presence.time,'monotonic',return_value=100), \
                 patch.object(presence.threading,'Thread') as thread:
                value=presence.snapshot(force=force)
                self.assertTrue(value['checking'])
                self.assertEqual(thread.call_args.kwargs['args'],(force,))
                thread.return_value.start.assert_called_once()
