"""Exercise real login cookies, denied actions, CSRF, revocation and tunnel origins."""

from pathlib import Path
import re
import time
import unittest
from unittest.mock import patch

from flask import Flask
from werkzeug.security import generate_password_hash
from web.access import install


class WebAccessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password='synthetic owner passphrase'
        cls.password_hash=generate_password_hash(cls.password,method='scrypt')

    def setUp(self):
        self.origin='http://localhost:8765';self.actions=0
        self.app=Flask('access-fixture',static_folder=None,
            template_folder=str(Path(__file__).resolve().parents[1]/'web/static'))
        self.app.config.update(TESTING=True,TRUSTED_HOSTS=['localhost','127.0.0.1'])
        values={'password_hash':self.password_hash,'session_secret':'synthetic-secret-'*4,
                'instance_id':'0123456789abcdef','session_hours':'8'}
        @self.app.get('/')
        def index():return 'Owner signed in'
        @self.app.get('/api/health')
        def health():return {'ready':True}
        @self.app.route('/api/private',methods=['GET','POST'])
        def private():
            self.actions+=1
            return {'private':'synthetic'}
        with patch('web.access.setting',side_effect=lambda _,key:values[key]):install(self.app)
        self.client=self.app.test_client()

    def login(self):
        page=self.client.get('/login',base_url=self.origin)
        csrf=re.search(r'name="csrf" value="([^"]+)"',page.get_data(as_text=True))[1]
        response=self.client.post('/login',base_url=self.origin,
            data={'csrf':csrf,'password':self.password},headers={'Origin':self.origin})
        self.assertEqual(response.status_code,302)
        with self.client.session_transaction(base_url=self.origin) as session:
            return session['csrf']

    def test_external_top_level_navigation_reaches_login_without_allowing_cross_site_actions(self):
        navigation={'Sec-Fetch-Site':'cross-site','Sec-Fetch-Mode':'navigate','Sec-Fetch-Dest':'document'}
        response=self.client.get('/',base_url=self.origin,headers=navigation)
        self.assertEqual(response.status_code,302)
        response=self.client.get('/login',base_url=self.origin,headers=navigation)
        self.assertEqual(response.status_code,200)
        self.assertIn('name="password"',response.get_data(as_text=True))
        self.assertEqual(self.client.get('/api/private',base_url=self.origin,headers=navigation).status_code,403)
        self.assertEqual(self.client.post('/login',base_url=self.origin,headers=navigation).status_code,403)
        embedded=dict(navigation,**{'Sec-Fetch-Mode':'no-cors','Sec-Fetch-Dest':'image'})
        self.assertEqual(self.client.get('/login',base_url=self.origin,headers=embedded).status_code,403)
        self.assertEqual(self.actions,0)

    def test_denies_unauthenticated_data_actions_and_foreign_hosts(self):
        self.assertEqual(self.client.get('/api/private',base_url=self.origin).status_code,401)
        self.assertEqual(self.client.post('/api/private',base_url=self.origin).status_code,401)
        self.assertEqual(self.client.get('/',base_url=self.origin).status_code,302)
        self.assertEqual(self.client.get('/api/health',base_url=self.origin).status_code,200)
        self.assertEqual(self.client.get('/api/health',base_url='http://foreign.invalid').status_code,400)
        self.assertEqual(self.actions,0)

    def test_login_cookie_and_mutation_require_matching_page_token_and_origin(self):
        token=self.login()
        cookie=self.client.get_cookie('gemma_0123456789abcdef')
        self.assertTrue(cookie.http_only);self.assertEqual(cookie.same_site,'Strict')
        self.assertEqual(self.client.post('/api/private',base_url=self.origin).status_code,403)
        for headers in ({'X-Gemma-CSRF':token,'Origin':'https://foreign.invalid'},
                        {'X-Gemma-CSRF':token,'Sec-Fetch-Site':'cross-site'},
                        {'X-Gemma-CSRF':'\u00e9'}):
            self.assertEqual(self.client.post('/api/private',base_url=self.origin,headers=headers).status_code,403)
        response=self.client.post('/api/private',base_url=self.origin,
            headers={'X-Gemma-CSRF':token,'Origin':self.origin})
        self.assertEqual(response.status_code,200);self.assertEqual(self.actions,1)
        self.assertEqual(response.headers['Cache-Control'],'no-store')
        self.assertEqual(response.headers['X-Frame-Options'],'DENY')
        self.assertEqual(response.headers['Referrer-Policy'],'same-origin')

    def test_rejection_diagnostics_never_log_password_cookie_or_token_values(self):
        page=self.client.get('/login',base_url=self.origin)
        token=re.search(r'name="csrf" value="([^"]+)"',page.get_data(as_text=True))[1]
        cookie=self.client.get_cookie('gemma_0123456789abcdef').value
        submitted='synthetic-wrong-request-token'
        with self.assertLogs(self.app.logger,level='WARNING') as logs:
            response=self.client.post('/login',base_url=self.origin,
                data={'csrf':submitted,'password':self.password},headers={'Origin':self.origin})
        self.assertEqual(response.status_code,403)
        output='\n'.join(logs.output)
        self.assertIn('reason=csrf',output)
        for secret in (token,cookie,submitted,self.password):self.assertNotIn(secret,output)

    def test_signed_in_session_survives_elapsed_time_without_cookie_expiry(self):
        self.login()
        cookie=self.client.get_cookie('gemma_0123456789abcdef')
        self.assertIsNone(cookie.expires)
        with patch('time.time',return_value=time.time()+40*86400), \
             patch('web.access_sessions.time.monotonic',return_value=time.monotonic()+40*86400):
            self.assertEqual(self.client.get('/api/private',base_url=self.origin).status_code,200)
        self.assertEqual(self.actions,1)

    def test_explicit_sign_out_revokes_replayed_cookie(self):
        token=self.login()
        old=self.client.get_cookie('gemma_0123456789abcdef').value
        response=self.client.post('/logout',base_url=self.origin,
            data={'csrf':token},headers={'Origin':self.origin})
        self.assertEqual(response.status_code,302)
        self.client.set_cookie('gemma_0123456789abcdef',old)
        self.assertEqual(self.client.get('/api/private',base_url=self.origin).status_code,401)
        self.assertEqual(self.actions,0)

    def test_tampered_unknown_and_restart_sessions_remain_locked(self):
        self.login()
        old=self.client.get_cookie('gemma_0123456789abcdef').value
        self.client.set_cookie('gemma_0123456789abcdef','invalid.'+old)
        self.assertEqual(self.client.get('/api/private',base_url=self.origin).status_code,401)
        self.client.set_cookie('gemma_0123456789abcdef',old)
        # A restarted process creates a fresh empty session directory.
        self.app.extensions['gemma_sessions'].active.clear()
        self.assertEqual(self.client.get('/api/private',base_url=self.origin).status_code,401)
        self.assertEqual(self.actions,0)

    def test_session_directory_is_bounded_and_revocation_is_exact(self):
        from web.access_sessions import Sessions
        sessions=Sessions();first=sessions.issue();last=None
        for _ in range(64):last=sessions.issue()
        self.assertEqual(len(sessions.active),64)
        self.assertFalse(sessions.valid(first));self.assertTrue(sessions.valid(last))
        for invalid in (None,False,[],{},'unknown'):self.assertFalse(sessions.valid(invalid))
        sessions.revoke(last);self.assertFalse(sessions.valid(last))
