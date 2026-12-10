"""Find credited, displayable images from Wikimedia Commons."""

from html import unescape
import re
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
import json


def image_query(prompt: str) -> str | None:
    match = re.match(r"^/images?\s+(.+)$", prompt, re.I)
    if match:
        return match.group(1).strip()
    match = re.match(
        r"^(?:show|find)\s+(?:me\s+)?(?:an?\s+|some\s+)?"
        r"(?:images?|photos?|pictures?)\s+(?:of|for)\s+(.+)$", prompt, re.I)
    return match.group(1).strip() if match else None


def _plain(value: str) -> str:
    return unescape(re.sub(r"<[^>]*>", "", value)).strip()[:180]


def find_images(query: str) -> list[dict]:
    if not query or len(query) > 160:
        raise ValueError("Give a shorter image search query")
    params = urlencode({
        "action": "query", "generator": "search", "gsrsearch": query,
        "gsrnamespace": 6, "gsrlimit": 8, "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": 600, "format": "json",
    })
    request = Request("https://commons.wikimedia.org/w/api.php?" + params,
                      headers={"User-Agent": "GemmaLocalAssistant/1.0 (personal local app)"})
    with urlopen(request, timeout=15) as response:
        pages = json.load(response).get("query", {}).get("pages", {})
    found = []
    for page in sorted(pages.values(), key=lambda item: item.get("index", 99)):
        info = (page.get("imageinfo") or [{}])[0]
        image_url = info.get("thumburl", "")
        source_url = info.get("descriptionurl", "")
        if (urlparse(image_url).scheme != "https" or
                urlparse(image_url).hostname not in {"upload.wikimedia.org", "thumb.wikimedia.org"} or
                urlparse(source_url).hostname != "commons.wikimedia.org"):
            continue
        metadata = info.get("extmetadata") or {}
        found.append({
            "url": image_url,
            "source": source_url,
            "title": page.get("title", "Image").removeprefix("File:").replace("_", " "),
            "artist": _plain(metadata.get("Artist", {}).get("value", "")),
            "license": _plain(metadata.get("LicenseShortName", {}).get("value", "")),
        })
        if len(found) == 3:
            break
    return found
