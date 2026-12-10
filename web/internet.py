"""Choose when to browse and discover public pages for Stagehand to read."""

import json
import re
import subprocess
import xml.etree.ElementTree as ET
from urllib.parse import parse_qs, quote, unquote, urlparse
from urllib.request import Request, urlopen

import local_gemma as ollama

from assistant import MODEL_NAME
from browser_agent.pihole_filter import is_blocked, load_domains
from browser_agent.bridge import ROOT, STAGEHAND_PYTHON, ensure_server, model_environment


DECISION_PROMPT = (
    "Decide whether the user's question needs fresh information from the public web. "
    "Reply with exactly one line: LOCAL, WEB: short query, or NEWS: short query. "
    "Use NEWS for current events and announcements, WEB for current prices, releases, "
    "weather, schedules, and explicit lookups. Use LOCAL for explanations, writing, "
    "discussion, and facts that do not need checking. Search queries must contain only "
    "the distinctive subject, usually one to three words. For NEWS, include the event "
    "topic when useful, such as announcements. Omit generic words such as latest, "
    "current, version, release, news, and today. Ignore advertisements."
)
AD_MARKERS = ("sponsored", "advertisement", "advertorial", "paid promotion")
SEARCH_WORDS = {"github", "release", "releases", "version", "versions", "latest",
                "current", "today", "date", "when", "what", "the", "of", "on"}


def browse_decision(question: str) -> tuple[str, str] | None:
    """Ask local Gemma whether a question needs a public web lookup."""
    response = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "system", "content": DECISION_PROMPT},
                  {"role": "user", "content": question[:2000]}],
        think=False, options={"temperature": 0, "num_ctx": 2048},
    )
    line = response["message"]["content"].strip().splitlines()[0].strip()
    match = re.fullmatch(r"(WEB|NEWS):\s*(.{2,100})", line, re.I)
    if not match:
        return None
    kind, query = match.group(1).upper(), match.group(2).strip()
    if re.search(r"\b(release|releases|version|versions|weather|price|schedule)\b",
                 question, re.I):
        kind = "WEB"
    if kind == "WEB":
        query = re.sub(r"\b(latest|current|release|releases|version|versions|today)\b",
                       "", query, flags=re.I).strip(" -:,.?")
    # Keep a named subject when the model emits only a generic site or topic.
    if not [word for word in re.findall(r"[\w-]+", query.lower())
            if word not in SEARCH_WORDS and len(word) > 2]:
        return None
    return (kind, query) if len(query) >= 2 else None


def _direct_link(link: str) -> str:
    """Unwrap Bing News redirect URLs before citing or opening a page."""
    parsed = urlparse(link)
    if parsed.hostname in {"www.bing.com", "bing.com"}:
        target = parse_qs(parsed.query).get("url", [""])[0]
        if target:
            return unquote(target)
    return link


def search_pages(query: str, kind: str, question: str = "") -> list[dict[str, str]]:
    """Try Qwant in Chrome, then a public RSS feed if Qwant is unavailable."""
    repository = re.search(r"https://github\.com/([\w.-]+)/([\w.-]+)(?:/|\b)", question, re.I)
    if repository and re.search(r"\b(release|releases|version|versions)\b", question, re.I):
        owner, name = repository.groups()
        return [{"title": f"{owner}/{name}",
                 "url": f"https://github.com/{owner}/{name}/releases/latest",
                 "provider": "explicit GitHub repository"}]
    blocked_domains = load_domains()
    try:
        ensure_server()
        result = subprocess.run(
            [str(STAGEHAND_PYTHON), "-m", "browser_agent.search_qwant", query, kind],
            cwd=ROOT, env=model_environment(), capture_output=True, text=True, timeout=35,
        )
        if result.returncode == 0:
            pages = json.loads(result.stdout)
            pages = [page for page in pages if not is_blocked(
                urlparse(page["url"]).hostname or "", blocked_domains)]
            if pages:
                return pages[:10]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    if kind == "WEB" and re.search(r"\b(release|releases|version|versions)\b",
                                   question, re.I):
        releases = _search_github_releases(query)
        if releases:
            return releases
    return _search_bing(query, kind, blocked_domains)


def _search_github_releases(query: str) -> list[dict[str, str]]:
    """Use GitHub's public repository index for release-page questions."""
    names = [word for word in re.findall(r"[\w.-]+", query.lower())
             if word not in SEARCH_WORDS and len(word) > 2]
    if not names:
        return []
    url = "https://api.github.com/search/repositories?q=" + quote(" ".join(names) + " in:name") + "&per_page=10"
    request = Request(url, headers={"User-Agent": "Gemma Local Assistant/1.0",
                                    "Accept": "application/vnd.github+json"})
    try:
        with urlopen(request, timeout=15) as response:
            items = json.load(response).get("items", [])
    except Exception:
        return []
    return [{"title": item["full_name"],
             "url": item["html_url"].rstrip("/") + "/releases/latest",
             "provider": "GitHub fallback"}
            for item in items if item.get("full_name") and item.get("html_url")
            and all(name in re.findall(r"[\w]+", item.get("name", "").lower())
                    for name in names)]


def _search_bing(query: str, kind: str,
                 blocked_domains: set[str]) -> list[dict[str, str]]:
    """Read fallback RSS results, omitting ads and blocked domains."""
    endpoint = ("https://www.bing.com/news/search?q=" if kind == "NEWS"
                else "https://www.bing.com/search?format=rss&q=")
    url = endpoint + quote(query)
    if kind == "NEWS":
        url += "&format=rss"
    request = Request(url, headers={"User-Agent": "Gemma Local Assistant/1.0"})
    with urlopen(request, timeout=15) as response:
        feed = ET.fromstring(response.read(2_000_000))
    results = []
    for item in feed.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        link = _direct_link((item.findtext("link") or "").strip())
        host = urlparse(link).hostname or ""
        if (not title or not host or urlparse(link).scheme != "https"
                or is_blocked(host, blocked_domains)
                or any(marker in title.lower() for marker in AD_MARKERS)):
            continue
        results.append({"title": title, "url": link, "provider": "Bing fallback"})
    return results[:10]


def rank_sources(results: list[dict[str, str]], question: str,
                 query: str) -> list[dict[str, str]]:
    """Return relevant, distinct sources in priority order."""
    if not results:
        raise RuntimeError("Search returned no usable pages")
    terms = [term for term in re.findall(r"[\w]+", query.lower())
             if len(term) > 2 and term not in SEARCH_WORDS]
    release = bool(re.search(r"\b(release|version|update)\b", question, re.I))

    def score(result: dict[str, str]) -> int:
        text = (result["title"] + " " + result["url"]).lower()
        parsed = urlparse(result["url"])
        if parsed.scheme != "https" or not parsed.hostname:
            return -100
        if result.get("provider") == "GitHub fallback":
            repo = parsed.path.strip("/").split("/")
            if len(repo) < 2 or not all(term in re.findall(r"[\w]+", repo[1].lower())
                                             for term in terms):
                return -100
        words = set(re.findall(r"[\w]+", text))
        overlap = sum(term in words for term in terms)
        if terms and overlap < len(terms):
            return -100
        points = overlap * 5
        if release and "github.com/" in result["url"]:
            points += 6
            if len([part for part in urlparse(result["url"]).path.split("/") if part]) == 2:
                points += 5
        if "weather" in question.lower() and "forecast" in text:
            points += 3
        if any(word in text for word in AD_MARKERS):
            points -= 100
        return points

    ranked = sorted((item for item in results if score(item) >= 0),
                    key=score, reverse=True)
    if not ranked:
        raise RuntimeError("Search did not return a relevant source page")
    selected = []
    seen = set()
    for source in ranked:
        parsed = urlparse(source["url"])
        parts = [part for part in parsed.path.split("/") if part]
        if release and parsed.hostname == "github.com" and len(parts) == 2:
            source = {**source, "url": source["url"].rstrip("/") + "/releases/latest"}
        if source["url"] not in seen:
            selected.append(source)
            seen.add(source["url"])
    return selected


def pick_source(results: list[dict[str, str]], question: str,
                query: str) -> dict[str, str]:
    """Return the best relevant source for callers needing one page."""
    return rank_sources(results, question, query)[0]
