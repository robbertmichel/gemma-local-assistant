"""Hide Pi-hole default-list ad domains before Stagehand reads a page."""

import json
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen


LIST_URL = "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts"
LIST_FILE = Path(__file__).resolve().parent / "data" / "pihole-default-hosts.txt"
REFRESH_SECONDS = 30 * 24 * 60 * 60
DOMAIN = re.compile(r"^[a-z0-9][a-z0-9.-]*[a-z0-9]$")


def update_filter_list(force: bool = False) -> bool:
    """Refresh the cached list monthly; retain the old copy on failure."""
    if (not force and LIST_FILE.exists()
            and time.time() - LIST_FILE.stat().st_mtime < REFRESH_SECONDS):
        return False
    request = Request(LIST_URL, headers={"User-Agent": "Gemma Local Assistant/1.0"})
    with urlopen(request, timeout=15) as response:
        content = response.read(10_000_000)
    if len(content) < 100_000 or b"0.0.0.0" not in content:
        raise RuntimeError("Downloaded Pi-hole hosts list was incomplete")
    LIST_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = LIST_FILE.with_suffix(".tmp")
    temporary.write_bytes(content)
    temporary.replace(LIST_FILE)
    return True


def load_domains() -> set[str]:
    """Use a local snapshot, refreshing it monthly when a connection is available."""
    try:
        update_filter_list()
    except Exception:
        if not LIST_FILE.exists():
            raise RuntimeError("Pi-hole filter list is unavailable")
    domains = set()
    with LIST_FILE.open(errors="replace") as source:
        for physical_line in source:
            # Preserve splitlines' handling of Unicode separators without
            # retaining the full file and its complete list of lines.
            for line in physical_line.splitlines():
                parts = line.split("#", 1)[0].split()
                if len(parts) < 2 or parts[0] not in {"0.0.0.0", "127.0.0.1"}:
                    continue
                for alias in parts[1:]:
                    domain = alias.lower()
                    if DOMAIN.fullmatch(domain):
                        domains.add(domain)
    domains.discard("localhost")
    return domains


def is_blocked(hostname: str, domains: set[str]) -> bool:
    """Match a listed domain and its subdomains, as a DNS blocklist would."""
    hostname = hostname.lower().rstrip(".")
    labels = hostname.split(".")
    return any(".".join(labels[index:]) in domains for index in range(len(labels)))


async def filter_page(page, domains: set[str]) -> int:
    """Remove blocked embeds and marked advertisements from the page DOM."""
    hosts = await page.evaluate("""Array.from(new Set(Array.from(
      document.querySelectorAll('[src],[href],[data-src],[action]'))
      .flatMap(el => ['src','href','data-src','action'].map(key => {
        const value = el.getAttribute(key);
        try { return value ? new URL(value, location.href).hostname : ''; }
        catch { return ''; }
      })).filter(Boolean)))""")
    blocked = sorted(host for host in hosts if is_blocked(host, domains))
    script = """(() => {
      const blocked = new Set(BLOCKED_HOSTS);
      let removed = 0;
      for (const el of document.querySelectorAll('[src],[href],[data-src],[action]')) {
        const urls = ['src','href','data-src','action'].map(k => el.getAttribute(k)).filter(Boolean);
        if (urls.some(value => { try { return blocked.has(new URL(value, location.href).hostname); }
          catch { return false; } })) { el.remove(); removed++; }
      }
      for (const el of document.querySelectorAll(
        '[aria-label*="advertisement" i],[data-ad],[id^="google_ads"],.ad,.advertisement,.sponsored')) {
        el.remove(); removed++;
      }
      return removed;
    })()""".replace("BLOCKED_HOSTS", json.dumps(blocked))
    return await page.evaluate(script)


if __name__ == "__main__":
    update_filter_list(force=True)
    print(f"Updated Pi-hole hosts list: {len(load_domains())} blocked domains")
