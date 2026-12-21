"""Optional private writing preferences; sample content is never shipped in Git."""

from pathlib import Path
import re

SKILL_PATH=Path(__file__).parent/'skills/personal-writing/SKILL.md'
WRITING=re.compile(r'\b(?:rewrite|draft|compose)\b|\bmy (?:writing )?(?:style|voice)\b|'
    r'\b(?:write|edit|revise|update)\b.{0,100}\b(?:readme|article|guide|post|email|letter|'
    r'document|paragraph|text|introduction|proposal|report|blog|message)\b',re.I|re.S)


def writing_instructions(prompt: str) -> str:
    """Use owner-provided guidance only for writing requests, with a bounded prompt."""
    if not WRITING.search(prompt):
        return ''
    try:
        with SKILL_PATH.open(encoding='utf-8') as stream:
            content=stream.read(8001)
    except FileNotFoundError:
        return ''
    if len(content)>8000:
        raise ValueError('Private writing skill exceeds8000characters; shorten the skill first')
    if content.startswith('---'):
        content=content.split('---',2)[-1]
    return content.strip()
