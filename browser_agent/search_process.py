"""Run Google extraction with the same owned-browser cleanup as page reading."""

import json
import os
import subprocess
from urllib.parse import urlparse

from browser_agent.ownership import browser_environment
from browser_agent.pihole_filter import is_blocked
from browser_agent.process import run_agent


def unique_fields(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('Duplicate search result field')
        value[key] = item
    return value


def google(python, root, query, kind, blocked_domains):
    if type(query) is not str or not query.strip() or type(kind) is not str or kind not in {'WEB', 'NEWS'}:
        return []
    # Cleanup runs outside the fallback handler: uncertain ownership must surface.
    with browser_environment(os.environ) as environment:
        try:
            result = run_agent([str(python), '-m', 'browser_agent.search_google', '--', query, kind],
                               cwd=root, env=environment, timeout=15)
            if result.returncode:
                return []
            rows = json.loads(result.stdout, object_pairs_hook=unique_fields)
            if type(rows) is not list or len(rows) > 10:
                return []
            accepted = []
            for row in rows:
                if (type(row) is not dict or set(row) != {'title', 'url', 'provider'}
                        or any(type(row[key]) is not str or not row[key].strip() for key in row)
                        or row['provider'] != 'Google'):
                    return []
                url = urlparse(row['url'])
                if url.scheme != 'https' or not url.hostname:
                    return []
                if not is_blocked(url.hostname, blocked_domains):
                    accepted.append(row)
            return accepted
        except (OSError, ValueError, subprocess.SubprocessError):
            return []
