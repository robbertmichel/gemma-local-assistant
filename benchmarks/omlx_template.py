"""Build a hash-bound, isolated Gemma tool-return template candidate."""

import hashlib
import re

SUFFIX = ("\n{%- if add_generation_prompt and not enable_thinking and "
          "ns.prev_message_type == 'tool_response' -%}"
          "{{- '<|channel>thought\\n<channel|>' -}}{%- endif -%}\n")


def close_tool_thought(source, expected_sha256):
    """Return a candidate; callers retain the original and qualify it separately."""
    if type(source) is not str or not source or len(source.encode('utf-8')) > 128*1024:
        raise ValueError('Bounded UTF-8 template text required')
    if type(expected_sha256) is not str or not re.fullmatch('[0-9a-f]{64}', expected_sha256):
        raise ValueError('Pinned source SHA-256 required')
    if hashlib.sha256(source.encode('utf-8')).hexdigest() != expected_sha256:
        raise ValueError('Template differs from the declared source')
    if SUFFIX in source:
        raise ValueError('Candidate suffix already applied')
    if 'ns.prev_message_type' not in source or 'enable_thinking' not in source:
        raise ValueError('Expected Gemma thought/tool-boundary structure')
    return source+SUFFIX
