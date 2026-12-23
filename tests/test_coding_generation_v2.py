"""Matched generation settings and honest partial/cancelled response capture."""

import io
import json
from unittest.mock import MagicMock, patch
import unittest

from benchmarks.coding_generation_v2 import collect, SAMPLING
from benchmarks.coding_trial_v2 import complete


def frame(text='', finish=None, **extra):
    return b'data: '+json.dumps({'choices': [{'delta': {'content': text},
        'finish_reason': finish}], **extra}).encode()+b'\n\n'


class CodingGenerationTest(unittest.TestCase):
    def setUp(self):
        self.runtime = MagicMock()
        self.runtime.base = 'http://127.0.0.1:1'
        self.runtime.snapshot.return_value = {'process': {'user_cpu_seconds': 0, 'system_cpu_seconds': 0}}
        self.runtime.get.return_value = [{'is_processing': False}]

    def test_exact_common_sampler_context_and_thinking_off_payload(self):
        data = frame('def answer():\n return 1', 'stop')+b'data: [DONE]\n\n'
        fragments = []
        with patch('benchmarks.coding_generation_v2.open_cancellable', return_value=io.BytesIO(data)) as opened:
            row = collect(self.runtime, prompt='Implement answer', response_seconds=120, max_tokens=3072,
                          on_fragment=fragments.append)
        payload = json.loads(opened.call_args.args[0].data)
        self.assertEqual({key: payload[key] for key in SAMPLING}, SAMPLING)
        self.assertIs(payload['chat_template_kwargs']['enable_thinking'], False)
        self.assertEqual(payload['max_tokens'], 3072)
        self.assertTrue(complete(row))
        self.assertIsNotNone(row['first_content_ms'])
        self.assertEqual(''.join(fragment['text'] for fragment in fragments), row['answer'])

    def test_partial_text_survives_bad_stream_and_cannot_pass(self):
        data = frame('unfinished code')+b'data: malformed\n\n'
        with patch('benchmarks.coding_generation_v2.open_cancellable', return_value=io.BytesIO(data)):
            row = collect(self.runtime, prompt='Implement answer', response_seconds=120, max_tokens=3072)
        self.assertEqual(row['answer'], 'unfinished code')
        self.assertFalse(complete(row))
        self.assertIn('generation_status', row)

    def test_error_after_stop_and_unsettled_runtime_withhold_success(self):
        for data, fail_settlement in ((frame('code', 'stop')+b'data: {"error":"bad"}\n', False),
                                      (frame('code', 'stop'), True)):
            with (patch('benchmarks.coding_generation_v2.open_cancellable', return_value=io.BytesIO(data)),
                  patch('benchmarks.coding_generation_v2.quiet', side_effect=TimeoutError if fail_settlement else None)):
                row = collect(self.runtime, prompt='Implement answer', response_seconds=120, max_tokens=3072)
            self.assertEqual(row['answer'], 'code')
            self.assertFalse(complete(row))

    def test_invalid_budget_thinking_and_utf8_size_fail_before_http(self):
        for update in ({'thinking': True}, {'response_seconds': True}, {'max_tokens': 0},
                       {'prompt': '€'*3334}, {'prompt': None}, {'prompt': ''}):
            settings = dict(prompt='code', response_seconds=120, max_tokens=3072)
            settings.update(update)
            with self.subTest(update=update), patch('benchmarks.coding_generation_v2.open_cancellable') as opened:
                with self.assertRaises(ValueError):
                    collect(self.runtime, **settings)
                opened.assert_not_called()

    def test_reference_loader_does_not_bootstrap_the_web_app_or_test_package(self):
        import subprocess
        import sys
        result = subprocess.run([sys.executable, '-c',
            'import sys; import benchmarks.coding_bundle_v2; '
            'assert "web.app" not in sys.modules; assert "tests" not in sys.modules'],
            capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
