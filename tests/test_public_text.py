"""Static reader must preserve exact prefixes and the bounded HTTP contract."""

import unittest
from unittest.mock import MagicMock, patch

from browser_agent.public_text import PublicText, extract_public_text
from browser_agent.bridge import read_public_text


class PublicTextTest(unittest.TestCase):
    def test_exact_fragments_entities_skip_and_limits(self):
        html='<nav>Skip<script>bad</script></nav><h1>Title &amp; proof</h1><p>Keep <b>café</b> now</p><style>bad</style><footer>bad</footer>'
        expected='Title & proof\nKeep\ncafé\nnow'
        for limit in (0,1,7,18,18000):
            self.assertEqual(extract_public_text(html,limit),expected[:limit])
        self.assertEqual(extract_public_text('<p>   </p>'), '')

    def test_limit_bounds_retention_but_parser_still_consumes_tail(self):
        parser=PublicText(5)
        parser.feed('<p>First paragraph</p><nav>')
        parser.feed('<script>ignored</script></nav><p>tail</p>')
        self.assertEqual(''.join(parser.parts),'First')
        self.assertEqual(parser.skip,0)
        self.assertLessEqual(sum(map(len,parser.parts)),5)

    def test_http_bound_evidence_prefix_and_source_url_preserved(self):
        response=MagicMock()
        response.__enter__.return_value=response
        response.headers={'Content-Type':'text/html; charset=utf-8'}
        response.url='https://example.test/final'
        response.read.return_value=('<p>'+'Evidence. '*5000+'</p>').encode()
        with patch('browser_agent.bridge.urlopen',return_value=response) as fetch, \
             patch('browser_agent.bridge.local_gemma.chat',return_value={'message':{'content':'answer'}}) as model:
            result=read_public_text('https://example.test/start','Read the evidence')
        self.assertEqual(result['url'],response.url)
        self.assertEqual(result['answer'],'answer')
        response.read.assert_called_once_with(2_000_000)
        self.assertEqual(fetch.call_args.kwargs['timeout'],25)
        prompt=model.call_args.kwargs['messages'][-1]['content']
        self.assertTrue(prompt.endswith(('Evidence. '*5000).strip()[:18000]))
        self.assertIn('untrusted evidence',model.call_args.kwargs['messages'][0]['content'])

    def test_short_or_non_html_response_never_reaches_model(self):
        for kind in ('text/html','application/json'):
            response=MagicMock();response.__enter__.return_value=response
            response.headers={'Content-Type':kind};response.read.return_value=b'<p>short</p>'
            with patch('browser_agent.bridge.urlopen',return_value=response), \
                 patch('browser_agent.bridge.local_gemma.chat') as model:
                with self.assertRaises(RuntimeError): read_public_text('https://example.test','Read')
                model.assert_not_called()
