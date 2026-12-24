"""Loopback Host/Origin checks and malformed requests before SDK work."""

import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

from inference_backends.litert_http import Handler
from inference_backends.litert_protocol import State


class HTTPTest(unittest.TestCase):
    def handler(self,path,body=b'',*,host='127.0.0.1:12345',origin=None):
        value=Handler.__new__(Handler)
        value.path=path;value.headers={'Host':host,'Content-Length':str(len(body))}
        if origin is not None:value.headers['Origin']=origin
        value.rfile=io.BytesIO(body);value.wfile=io.BytesIO();value.connection=MagicMock()
        value.send_response=MagicMock();value.send_header=MagicMock();value.end_headers=MagicMock()
        value.server=SimpleNamespace(server_port=12345,state=State(),engine=MagicMock(),lm=None)
        return value

    def test_rebinding_and_cross_origin_requests_never_touch_sdk(self):
        for host,origin in [('evil.test:12345',None),('127.0.0.1:12345','https://evil.test'),
                           ('127.0.0.1:18082',None)]:
            value=self.handler('/health',host=host,origin=origin);value.do_GET()
            value.send_response.assert_called_once_with(403)
            value.server.engine.create_conversation.assert_not_called()

    def test_invalid_requests_fail_before_conversation_or_stream_headers(self):
        for body in (b'null',b'[]',b'{"messages":[]}',b'{"messages":[],"messages":[]}',
            b'{"messages":[{"role":"user","content":"hi"}],"max_tokens":true}',
            b'{"messages":[{"role":"user","content":["invalid"]}]}'):
            value=self.handler('/v1/chat/completions',body);value.do_POST()
            value.send_response.assert_called_once_with(400)
            value.server.engine.create_conversation.assert_not_called()
            self.assertIn('error',json.loads(value.wfile.getvalue()))

    def test_helper_tokenization_and_unknown_endpoints_have_explicit_status(self):
        value=self.handler('/tokenize',json.dumps({'content':'hello','parse_special':True}).encode())
        value.server.engine.tokenize.return_value=[17]
        value.do_POST();value.send_response.assert_called_once_with(200)
        self.assertEqual(json.loads(value.wfile.getvalue()),{'tokens':[17]})
        value.server.engine.create_conversation.assert_not_called()
        value=self.handler('/unknown',b'{}');value.do_POST()
        value.send_response.assert_called_once_with(404)
