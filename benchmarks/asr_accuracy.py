"""Transcript-free edit counts; optional formatting rules for the owner script."""

import re
import unicodedata


def tokens(text: str, *, script_formats: bool = False) -> list[str]:
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    if script_formats:
        # Deliberately finite: these rules apply only to owner-english-reference.txt.
        text = re.sub(r"€\s*17[.,]50\b", "seventeen euros and fifty cents", text)
        for symbol, currency in (("€", "euros"), ("$", "dollars")):
            text = re.sub(re.escape(symbol)+r"\s*(\d+(?:[.,]\d+)?)",
                          lambda m: m[1]+" "+currency, text)
        text = re.sub(r"\b(?:9[:.]15|915)\b", "nine fifteen", text)
        text = re.sub(r"(?<=\d)\s*%", " percent", text)
        numbers = {"2": "two", "3": "three", "9": "nine", "13": "thirteen",
                   "15": "fifteen", "17": "seventeen", "30": "thirty",
                   "40": "forty", "50": "fifty"}
        text = re.sub(r"\b(?:2|3|9|13|15|17|30|40|50)\b", lambda m: numbers[m[0]], text)
    return re.findall(r"\w+(?:'\w+)*", text)


def edit_counts(reference: list[str], hypothesis: list[str]) -> dict:
    """Levenshtein counts in O(hypothesis words) memory; no text in result.

    Equal-distance ties prefer substitution, then deletion, then insertion.
    WER can exceed one when insertions exceed the reference word count.
    """
    if not reference:
        raise ValueError("An accuracy reference must contain words")
    previous = [(index, 0, 0, index) for index in range(len(hypothesis)+1)]
    for i, expected in enumerate(reference, 1):
        current = [(i, 0, i, 0)]
        for j, heard in enumerate(hypothesis, 1):
            if expected == heard:
                current.append(previous[j-1])
                continue
            dist, sub, delete, insert = previous[j-1]
            substitution = (dist+1, sub+1, delete, insert)
            dist, sub, delete, insert = previous[j]
            deletion = (dist+1, sub, delete+1, insert)
            dist, sub, delete, insert = current[j-1]
            insertion = (dist+1, sub, delete, insert+1)
            current.append(min((substitution, deletion, insertion), key=lambda x: x[0]))
        previous = current
    distance, substitutions, deletions, insertions = previous[-1]
    return {"reference_words": len(reference), "hypothesis_words": len(hypothesis),
            "substitutions": substitutions, "deletions": deletions,
            "insertions": insertions, "word_errors": distance,
            "wer": round(distance/len(reference), 6)}


def assess(reference: str, hypothesis: str, *, script_formats: bool = False) -> dict:
    result = {"literal": edit_counts(tokens(reference), tokens(hypothesis))}
    if script_formats:
        result["script_format_normalized"] = edit_counts(
            tokens(reference, script_formats=True), tokens(hypothesis, script_formats=True))
    return result
