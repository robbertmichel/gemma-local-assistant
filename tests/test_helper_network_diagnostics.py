"""Bounded private diagnostics never alter SSH presence or contact DNS."""

import errno
import subprocess
from unittest import TestCase
from unittest.mock import patch

from helper_network_diagnostics import connection_check


class NetworkDiagnosticsTest(TestCase):
    arguments=['-T','-o','BatchMode=yes','owner@peer.invalid','remote command']

    def test_numeric_ipv4_and_ipv6_connections_are_bounded_and_closed(self):
        for host,version in (('192.0.2.10',4),('2001:db8::1',6)):
            with self.subTest(version=version), \
                 patch('helper_network_diagnostics.subprocess.run') as run, \
                 patch('helper_network_diagnostics.socket.socket') as factory:
                run.return_value=subprocess.CompletedProcess([],0,f'hostname {host}\nport 22\n','')
                before=list(self.arguments)
                value=connection_check('/usr/bin/ssh',self.arguments)
                stream=factory.return_value.__enter__.return_value
                self.assertTrue(value['connected']);self.assertEqual(value['family'],version)
                self.assertEqual(len(value['target_sha256']),64)
                self.assertNotIn(host,str(value));self.assertNotIn('owner',str(value))
                stream.settimeout.assert_called_once_with(.5)
                stream.connect.assert_called_once_with((host,22))
                factory.return_value.__exit__.assert_called_once()
                run.assert_called_once_with(['/usr/bin/ssh','-G',*self.arguments[:-1]],
                    capture_output=True,text=True,timeout=2)
                self.assertEqual(self.arguments,before)

    def test_socket_error_keeps_errno_without_private_error_text(self):
        with patch('helper_network_diagnostics.subprocess.run') as run, \
             patch('helper_network_diagnostics.socket.socket') as factory:
            run.return_value=subprocess.CompletedProcess([],0,'hostname 192.0.2.10\nport 22\n','')
            factory.return_value.__enter__.return_value.connect.side_effect=OSError(errno.EHOSTUNREACH,'private target')
            value=connection_check('ssh',self.arguments)
            self.assertFalse(value['connected']);self.assertEqual(value['errno'],errno.EHOSTUNREACH)
            self.assertNotIn('private target',str(value))
            factory.return_value.__exit__.assert_called_once()

    def test_bad_config_and_failed_resolution_skip_all_socket_operations(self):
        values=['','hostname peer.invalid\nport 22\n','hostname 192.0.2.10\n',
            'hostname 192.0.2.10\nport 0\n','hostname 192.0.2.10\nport 65536\n',
            'hostname 192.0.2.10\nport nope\n','hostname 192.0.2.10\nport 22\nport 23\n',
            'hostname 192.0.2.10\nhostname 192.0.2.11\nport 22\n','x'*65537]
        for stdout in values:
            with self.subTest(stdout_length=len(stdout)), \
                 patch('helper_network_diagnostics.subprocess.run',return_value=subprocess.CompletedProcess([],0,stdout,'')), \
                 patch('helper_network_diagnostics.socket.socket') as factory:
                self.assertNotEqual(connection_check('ssh',self.arguments)['status'],'tcp_checked')
                factory.assert_not_called()

    def test_hostname_resolution_is_bounded_and_checks_one_address_per_family(self):
        replies=[subprocess.CompletedProcess([],0,'hostname peer.invalid\nport 22\n',''),
            subprocess.CompletedProcess([],0,'["2001:db8::1","2001:db8::2","192.0.2.10","192.0.2.11"]','')]
        with patch('helper_network_diagnostics.subprocess.run',side_effect=replies) as run, \
             patch('helper_network_diagnostics.socket.socket') as factory:
            stream=factory.return_value.__enter__.return_value
            stream.connect.side_effect=[OSError(errno.EHOSTUNREACH,'private'),None]
            value=connection_check('ssh',self.arguments)
            self.assertTrue(value['connected'])
            self.assertEqual([r['family'] for r in value['checks']],[6,4])
            self.assertEqual(factory.call_count,2)
            self.assertEqual(stream.connect.call_args_list[0].args,(('2001:db8::1',22),))
            self.assertEqual(stream.connect.call_args_list[1].args,(('192.0.2.10',22),))
            self.assertEqual(run.call_args.kwargs['timeout'],1)
            self.assertNotIn('peer.invalid',str(value))

    def test_address_family_and_bad_resolution_results_never_fall_back_unbounded(self):
        for output in ('null','true','{}','[]','[1]','["invalid"]','x'*16385):
            with self.subTest(output_length=len(output)), \
                 patch('helper_network_diagnostics.subprocess.run',side_effect=[
                     subprocess.CompletedProcess([],0,'hostname peer.invalid\nport 22\n',''),
                     subprocess.CompletedProcess([],0,output,'')]), \
                 patch('helper_network_diagnostics.socket.socket') as factory:
                self.assertEqual(connection_check('ssh',self.arguments)['status'],'target_unavailable')
                factory.assert_not_called()
        with patch('helper_network_diagnostics.subprocess.run',side_effect=[
                subprocess.CompletedProcess([],0,'hostname peer.invalid\nport 22\naddressfamily inet\n',''),
                subprocess.CompletedProcess([],0,'["2001:db8::1","192.0.2.10"]','')]), \
             patch('helper_network_diagnostics.socket.socket') as factory:
            self.assertEqual(connection_check('ssh',self.arguments)['family'],4)
            factory.assert_called_once()

    def test_resolver_timeout_does_not_open_a_socket(self):
        with patch('helper_network_diagnostics.subprocess.run',side_effect=[
                subprocess.CompletedProcess([],0,'hostname peer.invalid\nport 22\n',''),
                subprocess.TimeoutExpired('resolver',1)]), \
             patch('helper_network_diagnostics.socket.socket') as factory:
            value=connection_check('ssh',self.arguments)
            self.assertEqual(value['status'],'diagnostic_unavailable')
            factory.assert_not_called()

    def test_configuration_transport_failures_are_reported_without_socket(self):
        for failure in (OSError('private'),subprocess.TimeoutExpired('ssh',2)):
            with self.subTest(failure=type(failure).__name__), \
                 patch('helper_network_diagnostics.subprocess.run',side_effect=failure), \
                 patch('helper_network_diagnostics.socket.socket') as factory:
                self.assertEqual(connection_check('ssh',self.arguments)['status'],'diagnostic_unavailable')
                factory.assert_not_called()
