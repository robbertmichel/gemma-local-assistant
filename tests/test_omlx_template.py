"""Template-only boundary changes; no model, tokenizer download or inference."""

import hashlib
import unittest

from jinja2 import Environment
from benchmarks.omlx_template import close_tool_thought, SUFFIX

SOURCE = """{%- set enable_thinking = enable_thinking | default(false) -%}
{%- set ns = namespace(prev_message_type=kind) -%}
{{- text -}}
{%- if add_generation_prompt and ns.prev_message_type != 'tool_response' -%}
{{- '<|turn>model\\n' -}}
{%- if not enable_thinking -%}{{- '<|channel>thought\\n<channel|>' -}}{%- endif -%}
{%- elif add_generation_prompt and enable_thinking -%}{{- '<|channel>thought\\n' -}}{%- endif -%}
"""


class OmlxTemplateTests(unittest.TestCase):
    def setUp(self):
        self.sha = hashlib.sha256(SOURCE.encode()).hexdigest()

    def test_only_thinking_off_tool_return_changes(self):
        original = Environment().from_string(SOURCE)
        candidate = Environment().from_string(close_tool_thought(SOURCE, self.sha))
        for kind in ('ordinary', 'tool_response'):
            for thinking in (False, True):
                for generation in (False, True):
                    args = dict(kind=kind, enable_thinking=thinking,
                                add_generation_prompt=generation, text='synthetic source')
                    before, after = original.render(**args), candidate.render(**args)
                    extra = '<|channel>thought\n<channel|>' if kind == 'tool_response' and not thinking and generation else ''
                    self.assertEqual(after, before+extra)

    def test_wrong_hash_and_exact_types_reject_before_build(self):
        for source in (None, b'template', '', False, 'x'*(128*1024+1)):
            with self.assertRaises(ValueError):
                close_tool_thought(source, self.sha)
        for sha in (None, True, '0'*64, self.sha.upper(), 'x'*64):
            with self.assertRaises(ValueError):
                close_tool_thought(SOURCE, sha)

    def test_duplicate_and_wrong_architecture_reject(self):
        candidate = close_tool_thought(SOURCE, self.sha)
        with self.assertRaises(ValueError):
            close_tool_thought(candidate, hashlib.sha256(candidate.encode()).hexdigest())
        other = 'Unrelated template'
        with self.assertRaises(ValueError):
            close_tool_thought(other, hashlib.sha256(other.encode()).hexdigest())

    def test_source_is_unchanged_and_result_has_one_suffix(self):
        result = close_tool_thought(SOURCE, self.sha)
        self.assertEqual(hashlib.sha256(SOURCE.encode()).hexdigest(), self.sha)
        self.assertEqual(result, SOURCE+SUFFIX)
        self.assertEqual(result.count(SUFFIX), 1)
