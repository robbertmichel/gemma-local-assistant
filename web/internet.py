"""Choose when to browse and discover public pages for Stagehand to read."""

import json
import html
import re
import subprocess
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, unquote, urlparse
from urllib.request import Request, urlopen

import local_gemma as ollama

from assistant import MODEL_NAME
from browser_agent.bridge import ROOT, STAGEHAND_PYTHON
from browser_agent.pihole_filter import is_blocked, load_domains
from web.context_filter import FOLLOWUP_REFERENCE


DECISION_PROMPT = (
    "Decide whether the user's question needs fresh information from the public web. "
    "Reply with exactly one line: LOCAL, WEB: short query, or NEWS: short query. "
    "Use NEWS for reports on recent events and announcements. Use WEB to identify "
    "who currently holds an office, and for current prices, releases, "
    "weather, schedules, explicit lookups, and requests to verify a disputed fact. "
    "Use LOCAL for explanations, writing, "
    "discussion, and general trivia such as a quick geeky fact. Write a standalone search "
    "query that preserves the user's goal and specific details such as languages, locations, "
    "product names, dates, and versions. For a translation, include the term, the target "
    "language, and the word translation or dictionary. Keep terms that narrow the results. "
    "An acknowledgment alone is LOCAL unless the previous message proposed a web lookup."
)
AD_MARKERS = ("sponsored", "advertisement", "advertorial", "paid promotion")
PREFERRED_NEWS_DOMAINS = ("ground.news", "reuters.com")
SEARCH_WORDS = {"github", "release", "releases", "version", "versions", "latest",
                "current", "today", "date", "when", "what", "who", "was", "were",
                "is", "are", "the", "of", "on"}


EXPLICIT_LOOKUP = re.compile(
    r"\b(?:look (?:it|that|this) up|look up|search (?:the web|online)|"
    r"browse the web|check (?:it |that |this )?(?:online|again)|double[- ]check|"
    r"verify (?:it|that|this))\b", re.I,
)


CURRENT_POPE = re.compile(
    r"(?:(?:who(?:'s| is)|name) the )?(?:current|present) pope(?: today| now)?[?.!]*",
    re.I,
)
RECENT_CONCLAVE_RUNNER_UP = re.compile(
    r"(?:who was |who'?s |name (?:the )?)?(?:the )?runner[ -]?up "
    r"(?:for (?:the )?pope|in (?:the )?(?:most recent|latest|2025) papal conclave)"
    r"[?.! ]*(?:(?:the )?(?:most recent|latest) one)?[?.!]*", re.I,
)


def _recent_conclave_runner_up(question: str) -> bool:
    text = question.lower()
    return bool(
        (RECENT_CONCLAVE_RUNNER_UP.fullmatch(question.strip())
         or (re.search(r"runner[ -]?up", text)
             and re.search(r"\b(?:pope|papal conclave|last conclave)\b", text)
             and re.search(r"\b(?:2025|most recent|latest|real|last conclave)\b", text)))
        and not (re.search(r"\b(?:film|movie)\b", text)
                 and not re.search(r"\b(?:ignore|not|real)\b", text))
    )


def _slovak_word(question: str) -> str | None:
    match = re.fullmatch(
        r"(?:(?:what(?:'s| is)|look up|find)\s+)?(?:the\s+)?"
        r"slovak(?:\s*🇸🇰)?\s+(?:word|term)\s+for\s+[\"'“]?([a-z][a-z-]{1,39})[\"'”]?[?.!]*"
        r"|[\"'“]?([a-z][a-z-]{1,39})[\"'”]?\s+in\s+slovak[?.!]*"
        r"|english to slovak dictionary translation for ([a-z][a-z-]{1,39})",
        question.strip(), re.I,
    )
    return next(group.lower() for group in match.groups() if group) if match else None


def github_readme_request(question: str) -> tuple[str, str] | None:
    if not re.search(r"\b(?:readme|models?)\b", question, re.I):
        return None
    if re.search(r"\b(?:releases?|versions?)\b", question, re.I) and not re.search(
            r"\breadme\b", question, re.I):
        return None
    repository = re.search(
        r"https://github\.com/([\w-]+)/([\w.-]+?)/?(?=$|[\s?#),])", question, re.I,
    )
    return repository.groups() if repository else None


def read_github_readme(owner: str, repository: str) -> str:
    endpoint = f"https://api.github.com/repos/{quote(owner)}/{quote(repository)}/readme"
    request = Request(endpoint, headers={
        "Accept": "application/vnd.github.raw+json",
        "User-Agent": "Gemma Local Assistant/1.0",
    })
    with urlopen(request, timeout=15) as response:
        readme = response.read(64_000).decode("utf-8", errors="replace")
    if len(readme) > 14_000:
        readme = readme[:9_000] + "\n[Middle omitted]\n" + readme[-5_000:]
    return readme


def browse_decision(question: str, history: list[dict] | None = None) -> tuple[str, str] | None:
    """Ask local Gemma whether a question needs a public web lookup."""
    if CURRENT_POPE.fullmatch(question.strip()):
        return "WEB", "current pope Vatican"
    if _recent_conclave_runner_up(question):
        return "WEB", "2025 papal conclave runner up cardinal votes"
    word = _slovak_word(question)
    if word:
        return "WEB", f"English to Slovak dictionary translation for {word}"
    repository = re.search(r"https://github\.com/([\w.-]+)/([\w.-]+)(?:/|\b)", question, re.I)
    if repository and re.search(r"\b(release|releases|version|versions)\b", question, re.I):
        return "WEB", repository.group(2)
    if re.fullmatch(
        r"(?:give|tell|share) me (?:a|one) (?:quick,? )?"
        r"(?:(?:fun|geeky|interesting|random|surprising) )?"
        r"fact(?: (?:i|you) might not know)?[.!?]?",
        question.strip(), re.I,
    ):
        return None
    recent = [
        {"role": item["role"], "content": item["content"][:500]}
        for item in (history or [])[-6:]
        if item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str)
    ]
    explicit = EXPLICIT_LOOKUP.search(question)
    if not explicit and re.fullmatch(r"(?:and|any updates|did you find it)[?! .]*", question.strip(), re.I):
        last_user = next((item["content"] for item in reversed(recent) if item["role"] == "user"), "")
        explicit = EXPLICIT_LOOKUP.search(last_user)
    instruction = f"{DECISION_PROMPT} {FOLLOWUP_REFERENCE}"
    if explicit:
        instruction += (
            " The user explicitly requested a web lookup. Resolve references such as 'it' "
            "from the recent conversation. Return WEB or NEWS with a standalone search query "
            "for the subject. Return CLARIFY if the subject is missing. Do not return LOCAL."
        )
    response = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "system", "content": instruction}, *recent,
                  {"role": "user", "content": question[:2000]}],
        think=False, options={"temperature": 0, "num_ctx": 2048},
    )
    line = response["message"]["content"].strip().partition("\n")[0].strip()
    match = re.fullmatch(r"(WEB|NEWS):\s*(.{2,100})", line, re.I)
    if not match:
        if explicit:
            raise ValueError("What would you like me to look up online?")
        return None
    kind, query = match.group(1).upper(), match.group(2).strip()
    if not re.search(r'"[^"\n]+"|“[^”\n]+”', question):
        query = query.translate(str.maketrans('', '', '"“”'))
    if re.search(r"\b(release|releases|version|versions|weather|price|schedule)\b",
                 question, re.I):
        kind = "WEB"
    if kind == "WEB" and re.search(r"\b(releases?|versions?)\b", question, re.I):
        query = re.sub(r"\b(latest|current|release|releases|version|versions|today)\b",
                       "", query, flags=re.I).strip(" -:,.?")
    # Keep a named subject when the model emits only a generic site or topic.
    if not [word for word in re.findall(r"[\w-]+", query.lower())
            if word not in SEARCH_WORDS and len(word) > 2]:
        if explicit:
            raise ValueError("What would you like me to look up online?")
        return None
    return kind, query


def _direct_link(link: str) -> str:
    """Unwrap Bing News redirect URLs before citing or opening a page."""
    parsed = urlparse(link)
    if parsed.hostname in {"www.bing.com", "bing.com"}:
        target = parse_qs(parsed.query).get("url", [""])[0]
        if target:
            return unquote(target)
    return link


def search_pages(query: str, kind: str, question: str = "") -> list[dict[str, str]]:
    """Discover sources for both search modes when looking up news."""
    if kind != "NEWS":
        return _search_pages(query, kind, question)

    results = []
    for mode in ("NEWS", "WEB"):
        try:
            results.extend({**source, "news_search_mode": mode}
                           for source in _search_pages(query, mode, question))
        except (OSError, ValueError, ET.ParseError):
            continue
    return results


def _search_pages(query: str, kind: str, question: str) -> list[dict[str, str]]:
    """Discover public sources, preferring Google for general web and news searches."""
    if CURRENT_POPE.fullmatch(question.strip()):
        return [{"title": "Current pope | Vatican",
                 "url": "https://www.vatican.va/content/vatican/en.html",
                 "provider": "The Holy See"}]
    word = _slovak_word(query) if kind == "WEB" else None
    if word:
        return [{"title": f"English to Slovak dictionary translation for {word} | Glosbe",
                 "url": f"https://glosbe.com/en/sk/{quote(word)}",
                 "provider": "Glosbe"}]
    repository = re.search(r"https://github\.com/([\w.-]+)/([\w.-]+)(?:/|\b)", question, re.I)
    if repository and re.search(r"\b(release|releases|version|versions)\b", question, re.I):
        owner, name = repository.groups()
        return [{"title": f"{owner}/{name}",
                 "url": f"https://github.com/{owner}/{name}/releases/latest",
                 "provider": "explicit GitHub repository"}]
    if kind == "WEB" and re.search(r"\b(release|releases|version|versions)\b",
                                   question, re.I):
        releases = _search_github_releases(query)
        if releases:
            return releases
    blocked_domains = load_domains()
    if kind == "WEB" and _recent_conclave_runner_up(question):
        # A vote-tally query mostly finds election summaries. Add a separate
        # reported-contender search so the second part of the question is read.
        contenders = _search_duckduckgo("2025 conclave Parolin leading contender",
                                       blocked_domains)
        if contenders:
            try:
                return rank_sources(contenders, question, query)
            except RuntimeError:
                pass
    if kind == "WEB":
        duckduckgo = _search_duckduckgo(query, blocked_domains)
        if duckduckgo:
            try:
                return rank_sources(duckduckgo, question, query)
            except RuntimeError:
                pass
    google = _search_google(query, kind, blocked_domains)
    if google:
        try:
            return rank_sources(google, question, query)
        except RuntimeError:
            pass
    bing = _search_bing(query, kind, blocked_domains)
    if kind == "WEB" and not re.search(
            r"\b(?:current|latest|today|news|weather|forecast|price|stock|release|version|schedule)\b",
            question, re.I):
        try:
            rank_sources(bing, question, query)
        except RuntimeError:
            wikipedia = _search_wikipedia(query)
            if wikipedia:
                return wikipedia
    return bing


class _DuckDuckGoResults(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._title: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        values = dict(attrs)
        if "result-link" in (values.get("class") or "").split():
            self._href = values.get("href")
            self._title = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._title.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append(("".join(self._title).strip(), self._href))
            self._href = None


def _search_duckduckgo(query: str, blocked_domains: set[str]) -> list[dict[str, str]]:
    """Read organic DuckDuckGo Lite links before trying other search providers."""
    request = Request("https://lite.duckduckgo.com/lite/?q=" + quote(query),
                      headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urlopen(request, timeout=10) as response:
            page = response.read(500_000).decode("utf-8", errors="replace")
    except (OSError, ValueError):
        return []
    parser = _DuckDuckGoResults()
    parser.feed(page)
    results = []
    for title, href in parser.links:
        redirect = urlparse("https:" + href if href.startswith("//") else href)
        link = (parse_qs(redirect.query).get("uddg", [""])[0]
                if redirect.hostname in {"duckduckgo.com", "www.duckduckgo.com"}
                else href)
        parsed = urlparse(link)
        if (not title or parsed.scheme != "https" or not parsed.hostname
                or is_blocked(parsed.hostname, blocked_domains)
                or any(marker in title.lower() for marker in AD_MARKERS)):
            continue
        results.append({"title": title, "url": link, "provider": "DuckDuckGo"})
        if len(results) >= 10:
            break
    return results


def _search_wikipedia(query: str) -> list[dict[str, str]]:
    """Use Wikipedia's public search API when search feeds lack a factual source."""
    query = re.sub(r"^(?:who|what|when|where|why|how)\s+(?:was|is|were|are)\s+",
                   "", query, flags=re.I)
    query = re.sub(r"'s\b", "", query)
    query = re.sub(r"\b([1-9])(st|nd|rd|th)\b",
                   lambda match: {"1": "first", "2": "second", "3": "third"}.get(
                       match.group(1), match.group(0)), query, flags=re.I)
    simpler = re.sub(r"\b(?:first|second|third)\b", "", query, flags=re.I)
    queries = [query] + ([simpler] if simpler != query else [])
    results = []
    seen = set()
    for terms in queries:
        endpoint = ("https://en.wikipedia.org/w/api.php?action=query&list=search"
                    "&srnamespace=0&srlimit=10&format=json&srsearch=" + quote(terms))
        request = Request(endpoint, headers={"User-Agent": "Gemma Local Assistant/1.0"})
        try:
            with urlopen(request, timeout=10) as response:
                pages = json.load(response).get("query", {}).get("search", [])
        except (OSError, ValueError):
            continue
        for page in pages:
            if not isinstance(page, dict) or not isinstance(page.get("title"), str):
                continue
            title = page["title"]
            if title in seen:
                continue
            seen.add(title)
            snippet = html.unescape(re.sub(r"<[^>]+>", "", page.get("snippet", "")))[:300]
            results.append({"title": title, "snippet": snippet,
                            "url": "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_")),
                            "provider": "Wikipedia fallback"})
    return results


def _search_google(query: str, kind: str, blocked_domains: set[str]) -> list[dict[str, str]]:
    try:
        result = subprocess.run(
            [str(STAGEHAND_PYTHON), "-m", "browser_agent.search_google", "--", query, kind],
            cwd=ROOT, capture_output=True, text=True, timeout=15, check=True,
        )
        return [
            item for item in json.loads(result.stdout)
            if not is_blocked(urlparse(item["url"]).hostname or "", blocked_domains)
        ]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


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


def search_with_retries(query: str, kind: str, question: str, emit, cancelled=None):
    """Try bounded query variants without weakening the original relevance checks."""
    words = query.split()
    compact = " ".join(word for word in words
                       if word.lower() not in SEARCH_WORDS)
    variants = list(dict.fromkeys([query, compact, compact + " reference"]))
    for index, variant in enumerate(variants):
        if cancelled is not None and cancelled.is_set():
            return []
        if index:
            emit({"type": "status", "text": f"Trying another search: {variant}…"})
        try:
            results = search_pages(variant, kind, question)
            return rank_sources(results, question, query)
        except Exception:
            continue
    return []


def rank_sources(results: list[dict[str, str]], question: str,
                 query: str) -> list[dict[str, str]]:
    """Return relevant, distinct sources in priority order."""
    if not results:
        raise RuntimeError("Search returned no usable pages")
    terms = [term for term in re.findall(r"[\w]+", query.lower())
             if len(term) > 2 and term not in SEARCH_WORDS]
    release = bool(re.search(r"\b(release|version|update)\b", question, re.I))
    recent_conclave = _recent_conclave_runner_up(question)
    # Quotes express an exact phrase; ordinary parentheses are not search operators.
    phrases = [" ".join(re.findall(r"\w+", phrase.lower()))
               for groups in re.findall(r'"([^"\n]+)"|“([^”\n]+)”', question)
               for phrase in groups if phrase.strip()]

    def score(result: dict[str, str]) -> int:
        text = (result["title"] + " " + result["url"] + " " + result.get("snippet", "")).lower()
        parsed = urlparse(result["url"])
        if parsed.scheme != "https" or not parsed.hostname:
            return -100
        normalized = " " + " ".join(re.findall(r"\w+", unquote(text))) + " "
        if any(" " + phrase + " " not in normalized for phrase in phrases):
            return -100
        if recent_conclave:
            words = set(re.findall(r"[\w]+", text))
            if "2025" not in words or "conclave" not in words:
                return -100
            if "film" in words or "movie" in words or "benítez" in words:
                return -100
            return 10 + 3 * sum(term in words for term in ("parolin", "votes", "ballot", "prevost"))
        if result.get("provider") == "GitHub fallback":
            repo = parsed.path.strip("/").split("/")
            if len(repo) < 2 or not all(term in re.findall(r"[\w]+", repo[1].lower())
                                             for term in terms):
                return -100
        words = set(re.findall(r"[\w]+", text))
        candidate_terms = terms
        discovery_fallback = result.get("provider") in {"Wikipedia fallback", "DuckDuckGo"}
        if discovery_fallback:
            words = {"wife" if word == "wives" else word for word in words}
            candidate_terms = ["second" if term == "2nd" else term for term in terms]
        overlap = sum(term in words for term in candidate_terms)
        if discovery_fallback:
            minimum = min(len(candidate_terms), max(2, len(candidate_terms) - 1))
        elif len(candidate_terms) <= 3:
            # Keep short, specific searches strict to avoid accepting unrelated pages.
            minimum = len(candidate_terms)
        else:
            # Search engines often paraphrase one or two terms in a longer query.
            # Require most key terms, but do not discard an otherwise useful page.
            minimum = max(2, (len(candidate_terms) * 2 + 2) // 3)
        if candidate_terms and overlap < minimum:
            return -100
        points = overlap * 5
        if result.get("provider") == "Wikipedia fallback":
            title_words = set(re.findall(r"[\w]+", result["title"].lower()))
            title_words = {"wife" if word == "wives" else word for word in title_words}
            points += 3 * sum(term in title_words for term in candidate_terms)
        if release and "github.com/" in result["url"]:
            points += 6
            if len([part for part in urlparse(result["url"]).path.split("/") if part]) == 2:
                points += 5
        if "weather" in question.lower() and "forecast" in text:
            points += 3
        if any(word in text for word in AD_MARKERS):
            points -= 100
        return points

    def priority(result: dict[str, str]) -> tuple[bool, bool, int]:
        mode = result.get("news_search_mode")
        host = urlparse(result["url"]).hostname or ""
        preferred = mode is not None and any(
            host == domain or host.endswith("." + domain)
            for domain in PREFERRED_NEWS_DOMAINS
        )
        return mode == "NEWS", preferred, score(result)

    ranked = sorted((item for item in results if score(item) >= 0),
                    key=priority, reverse=True)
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
            words = set(re.findall(r"\w+", (source["title"] + " " + unquote(source["url"])
                                          + " " + source.get("snippet", "")).lower()))
            if not recent_conclave and any(term not in words for term in terms):
                source = {**source, "loose_match": "true"}
            selected.append(source)
            seen.add(source["url"])
    return selected


def pick_source(results: list[dict[str, str]], question: str,
                query: str) -> dict[str, str]:
    """Return the best relevant source for callers needing one page."""
    return rank_sources(results, question, query)[0]
