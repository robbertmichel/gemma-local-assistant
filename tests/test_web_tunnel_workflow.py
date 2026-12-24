"""Synthetic tunnel fixture isolation; real browsers run only via explicit driver."""

from contextlib import contextmanager
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from benchmarks import web_tunnel,web_tunnel_workflow as workflow


class TunnelWorkflowTest(unittest.TestCase):
    def test_browser_refuses_production_foreign_urls_and_nonempty_profiles(self):
        with tempfile.TemporaryDirectory(prefix='gemma-tunnel-browser-') as temporary:
            profile=Path(temporary)/'profile';profile.mkdir()
            workflow.browser_arguments('http://127.0.0.1:12345',profile)
            for url in ('http://127.0.0.1:8765','http://localhost:12345',
                    'https://127.0.0.1:12345','http://127.0.0.1:12345/login',
                    'http://user@127.0.0.1:12345','http://127.0.0.1:12345?q=x',
                    'http://127.0.0.1:12345#fragment',None):
                with self.subTest(url=url),self.assertRaises(ValueError):
                    workflow.browser_arguments(url,profile)
            (profile/'existing').write_text('preserve')
            with self.assertRaises(ValueError):workflow.browser_arguments('http://127.0.0.1:12345',profile)
            self.assertEqual((profile/'existing').read_text(),'preserve')

    def test_fixture_override_changes_only_the_remote_loopback_port(self):
        original=web_tunnel.command;captured=[]
        @contextmanager
        def fake(host,project):
            captured.extend(web_tunnel.command(host,project,8766));yield 8766
        with patch.object(web_tunnel,'tunnel',side_effect=fake):
            with workflow.fixture_tunnel('host.invalid','/project',12345) as port:
                self.assertEqual(port,8766)
        expected=original('host.invalid','/project',8766)
        self.assertEqual(captured[:-2],expected[:-2]);self.assertEqual(captured[-1],expected[-1])
        self.assertEqual(captured[-2],'127.0.0.1:8766:127.0.0.1:12345')
        self.assertIs(web_tunnel.command,original)
        for port in (True,None,8765,1023,65536,'12345'):
            with self.subTest(port=port),self.assertRaises(ValueError):
                with workflow.fixture_tunnel('host.invalid','/project',port):self.fail('Invalid fixture port')

    def test_fixture_is_separate_authenticated_and_closes_its_listener(self):
        with workflow.fixture() as port:
            self.assertNotEqual(port,8765)
            self.assertEqual(web_tunnel.get(port,'/api/health')[0],200)
            self.assertIn(b'name="password"',web_tunnel.get(port,'/login')[1])
            for path in ('/api/fixture-state','/api/upload/'+'0'*32,'/api/executions/'+'0'*32):
                with self.assertRaises(HTTPError) as error:web_tunnel.get(port,path)
                try:self.assertEqual(error.exception.code,401)
                finally:error.exception.close()
            with self.assertRaises(HTTPError) as error:
                web_tunnel.get(port,'/api/health',{'Host':'foreign.invalid'})
            try:self.assertEqual(error.exception.code,400)
            finally:error.exception.close()
        with socket.socket() as connection:self.assertNotEqual(connection.connect_ex(('127.0.0.1',port)),0)

    def test_browser_audit_guard_blocks_model_files_and_runtime_imports(self):
        for name in ('local_gemma','torch.nn','mlx.core','ai_edge_litert','litert_lm'):
            with self.subTest(name=name),self.assertRaises(RuntimeError):
                workflow.no_local_models('import',(name,))
        for path in (workflow.ROOT/'models/gemma-profile','/tmp/model.gguf',
                b'/tmp/model.safetensors','/tmp/model.litertlm'):
            with self.subTest(path=path),self.assertRaises(RuntimeError):
                workflow.no_local_models('open',(path,'rb',0))
        for event,args in [('import',('json',)),('import',('local_gemma_extra',)),
                ('open',(__file__,'r',0)),('open',(4,'rb',0)),('unrelated',())]:
            workflow.no_local_models(event,args)
