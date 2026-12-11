"""Keep old document work out of unrelated chat turns."""

import re


FOLLOWUP_REFERENCE = (
    "In a follow-up, assume 'that' refers to your immediately previous answer, or the "
    "relevant part of it. Short replies such as 'let’s do that', 'do it', 'ok', 'confirmed', "
    "and 'approved' also refer to your immediately previous message. If you proposed one "
    "clear action or asked for confirmation, interpret the reply in that context. If your "
    "message only gave information, treat a short acknowledgment as acknowledgment. If "
    "you offered several options and the user has not selected one, ask which they mean. "
    "Follow the user's wording if it clearly points to a different message or subject."
)


DAMA_TOPIC = re.compile(r"\bDAMA\b|Document and Content Management|sections?\s+131", re.I)
FOLLOWUP = re.compile(
    r"^(?:and\b|also\b|what about\b|tell me more\b|why\??$|how so\??$|"
    r"explain (?:that|this)\b|can you elaborate\b|continue\??$|"
    r"(?:summarize|translate|rewrite|check|verify) that\b|"
    r"(?:let['’]s do that|do it|ok(?:ay)?|confirmed|approved)[.!?]*$)",
    re.I,
)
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
