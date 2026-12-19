"""Stream DOCX paragraphs while preserving the original XML traversal order."""

from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

NS = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def paragraphs(source):
    parents, active, ready = [], [], {}
    assigned = emitted = 0
    for event, node in ElementTree.iterparse(source, events=('start', 'end')):
        if event == 'start':
            parents.append(node)
            if node.tag == NS+'p' and len(parents) > 1:
                active.append((assigned, [])); assigned += 1
            continue
        if node.tag == NS+'t':
            for _, pieces in active:
                pieces.append(node.text or '')
        if node.tag == NS+'p' and len(parents) > 1:
            index, pieces = active.pop()
            ready[index] = ''.join(pieces)
            # Nested paragraphs must follow their containing paragraph, as
            # findall('.//p') did, rather than the parser's end-event order.
            while emitted in ready:
                yield ready.pop(emitted)
                emitted += 1
        if len(parents) > 1:
            parents[-2].remove(node)
        node.clear(); parents.pop()


def read_docx(file: Path, limit: int | None) -> str:
    with ZipFile(file) as archive, archive.open('word/document.xml') as source:
        items = paragraphs(source)
        if limit is None or limit < 0:
            content = '\n'.join(items).strip()
            if not content:
                raise ValueError('No readable text found in this file')
            if limit is not None and len(content) > limit:
                return content[:limit]+f'\n[Document truncated at {limit:,} characters]'
            return content
        parts = []
        total = retained = trimmed = 0
        first = True
        started = False
        for paragraph in items:
            chunk = ('' if first else '\n')+paragraph
            first = False
            if not started:
                chunk = chunk.lstrip()
                if not chunk:
                    continue
                started = True
            meaningful = chunk.rstrip()
            if meaningful:
                trimmed = total+len(meaningful)
            if retained < limit:
                prefix = chunk[:limit-retained]
                parts.append(prefix); retained += len(prefix)
            total += len(chunk)
        if not started:
            raise ValueError('No readable text found in this file')
        content = ''.join(parts)
        if trimmed > limit:
            return content+f'\n[Document truncated at {limit:,} characters]'
        return content.rstrip()
