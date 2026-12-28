"""Recognise explicit inline recitation before copied text reaches tool routing."""

import re


_PREFIX = re.compile(
    r"^(?:(?:hey|hay|hi)\s+gemma[,!.\s]+)?(?:please\s+)?"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
    r"(?P<verb>say|repeat|read)\b"
    r"(?P<modifiers>(?:[ \t]+(?:this text|the following|these words|the text|"
    r"this|that|it|only|exactly|verbatim|out loud|aloud|back|to me))*)[ \t]*",
    re.I,
)
_QUOTES = {'"': '"', "'": "'", '“': '”', '‘': '’'}


def requested_readback(prompt: str) -> str | None:
    """Require a colon/newline or a complete quoted payload; infer no actions."""
    if not isinstance(prompt, str):
        return None
    match = _PREFIX.match(prompt.strip())
    if not match:
        return None
    rest = prompt.strip()[match.end():]
    separated = rest.startswith((':', '\n', '\r'))
    if separated:
        body = rest[1:].strip()
    elif (match['verb'].lower() == 'repeat' and
          match['modifiers'].strip().lower() == 'only' and rest.startswith(('.', ','))):
        body = rest[1:].strip()
    else:
        body = rest.strip()
        if len(body) < 2 or _QUOTES.get(body[0]) != body[-1]:
            return None
    if len(body) >= 2 and _QUOTES.get(body[0]) == body[-1]:
        body = body[1:-1].strip()
    if match['verb'].lower() == 'read' and re.fullmatch(r'https?://\S+', body, re.I):
        return None  # Reading a linked page still needs the ordinary web route.
    return body or None
