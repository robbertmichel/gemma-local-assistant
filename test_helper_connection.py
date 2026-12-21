"""Portable SSH argument quoting and non-destructive Codex registration."""

from pathlib import Path
import shlex
import tempfile
import tomllib
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from configure_helper import announce, connection, register, setup


class HelperConnectionTest(unittest.TestCase):
    def test_ssh_uses_authenticated_stdio_and_quotes_remote_paths(self):
        root = '/Users/test/a project/$(do-not-run)'
        settings = connection('owner@mac.local', root)
        arguments = settings['args']
        self.assertIn('BatchMode=yes', arguments)
        self.assertIn('ForwardAgent=no', arguments)
        self.assertIn('StrictHostKeyChecking=yes', arguments)
        self.assertIn(shlex.quote(root), arguments[-1])
        self.assertEqual(arguments[-2], 'owner@mac.local')
        self.assertNotIn('-L', arguments)
        for host in ('-oProxyCommand=bad', 'user@host;command', 'host\ncommand'):
            with self.assertRaises(ValueError): connection(host, root)
        with self.assertRaises(ValueError): connection('mac.local', 'relative/path')

    def test_registration_preserves_existing_tables_and_rejects_conflict(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'config.toml'
            original = 'model = "existing"\n[mcp_servers.other]\ncommand="other"\n'
            path.write_text(original)
            settings = connection()
            register(path, settings)
            published = path.read_text()
            self.assertTrue(published.startswith(original.rstrip()))
            self.assertEqual(tomllib.loads(published)['model'], 'existing')
            register(path, settings)
            self.assertEqual(path.read_text(), published)
            with self.assertRaisesRegex(ValueError, 'differently'):
                register(path, connection('mac.local', '/remote/project'))
            self.assertEqual(path.read_text(), published)
            changed=dict(settings,args=['helper_launcher.py'])
            register(path,changed,replace_owned=True)
            updated=tomllib.loads(path.read_text())
            self.assertEqual(updated['mcp_servers']['gemma_helper'],changed)
            self.assertEqual(updated['mcp_servers']['other']['command'],'other')

    def test_optional_noninteractive_setup_skips_and_offline_host_does_not_block_install(self):
        args=SimpleNamespace(ssh_host=None,remote_root=None,client_address=None,local=False)
        with patch('configure_helper.sys.stdin.isatty',return_value=False), \
             patch('configure_helper.save') as save:
            self.assertFalse(setup(args))
            save.assert_not_called()
            args.ssh_host='owner@host.invalid';args.remote_root='/project'
            args.client_address='owner@client.invalid'
            with patch('configure_helper.setting',return_value=''), \
                 patch('configure_helper.announce',return_value=False) as announce:
                self.assertTrue(setup(args))
                self.assertEqual(save.call_args.args[0]['ssh_host'],'owner@host.invalid')
                announce.assert_called_once_with(False)

    def test_interactive_registration_allows_human_login_but_background_checks_remain_bounded(self):
        fields={'ssh_host':'owner@host.invalid','ssh_project':'/project',
                'client_id':'00000000-0000-0000-0000-000000000001','client_address':'owner@client.invalid'}
        for interactive in (True,False):
            with self.subTest(interactive=interactive), \
                 patch('configure_helper.setting',side_effect=lambda _,key:fields[key]), \
                 patch('configure_helper.subprocess.run') as run,patch('configure_helper.save') as save:
                run.return_value.returncode=0
                run.return_value.stdout='{"registered":true,"peers":[]}'
                self.assertTrue(announce(interactive))
                self.assertEqual(run.call_args.kwargs['timeout'],None if interactive else 60)
                args=run.call_args.args[0]
                self.assertIn('ConnectTimeout=10',args)
                self.assertIn('BatchMode=no' if interactive else 'BatchMode=yes',args)
                self.assertIn('StrictHostKeyChecking=ask' if interactive else 'StrictHostKeyChecking=yes',args)
                save.assert_called_once_with(peers=[])
