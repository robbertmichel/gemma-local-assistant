"""Finite fixture formatting and selected-token checks, not semantic scoring."""

import re

from benchmarks.asr_accuracy import edit_counts, tokens


def normalized(text: str) -> list[str]:
    text = text.casefold().replace("’", "'")
    text = re.sub(r"\bdon't\b", "do not", text)
    text = re.sub(r"€\s*(\d+)\b", r"\1 euros", text)
    text = re.sub(r"(?<=\d)\s*%", " percent", text)
    numbers = {"thirteen": "13", "thirty": "30", "fifteen": "15", "fifty": "50"}
    return [numbers.get(word, word) for word in tokens(text)]


def score(case: dict, hypothesis: str) -> dict:
    reference, heard = normalized(case["text"]), normalized(hypothesis)
    expected = normalized(case["critical"])
    vocabulary = set(expected)
    select = lambda sequence: [word for word in sequence if word in vocabulary or word.isdecimal()]
    if select(reference) != expected:
        raise ValueError("Fixture critical sequence does not match reference")
    critical = select(heard)
    return {"literal": edit_counts(tokens(case["text"]), tokens(hypothesis)),
            "format_normalized": edit_counts(reference, heard),
            "selected_tokens_preserved": critical == expected,
            "selected_tokens_heard": critical}
