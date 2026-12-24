"""Saved SSH forwarding boundaries, bounded startup and owned-process cleanup."""

from contextlib import contextmanager
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock,patch

from benchmarks import web_tunnel as tunnel


class WebTunnelTest(unittest.TestCase):
    def test_command_is_loopback_only_and_does_not_run_a_remote_shell(self):
        args=tunnel.command('owner@host.invalid','/a project/$(literal)',8766)
        self.assertEqual(args[-3:],['-L','127.0.0.1:8766:127.0.0.1:8765','owner@host.invalid'])
        for option in ('BatchMode=yes','ForwardAgent=no','StrictHostKeyChecking=yes',
                'ControlPath=none','ForkAfterAuthentication=no','PermitLocalCommand=no','GatewayPorts=no'):
            self.assertIn(option,args)
        self.assertIn('-N',args)
        self.assertFalse(any('exec ' in value or 'cd ' in value for value in args))
        for port in (True,False,1023,65536,'8766',8766.0,None):
            with self.subTest(port=port),self.assertRaises(ValueError):
                tunnel.command('host.invalid','/project',port)
        for host,root in [('', '/project'),('-oBad','/project'),('host.invalid','relative')]:
            with self.assertRaises(ValueError):tunnel.command(host,root,8766)
        self.assertIn('127.0.0.1:65535:127.0.0.1:8765',tunnel.command('host.invalid','/project',65535))

    @contextmanager
    def process(self):
        reserve=MagicMock();reserve.getsockname.return_value=('127.0.0.1',8766)
        closed=MagicMock();closed.connect_ex.return_value=1
        contexts=[]
        for item in (reserve,closed):
            context=MagicMock();context.__enter__.return_value=item;contexts.append(context)
        process=MagicMock();process.poll.return_value=None
        with patch.object(tunnel.socket,'socket',side_effect=contexts), \
                patch.object(tunnel.subprocess,'Popen',return_value=process) as launch, \
                patch.object(tunnel,'get',return_value=(200,b'{"name":"Gemma"}',{})), \
                patch.object(tunnel.time,'sleep'):
            yield process,launch,reserve

    def test_success_and_body_failure_both_reap_only_the_owned_child(self):
        for failure in (False,True):
            with self.subTest(failure=failure),self.process() as (process,launch,reserve):
                try:
                    with tunnel.tunnel('host.invalid','/project') as port:
                        self.assertEqual(port,8766)
                        if failure:raise LookupError('test body')
                except LookupError:
                    self.assertTrue(failure)
                process.terminate.assert_called_once();process.wait.assert_called_once_with(timeout=5)
                process.kill.assert_not_called()
                self.assertTrue(launch.call_args.kwargs['start_new_session'])
                reserve.bind.assert_called_once_with(('127.0.0.1',0))

    def test_dead_ssh_and_stuck_shutdown_are_not_success(self):
        with self.process() as (process,_,_):
            process.poll.return_value=255
            with self.assertRaisesRegex(RuntimeError,'SSH tunnel failed'):
                with tunnel.tunnel('host.invalid','/project'):self.fail('Unexpected readiness')
            process.terminate.assert_not_called()
        with self.process() as (process,_,_):
            process.wait.side_effect=[subprocess.TimeoutExpired('ssh',5),0]
            with tunnel.tunnel('host.invalid','/project'):pass
            process.kill.assert_called_once()

    def test_not_ready_times_out_and_never_yields_a_port(self):
        with self.process() as (process,_,_), \
                patch.object(tunnel.time,'monotonic',side_effect=[0,0,0,16]), \
                patch.object(tunnel,'get',return_value=(200,b'[]',{})):
            with self.assertRaises(TimeoutError):
                with tunnel.tunnel('host.invalid','/project'):self.fail('Invalid health accepted')
            process.terminate.assert_called_once()

    def test_http_proxies_redirects_and_oversized_replies_are_disabled(self):
        with patch.object(tunnel,'build_opener') as build:
            response=build.return_value.open.return_value.__enter__.return_value
            response.status=200;response.headers={};response.read.return_value=b'ok'
            self.assertEqual(tunnel.get(8766,'/login')[1],b'ok')
            proxy,redirect=build.call_args.args
            self.assertEqual(proxy.proxies,{})
            self.assertIsNone(redirect.redirect_request(None,None,302,'',{},'https://foreign.invalid'))
            self.assertEqual(build.return_value.open.call_args.args[0].full_url,'http://127.0.0.1:8766/login')
            response.read.return_value=b'x'*262145
            with self.assertRaisesRegex(ValueError,'Oversized'):tunnel.get(8766,'/login')

    def test_boundary_failures_retain_attempts_and_do_not_reconnect(self):
        from urllib.error import HTTPError
        headers={'Cache-Control':'no-store','X-Frame-Options':'DENY'}
        report={}
        denied=io.BytesIO();wrong_host=io.BytesIO()
        replies=[(200,b'name="password"',headers),
                 HTTPError('synthetic',401,'denied',{},denied),
                 HTTPError('synthetic',400,'host',{},wrong_host)]*2
        with patch.object(tunnel,'tunnel',side_effect=lambda *a:__import__('contextlib').nullcontext(8766)), \
                patch.object(tunnel,'get',side_effect=replies):
            self.assertIs(tunnel.check('host.invalid','/project',report),report)
            self.assertTrue(report['disconnect_reconnect']);self.assertEqual(len(report['connections']),2)
            self.assertTrue(all(all(row.values()) for row in report['connections']))
            self.assertTrue(denied.closed);self.assertTrue(wrong_host.closed)
        with patch.object(tunnel,'tunnel',side_effect=lambda *a:__import__('contextlib').nullcontext(8766)) as connect, \
                patch.object(tunnel,'get',side_effect=[(200,b'name="password"',headers),(200,b'bad',{})]):
            with self.assertRaisesRegex(RuntimeError,'boundary'):tunnel.check('host.invalid','/project',report)
            self.assertEqual(report['status'],'failed');self.assertEqual(connect.call_count,1)
            self.assertFalse(report['connections'][0]['anonymous_api_denied'])

    def test_private_cli_preserves_existing_reports_and_redacts_errors(self):
        with tempfile.TemporaryDirectory() as temporary,patch.object(tunnel,'ROOT',Path(temporary)), \
                patch.object(tunnel,'saved_destination',return_value=('host.invalid','/project')), \
                patch.object(tunnel,'check',side_effect=RuntimeError('sensitive destination')) as check:
            path=Path(temporary)/'.native-runtime'/'result.json'
            with patch('sys.stdout',new_callable=io.StringIO) as stdout:
                self.assertEqual(tunnel.main(['--output',str(path)]),1)
            self.assertNotIn('sensitive',stdout.getvalue()+path.read_text())
            self.assertEqual(json.loads(path.read_text())['error_type'],'RuntimeError')
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            with self.assertRaises(FileExistsError):tunnel.main(['--output',str(path)])
            self.assertEqual(check.call_count,1)
            with self.assertRaises(ValueError):tunnel.main(['--output',str(Path(temporary)/'public.json')])

    def test_spawn_failure_has_already_closed_the_real_reserved_socket(self):
        original=tunnel.socket.socket;opened=[]
        def reserve(*args,**kwargs):
            item=original(*args,**kwargs);opened.append(item);return item
        def fail_spawn(*args,**kwargs):
            self.assertEqual(opened[0].fileno(),-1)
            raise OSError('Synthetic spawn failure')
        with patch.object(tunnel.socket,'socket',side_effect=reserve), \
                patch.object(tunnel.subprocess,'Popen',side_effect=fail_spawn):
            with self.assertRaisesRegex(OSError,'Synthetic spawn failure'):
                with tunnel.tunnel('host.invalid','/project'):self.fail('Spawn failure yielded')
        self.assertEqual(len(opened),1);self.assertEqual(opened[0].fileno(),-1)
