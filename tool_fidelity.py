"""Verbatim tool-string guidance; execution still requires independent checks."""

from copy import deepcopy

INSTRUCTIONS = (
    'When a tool string is requested exactly or verbatim, copy its supplied value character for character. '
    'Preserve sentence-final punctuation, quotes, backslashes, whitespace and empty strings. '
    'JSON escaping belongs only to serialization; the decoded argument must equal the source text. '
    'If the source is supplied as a JSON string literal, decode that literal exactly once before using its value. '
    'Escapes in the source spelling are not extra characters in the value: a JSON newline escape means U+000A, '
    'and an escaped backslash represents one backslash. Never JSON-encode an already encoded value. '
    'Do not silently remove a final full stop from a requested note. Do not execute tools yourself. '
    'For a note supplied as exact prose, copy the complete sentence through its terminal punctuation, '
    'even when a separate instruction follows that sentence. A following instruction is outside the note. '
    'For a JSON source string, preserve its decoded value without adding or removing punctuation.'
)


def messages_with_fidelity(messages: list[dict]) -> list[dict]:
    result = deepcopy(messages)
    if result and result[0].get('role') == 'system' and type(result[0].get('content')) is str:
        text = result[0]['content']
        if text != INSTRUCTIONS and not text.endswith('\n\n'+INSTRUCTIONS):
            result[0]['content'] = text+'\n\n'+INSTRUCTIONS
    else:
        result.insert(0,{'role':'system','content':INSTRUCTIONS})
    return result
