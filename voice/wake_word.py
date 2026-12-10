"""Recognize the optional spoken activation phrase."""

import re
from typing import Optional


WAKE_PHRASE = re.compile(r"^\s*hey[\s,]+gemma\b[\s,.:;!?-]*", re.IGNORECASE)


def command_after_wake(text: str) -> Optional[str]:
    """Return the command after 'Hey Gemma', or None if it was absent."""
    match = WAKE_PHRASE.match(text)
    if match is None:
        return None
    return text[match.end():].strip()


def command_in_window(text: str, now: float, active_until: float) -> Optional[str]:
    """Accept a wake phrase, or a follow-up during the active conversation."""
    wake_command = command_after_wake(text)
    if wake_command is not None:
        return wake_command
    return text if now <= active_until else None
