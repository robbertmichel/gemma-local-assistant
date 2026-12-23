"""Optional local prompt files; no training, permissions or remote synchronisation."""

import os
from pathlib import Path
import re

from gemma_config import ROOT, config_path, load, path_setting
from web.writing_skill import WRITING

NAMES = ('about-me.md', 'anti-ai-writing-style.md', 'my-company.md')
EXAMPLES = ROOT/'docs/personal-context'
SKILL = Path(__file__).parent/'skills/personal-context/SKILL.md'
COMPANY = re.compile(r'\b(?:company|business|clients?|customers?|team|project|strategy|roadmap|revenue)\b', re.I)


def prepare_files(directory: Path) -> None:
    """Seed private copies once; never replace the user's edits."""
    if directory.is_symlink():
        raise ValueError('Personal context directory must not be a symlink')
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in NAMES:
        target = directory/name
        if target.is_symlink():
            raise ValueError('Personal context files must not be symlinks')
        if target.exists():
            continue
        text = (EXAMPLES/name.replace('.md', '.example.md')).read_text(encoding='utf-8')
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            stream.write(text)


def context_instructions(prompt: str) -> str:
    config = load(config_path())
    if not config.getboolean('personal_context', 'enabled'):
        return ''
    directory = path_setting('personal_context', 'directory')
    if directory.is_symlink():
        raise ValueError('Personal context directory must not be a symlink')
    selected = [NAMES[0]]
    if WRITING.search(prompt):
        selected.append(NAMES[1])
    if COMPANY.search(prompt):
        selected.append(NAMES[2])
    parts = []
    for name in selected:
        path = directory/name
        if path.is_symlink():
            raise ValueError('Personal context files must not be symlinks')
        try:
            with path.open(encoding='utf-8') as stream:
                text = stream.read(1001)
        except FileNotFoundError:
            continue
        if len(text) > 1000:
            raise ValueError(f'Shorten {name} to 1,000 characters or disable personal context')
        text = re.sub(r'<!--.*?(?:-->|$)', '', text, flags=re.S).strip()
        if text:
            parts.append(name+':\n'+text)
    if not parts:
        return ''
    with SKILL.open(encoding='utf-8') as stream:
        skill = stream.read(1001)
    if len(skill) > 1000:
        raise ValueError('Personal context skill exceeds its prompt budget')
    return skill+'\n\n'+'\n\n'.join(parts)


if __name__ == '__main__':
    prepare_files(path_setting('personal_context', 'directory'))
    print('Private context files prepared; existing edits preserved. Fill them before enabling in gemma.ini.')
