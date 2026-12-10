"""Load Gemma's local bookkeeping review instructions when relevant."""

from pathlib import Path
import re


SKILL_PATH = Path(__file__).parent / "skills" / "bookkeeping-review" / "SKILL.md"
BOOKKEEPING_INTENT = re.compile(
    r"\b(?:bookkeep(?:ing|er)?|reconcil(?:e|iation)|general ledger|journal entr(?:y|ies)|"
    r"chart of accounts|debit(?:s)? and credit(?:s)?|categoris(?:e|ation)|categoriz(?:e|ation)|"
    r"bank statement|bank feed|uncategorised transactions?|uncategorized transactions?)\b",
    re.I,
)


def review_instructions(prompt: str) -> str:
    """Return the skill body for a bookkeeping request, otherwise no extra prompt."""
    if not BOOKKEEPING_INTENT.search(prompt):
        return ""
    content = SKILL_PATH.read_text(encoding="utf-8")
    return content.split("---", 2)[-1].strip()
