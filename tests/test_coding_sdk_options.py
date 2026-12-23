"""Experimental SDK cache choice must preserve other comparison settings."""

from contextlib import contextmanager
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from benchmarks import coding_comparison_v2 as comparison
from benchmarks.litert_http import engine_options


class CodingSDKOptionsTest(unittest.TestCase):
    def test_ringbuffer_opt_in_preserves_context_and_speculation(self):
        lm = SimpleNamespace(Backend=SimpleNamespace(GPU=lambda: 'gpu'))
        args = SimpleNamespace(context=16384, mmproj=None, ringbuffers_local_attention=False)
        baseline = engine_options(args, lm)
        self.assertIsNone(baseline['use_ringbuffers_local_attention'])
        self.assertEqual(baseline['max_num_tokens'], 16384)
        self.assertIs(baseline['enable_speculative_decoding'], True)
        args.ringbuffers_local_attention = True
        enabled = engine_options(args, lm)
        self.assertIs(enabled.pop('use_ringbuffers_local_attention'), True)
        baseline.pop('use_ringbuffers_local_attention')
        self.assertEqual(enabled, baseline)

    def test_only_sdk_command_gets_the_cache_option_and_patch_restores(self):
        @contextmanager
        def configured(variant):
            yield
        command = lambda *, vision=False: ['server', '--ctx-size', '16384']
        with (patch.object(comparison, 'configured', configured),
              patch.object(comparison.gemma, '_server_command', command)):
            with comparison.coding_configured('installed'):
                self.assertIs(comparison.gemma._server_command, command)
            with comparison.coding_configured('litert'):
                self.assertEqual(comparison.gemma._server_command(),
                                 command()+['--ringbuffers-local-attention'])
            self.assertIs(comparison.gemma._server_command, command)
