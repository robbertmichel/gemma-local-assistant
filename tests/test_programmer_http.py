"""Owner-authenticated programmer HTTP bridge; no real inference in unit tests."""

import asyncio
from pathlib import Path
import re
import unittest
from unittest.mock import AsyncMock, patch

from flask import Flask
from werkzeug.security import generate_password_hash
from web.access import install
from web import routes_programmer as routes


class ProgrammerHTTPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = 'synthetic programmer owner passphrase'
        cls.password_hash = generate_password_hash(cls.password)

    def setUp(self):
        self.origin = 'http://localhost:8766'
        self.app = Flask(__name__, template_folder=str(Path(__file__).resolve().parents[1]/'web/static'))
        self.app.config['TRUSTED_HOSTS'] = ['localhost', '127.0.0.1']
        self.app.register_blueprint(routes.programmer_api)
        self.app.add_url_rule('/', 'index', lambda:'Owner signed in')
        values = dict(password_hash=self.password_hash, session_secret='synthetic-secret-'*4,
                      instance_id='abcdef0123456789')
        with patch('web.access.setting', side_effect=lambda _, key:values[key]):
            install(self.app)
        self.client = self.app.test_client()

    def login(self):
        page = self.client.get('/login', base_url=self.origin)
        token = re.search(r'name="csrf" value="([^"]+)"', page.get_data(as_text=True))[1]
        response = self.client.post('/login', base_url=self.origin,
            data={'csrf':token, 'password':self.password}, headers={'Origin':self.origin})
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction(base_url=self.origin) as session:
            return {'Origin':self.origin, 'X-Gemma-CSRF':session['csrf']}

    def post(self, **kwargs):
        return self.client.post('/api/programmer/jobs', base_url=self.origin, **kwargs)

    def test_owner_csrf_origin_and_host_are_required_before_dispatch(self):
        with patch.object(routes, 'dispatch') as dispatch:
            self.assertEqual(self.post(json={'action':'submit', 'task':'code'}).status_code, 401)
            headers = self.login()
            self.assertEqual(self.post(json={'action':'submit', 'task':'code'}).status_code, 403)
            foreign = dict(headers, Origin='https://foreign.invalid')
            self.assertEqual(self.post(json={'action':'submit', 'task':'code'}, headers=foreign).status_code, 403)
            self.assertEqual(self.client.post('/api/programmer/jobs', base_url='http://foreign.invalid',
                json={'action':'submit', 'task':'code'}, headers=headers).status_code, 400)
            dispatch.assert_not_called()

    def test_valid_submission_reuses_the_existing_helper_and_private_response_policy(self):
        headers = self.login()
        result = dict(job_id='a'*32, status='submitted', model='qwen')
        with patch('programmer_jobs.handle', return_value=result) as handle:
            response = self.post(json={'action':'submit', 'task':'Propose code'}, headers=headers)
        self.assertEqual(response.status_code, 200); self.assertEqual(response.json, result)
        self.assertEqual(handle.call_args.args[:3], ('submit', 'Propose code', ''))
        self.assertTrue(handle.call_args.args[3].is_set())
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(response.headers['X-Frame-Options'], 'DENY')

    def test_bad_json_types_duplicates_unknown_fields_and_limits_do_not_dispatch(self):
        headers = self.login()
        invalid = [b'{bad', b'false', b'[]', b'\xff',
            b'{"action":"submit","action":"cancel","task":"code"}',
            b'{"action":"execute","task":"code"}', b'{"action":"submit","task":true}',
            b'{"action":"submit","task":"code","command":"unsafe"}',
            ('{"action":"submit","task":"'+'x'*9001+'"}').encode()]
        with patch('web.gemma_helper_mcp_server.programming_job', new=AsyncMock()) as invoke:
            for body in invalid:
                with self.subTest(body=body[:40]):
                    response = self.post(data=body, content_type='application/json', headers=headers)
                    self.assertEqual(response.status_code, 400)
            self.assertEqual(self.post(data=b'x'*65537, content_type='application/json', headers=headers).status_code, 413)
            self.assertEqual(self.post(data='{}', content_type='text/plain', headers=headers).status_code, 415)
            invoke.assert_not_awaited()

    def test_status_and_cancel_preserve_the_explicit_peer_and_job_id(self):
        headers = self.login()
        from web import gemma_helper_mcp_server as server
        for action in ('status', 'cancel'):
            payload = dict(action=action, job_id='a'*32, peer_id='registered-peer')
            with patch.object(server, 'programming_job', new=AsyncMock(return_value={'status':'restoring'})) as invoke:
                response = self.post(json=payload, headers=headers)
            self.assertEqual(response.status_code, 200)
            invoke.assert_awaited_once_with(**payload)

    def test_client_submission_id_survives_local_and_remote_dispatch(self):
        headers = self.login()
        payload = dict(action='submit', task='code', request_id='b'*32)
        with patch('programmer_jobs.handle', return_value={'status':'submitted'}) as handle:
            self.assertEqual(self.post(json=payload, headers=headers).status_code, 200)
        self.assertEqual(handle.call_args.kwargs['request_id'], 'b'*32)
        remote = dict(payload, peer_id='registered-peer')
        with patch('helper_peers.delegate', new=AsyncMock(return_value={'status':'submitted'})) as delegate:
            self.assertEqual(self.post(json=remote, headers=headers).status_code, 200)
        delegate.assert_awaited_once_with('registered-peer', 'programming_job',
            dict(action='submit', task='code', job_id='', request_id='b'*32))
        for bad in (True, 'A'*32, 'b'*31, 'b'*33):
            with patch('web.gemma_helper_mcp_server.programming_job', new=AsyncMock()) as invoke:
                self.assertEqual(self.post(json=dict(payload, request_id=bad), headers=headers).status_code, 400)
                invoke.assert_not_awaited()

    def test_action_argument_combinations_fail_before_configuration_or_model_start(self):
        headers = self.login()
        invalid = [dict(action='submit', task='code', job_id='a'*32),
                   dict(action='submit', task=' '), dict(action='status'),
                   dict(action='status', task='code', job_id='a'*32),
                   dict(action='cancel', task='code', job_id='a'*32)]
        with patch('programmer_jobs.settings') as settings, \
             patch('programmer_jobs.subprocess.Popen') as launch:
            for payload in invalid:
                with self.subTest(payload=payload):
                    self.assertEqual(self.post(json=payload, headers=headers).status_code, 400)
            settings.assert_not_called(); launch.assert_not_called()

    def test_dispatch_failure_has_no_retry_fallback_or_sensitive_error_text(self):
        headers = self.login()
        for error, status in [(RuntimeError('sensitive remote address/path'), 503),
                              (ValueError('sensitive configuration path'), 400)]:
            with patch.object(routes, 'dispatch', side_effect=error) as dispatch:
                response = self.post(json={'action':'submit', 'task':'code'}, headers=headers)
            self.assertEqual(response.status_code, status)
            self.assertNotIn('sensitive', response.get_data(as_text=True))
            dispatch.assert_called_once()

    def test_helper_schema_lints_and_real_app_registers_the_protected_post_only_route(self):
        from web.gemma_helper_mcp_server import mcp
        from web.tool_checks import lint_tools
        from web.app import app
        self.assertEqual(lint_tools(asyncio.run(mcp.list_tools())), [])
        self.assertEqual(routes.schemas()['programming_job']['properties']['action']['enum'],
                         ['submit', 'status', 'cancel'])
        rule = next(rule for rule in app.url_map.iter_rules() if rule.rule == '/api/programmer/jobs')
        self.assertIn('POST', rule.methods); self.assertNotIn('GET', rule.methods)
