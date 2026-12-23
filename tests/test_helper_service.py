"""Helper evidence, budget and per-request cancellation boundaries."""

import asyncio
from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import helper_service as helper
from web import document_search as search
from web.gemma_helper_mcp_server import run


class HelperServiceTest(unittest.TestCase):
    def test_context_limit_and_non_answer_output_are_rejected_without_starting_models(self):
        cancelled = threading.Event()
        with patch.object(helper.gemma, 'exclusive_model_runtime', return_value=nullcontext()), \
             patch.object(helper.gemma, '_healthy', return_value=True), \
             patch.object(helper.gemma, '_managed_pid', return_value=123), \
             patch.object(helper.gemma, 'ensure_server') as start, \
             patch.object(helper, 'request') as request, \
             patch.object(helper, 'generate') as generate:
            request.side_effect = [{'prompt': 'formatted'}, {'tokens': [0]*helper.gemma.PROFILE.context}]
            with self.assertRaisesRegex(ValueError, 'context'):
                helper.infer('Question', [], cancelled)
            self.assertEqual(request.call_count, 2)
            generate.assert_not_called()
            for message, reason in (({'content': 'answer'}, 'length'),
                                    ({'content': 'answer', 'reasoning_content': 'hidden'}, 'stop'),
                                    ({'content': '', 'tool_calls': [{}]}, 'stop')):
                request.side_effect = [{'prompt': 'formatted'}, {'tokens': [1]}]
                generate.return_value = {'choices': [{'message': message, 'finish_reason': reason}]}
                with self.assertRaises(RuntimeError):
                    helper.infer('Question', [], cancelled)
            start.assert_not_called()

    def test_document_evidence_and_stale_or_missing_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); folder=root/'docs';folder.mkdir()
            source=folder/'facts.md';source.write_text('Nora paid13 euros, not30.')
            with patch.object(helper, 'infer', return_value={'answer': '13 [S1]'}) as infer, \
                 patch('gemma_config.path_setting', side_effect=lambda _, key: folder if key=='documents' else root/'index.sqlite'), \
                 patch.object(search, 'FOLDER', folder), patch.object(search, 'DB', root/'index.sqlite'):
                result=helper.ask_documents('Nora euros', threading.Event())
                self.assertEqual(result['status'], 'advice')
                evidence=infer.call_args.args[1][0]
                self.assertEqual(evidence['file'], 'facts.md')
                self.assertIn('Lines1', evidence['location'].replace(' ', ''))
                self.assertEqual(len(evidence['excerpt_sha256']), 64)
                infer.reset_mock()
                self.assertEqual(helper.ask_documents('unknowns', threading.Event())['status'], 'no_evidence')
                infer.assert_not_called()
                def change(*_):
                    source.write_text('Nora now paid14 euros instead.')
                    return {'answer': 'old'}
                infer.side_effect=change
                with self.assertRaisesRegex(RuntimeError, 'changed'):
                    helper.ask_documents('Nora euros', threading.Event())

    def test_stream_requires_finish_and_preserves_fragmented_content(self):
        import io
        def frame(delta, reason=None):
            return b'data: '+json.dumps({'choices':[{'delta':delta,'finish_reason':reason}]}).encode()+b'\n'
        data=frame({'content':'1'})+frame({'content':'3'},'stop')+b'data: [DONE]\n'
        with patch.object(helper.gemma,'_request',return_value=io.BytesIO(data)):
            result=helper.generate({'stream':True},threading.Event())
            self.assertEqual(result['choices'][0]['message']['content'],'13')
        with patch.object(helper.gemma,'_request',return_value=io.BytesIO(frame({'content':'partial'}))):
            with self.assertRaisesRegex(RuntimeError,'Incomplete'):
                helper.generate({'stream':True},threading.Event())

    def test_oversize_excerpt_is_not_silently_truncated(self):
        with patch.object(helper, 'infer') as infer:
            with self.assertRaises(ValueError):
                helper.review_excerpt('Review', 'x'*6001, threading.Event())
            infer.assert_not_called()


class SourceVersionTests(unittest.TestCase):
    def test_equal_stat_source_change_during_inference_withholds_answer(self):
        import os
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)/'docs'; folder.mkdir()
            source = folder/'facts.md'
            source.write_text('Nora paid 17 euros.')
            def change(*args):
                before = source.stat()
                source.write_text('Nora paid 70 euros.')
                os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))
                return {'answer': 'An obsolete answer [S1]'}
            with (patch.object(helper, 'infer', side_effect=change),
                  patch('gemma_config.path_setting', side_effect=lambda _, key: folder if key=='documents' else Path(temporary)/'index.sqlite'),
                  patch.object(search, 'FOLDER', folder), patch.object(search, 'DB', Path(temporary)/'index.sqlite')):
                with self.assertRaisesRegex(RuntimeError, 'changed'):
                    helper.ask_documents('Nora euros', threading.Event())


class CancellationTest(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_reaches_only_that_calls_event(self):
        started=threading.Event();finished=threading.Event()
        def work(cancelled):
            started.set();cancelled.wait(3);finished.set()
        task=asyncio.create_task(run(work))
        while not started.is_set(): await asyncio.sleep(.01)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertTrue(await asyncio.to_thread(finished.wait, 1))
        self.assertFalse(await run(lambda cancelled: cancelled.is_set()))
