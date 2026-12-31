import unittest

from benchmarks.splash_coding import payload, frame, complete


class SplashCodingTests(unittest.TestCase):
    def row(self):
        return dict(answer='', reasoning_characters=0, first_content_ms=None,
                    finish_reason=None, unexpected_tool_calls=False)

    def test_explicit_reasoning_and_integer_budgets(self):
        self.assertEqual(payload('model', 'code', 'low', 600, 4096)['reasoning_effort'], 'low')
        for seconds, tokens in ((True, 1), (0, 1), (601, 1), (1, True), (1, 6145)):
            with self.subTest(seconds=seconds, tokens=tokens), self.assertRaises(ValueError):
                payload('model', 'code', 'none', seconds, tokens)

    def test_prompt_never_silently_truncated(self):
        for prompt in ('', ' ', 'é'*5001, None):
            with self.subTest(prompt_type=type(prompt).__name__), self.assertRaises(ValueError):
                payload('model', prompt, 'none', 10, 10)

    def test_reasoning_count_kept_separate_from_answer(self):
        row = self.row()
        frame(row, {'choices': [{'delta': {'reasoning_content': 'synthetic diagnostic'}}]}, .1)
        self.assertEqual(row['answer'], '')
        self.assertEqual(row['reasoning_characters'], len('synthetic diagnostic'))
        self.assertIsNone(row['first_content_ms'])
        frame(row, {'choices': [{'delta': {'content': 'return 4'}, 'finish_reason': 'stop'}]}, .3)
        self.assertEqual(row['answer'], 'return 4')
        self.assertEqual(row['first_content_ms'], 300)
        self.assertTrue(complete(row))

    def test_truncation_or_tool_call_is_not_complete_code(self):
        row = self.row()
        frame(row, {'choices': [{'delta': {'content': 'return'}, 'finish_reason': 'length'}]}, .2)
        self.assertFalse(complete(row))
        frame(row, {'choices': [{'delta': {'tool_calls': [{'id': 'synthetic'}]},
                                 'finish_reason': 'stop'}]}, .3)
        self.assertFalse(complete(row))

    def test_malformed_stream_is_rejected(self):
        for raw in (None, [], {'error': {}}, {'choices': {}}, {'choices': [None]},
                    {'choices': [{'delta': []}]}, {'choices': [{'delta': {'content': 42}}]},
                    {'choices': [{'delta': {}, 'finish_reason': True}]}):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                frame(self.row(), raw, 0)

    def test_usage_only_frame_does_not_invent_completion(self):
        row = self.row()
        frame(row, {'choices': [], 'usage': {'completion_tokens': 12}}, .1)
        self.assertEqual(row['usage']['completion_tokens'], 12)
        self.assertFalse(complete(row))

    def test_public_repair_limit_without_heldout_feedback(self):
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        from benchmarks.splash_coding import solve_task
        case = dict(id='sample', prompt='Implement sample.', tests=[{'id': 'public'}])
        bundle = dict(public=[case], seeds={}, heldout={'sample': ['PRIVATE SENTINEL']})
        prompts = []
        def generate(prompt, seconds):
            prompts.append(prompt)
            return dict(answer='def sample(): return 0', finish_reason='stop')
        failure = dict(status='complete', passed=False, checks=[dict(passed=False, id='public')])
        with tempfile.TemporaryDirectory() as temporary, \
             patch('benchmarks.coding_eval_v2.evaluate', return_value=failure) as checker:
            result = solve_task(bundle, 'sample', 'implementation', generate,
                                Path(temporary)/'task')
        self.assertEqual(len(result['attempts']), 3)
        self.assertEqual(checker.call_count, 3)
        self.assertEqual(result['heldout']['status'], 'unscored')
        self.assertNotIn('PRIVATE SENTINEL', ''.join(prompts))
        self.assertIn('Expected versus actual public outcome', prompts[-1])

    def test_incomplete_generation_is_retained_and_not_executed(self):
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        from benchmarks.splash_coding import solve_task
        bundle = dict(public=[dict(id='sample', prompt='Implement.', tests=[])])
        with tempfile.TemporaryDirectory() as temporary, \
             patch('benchmarks.coding_eval_v2.evaluate') as checker:
            result = solve_task(bundle, 'sample', 'implementation',
                lambda *_: dict(answer='def partial(', finish_reason='length'),
                Path(temporary)/'task')
        self.assertEqual(len(result['attempts']), 1)
        checker.assert_not_called()
        self.assertFalse(result['attempts'][0]['public']['passed'])


class SplashWorkerFailureTests(unittest.TestCase):
    def test_startup_exit_preserves_failure_receipt(self):
        import json
        import os
        from pathlib import Path
        import tempfile
        from unittest.mock import patch, MagicMock
        from benchmarks import splash_worker
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            config = base/'config.json'
            config.write_text(json.dumps(dict(package=temporary, bundle=temporary,
                model='synthetic/model:Q4', revision='pinned', draft_repo='synthetic/draft',
                draft_revision='pinned-draft', reasoning_effort='none', memory_bytes=1024)))
            process = MagicMock(); process.poll.return_value = 23
            with patch.dict(os.environ, {'SPLASH_API_KEY': 'synthetic-only'}), \
                 patch.object(splash_worker.socket, 'socket'), \
                 patch.object(splash_worker, 'load', return_value={}), \
                 patch.object(splash_worker.subprocess, 'Popen', return_value=process), \
                 patch.object(splash_worker, 'get') as request, \
                 self.assertRaisesRegex(RuntimeError, 'startup exited'):
                splash_worker.run(config, base/'out')
            result = json.loads((base/'out/result.json').read_text())
            self.assertEqual(result['status'], 'failed')
            self.assertEqual(result['error_type'], 'RuntimeError')
            self.assertNotIn('synthetic-only', json.dumps(result))
            request.assert_not_called()

    def test_previous_output_cannot_be_overwritten(self):
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        from benchmarks import splash_worker
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary); config = base/'config.json'
            config.write_text('{"package":"synthetic"}')
            with patch.object(splash_worker.subprocess, 'Popen') as launch, \
                 self.assertRaises(FileExistsError):
                splash_worker.run(config, base)
            launch.assert_not_called()
            self.assertTrue(config.exists())


if __name__ == '__main__':
    unittest.main()
