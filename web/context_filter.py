"""Keep old document work out of unrelated chat turns."""

import re


DAMA_TOPIC = re.compile(r"\bDAMA\b|Document and Content Management|sections?\s+131", re.I)
FOLLOWUP = re.compile(r"^(?:and\b|also\b|what about\b|tell me more\b|why\??$|how so\??$|explain (?:that|this)\b|can you elaborate\b|continue\??$)", re.I)
OLD_TASK_STATUS = re.compile(r"\b(?:last update|last recorded progress)\b.*\b(?:no work|heartbeat|stopped|done|progress)\b|\bno work is currently recorded as running\b", re.I | re.S)
NEW_TOPIC = re.compile(r"\b(?:bookkeep\w*|spreadsheet|workbook|excel|financ\w*|mail|email|calendar|image|drawing)\b", re.I)


def relevant_history(prompt: str, history: list[dict], path: str | None = None) -> list[dict]:
    """Retain DAMA context for explicit DAMA questions and clear follow-ups only."""
    if DAMA_TOPIC.search(prompt) or (path and DAMA_TOPIC.search(path)) or (FOLLOWUP.match(prompt.strip()) and not NEW_TOPIC.search(prompt)):
        return history
    result = []
    for item in history:
        if not isinstance(item, dict) or not isinstance(item.get("content"), str):
            continue
        content = item["content"]
        if DAMA_TOPIC.search(content) or OLD_TASK_STATUS.search(content):
            continue
        result.append(item)
    return result
