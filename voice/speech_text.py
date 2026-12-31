"""Turn streamed Markdown into sentence-sized text for speech."""

import re


_END = re.compile(r"[.!?]+[\"'”’)*_]*(?=\s)")
_ABBREVIATIONS = {"mr.", "mrs.", "ms.", "dr.", "prof.", "sr.", "jr.", "vs.", "etc.", "e.g.", "i.e."}
_EARLY_BREAK = re.compile(r"[,;:]\s+|\s+[—–]\s+")
_EURO_MARKER = r"(?:€|EUR[ \t\u00a0\u202f]+)"
_EUROS = re.compile(
    r"(?<![\w€$£.,+\-−])(?P<sign>[+\-−]?)" + _EURO_MARKER + r"[ \t\u00a0\u202f]*"
    r"(?P<inner>[+\-−]?)(?P<whole>[0-9]{1,15})"
    r"(?:[.,](?P<cents>[0-9]{1,2}))?(?![\w€$£]|[.,][0-9])")


def _spoken_euros(text: str) -> str:
    """Expand unambiguous amounts; leave grouped numbers/ranges untouched."""
    def replace(match):
        sign, inner = match['sign'], match['inner']
        before, after = text[:match.start()].rstrip(), text[match.end():].lstrip()
        amount_before = _EURO_MARKER + r"[ \t\u00a0\u202f]*[+\-−]?[0-9][0-9.,]*[ \t]*"
        if (sign and inner or re.match(r"[-–—][ \t]*" + _EURO_MARKER, after)
                or re.search(amount_before + r"[-–—]$", before)
                or sign and re.search(amount_before + r"$", before)):
            return match[0]
        whole = int(match['whole'])
        cents = int((match['cents'] or '0').ljust(2, '0'))
        prefix = {'+': 'plus ', '-': 'minus ', '−': 'minus ', '': ''}[sign or inner]
        result = f"{prefix}{whole} {'euro' if whole == 1 else 'euros'}"
        if cents:
            result += f" and {cents} {'cent' if cents == 1 else 'cents'}"
        return result
    return _EUROS.sub(replace, text)


def complete_sentences(pending: str) -> tuple[list[str], str]:
    """Return complete sentences and the unfinished tail of a token stream."""
    sentences = []
    start = 0
    for match in _END.finditer(pending):
        candidate = pending[start:match.end()]
        words = candidate.rstrip("\"'”’)*_ ").split()
        last_word = words[-1].lower() if words else ""
        if last_word in _ABBREVIATIONS or last_word.rstrip(".").isdigit():
            continue
        sentences.append(candidate.strip())
        start = match.end()
    return sentences, pending[start:]


def early_speech_chunk(pending: str, minimum: int = 60) -> tuple[str, str]:
    """Release a long unfinished sentence at its last natural clause break."""
    for match in reversed(list(_EARLY_BREAK.finditer(pending))):
        if match.end() >= minimum and len(pending) - match.end() <= 60:
            return pending[:match.end()].strip(), pending[match.end():]
    return "", pending


def prepare_for_speech(text: str) -> str:
    """Remove Markdown formatting without changing the displayed answer."""
    text = re.sub(r"(?im)^\s*(?:#{1,6}\s*)?(?:sources?|references?)\s*:\s*(?:https?://\S+|\[[^]]+\]\(https?://[^)]+\))?\s*$", " ", text)
    text = re.sub(r"(?i)\[(?:source|reference|citation)(?:\s*\d+)?\]\(https?://[^)]+\)", " ", text)
    text = re.sub(r"\$?\\(?:longrightarrow|rightarrow|to)\$?|→", " then ", text)
    text = re.sub(r"\$?\\(?:longleftarrow|leftarrow)\$?|←", " from ", text)
    text = re.sub(r"\$?\\leftrightarrow\$?|↔", " both ways with ", text)
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"!?\[([^]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"(?m)^\s{0,3}(?:#{1,6}\s+|>\s+|[-*+]\s+|\d+[.)]\s+)", "", text)
    text = re.sub(r"(?m)^\s*[-*_]{3,}\s*$", " ", text)
    text = re.sub(r"[*_`~]", "", text)
    text = _spoken_euros(text)
    return re.sub(r"\s+", " ", text).strip()
