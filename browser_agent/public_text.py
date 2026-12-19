"""Bound retained static-page text without changing the existing HTML policy."""

from html.parser import HTMLParser


class PublicText(HTMLParser):
    def __init__(self, limit: int = 18000):
        super().__init__()
        if limit < 0:
            raise ValueError('Text limit must be nonnegative')
        self.limit = limit
        self.parts: list[str] = []
        self.retained = self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style', 'nav', 'footer'}:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in {'script', 'style', 'nav', 'footer'}:
            self.skip = max(0, self.skip-1)

    def handle_data(self, data):
        if self.skip or self.retained >= self.limit:
            return
        value = data.strip()
        if value:
            chunk = ('\n' if self.parts else '')+value
            prefix = chunk[:self.limit-self.retained]
            self.parts.append(prefix)
            self.retained += len(prefix)


def extract_public_text(html: str, limit: int = 18000) -> str:
    parser = PublicText(limit)
    parser.feed(html)
    return ''.join(parser.parts)
