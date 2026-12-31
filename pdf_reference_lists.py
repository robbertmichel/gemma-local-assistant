"""Extract chapter-by-chapter reference lists without narrating PDF sections."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

import local_gemma as ollama
from model_runtime import CONTEXT_TOKENS

from pdf_sections import PdfSection, pdf_sections
from pdf_table_review import reviewed_page_text
from pdf_checkpoints import open_checkpoint, save_checkpoint


def wants_reference_lists(question: str) -> bool:
    return bool(re.search(r"\b(abbreviations?|acronyms?)\b", question, re.I)
                and re.search(r"\b(regulations?|laws?|legislation)\b", question, re.I))


def _extract(section: PdfSection, question: str, model: str) -> dict:
    response = ollama.chat(
        model=model, think=False,
        options={"num_ctx": CONTEXT_TOKENS, "temperature": 0},
        messages=[
            {"role": "system", "content": (
                "Extract only items explicitly present in this PDF excerpt. Return JSON with "
                "arrays 'abbreviations' and 'regulations'. Each abbreviation has term, "
                "meaning, page, subchapter. Each regulation has name, meaning, "
                "description, page, subchapter. Use the [Page N] markers for PDF page "
                "numbers and a visible heading for subchapter. Leave unknown fields empty. "
                "Do not invent definitions, regulations, links, or summaries. Do not list "
                "ordinary words as abbreviations. Keep descriptions to one line. "
                "Return only a JSON object; no Markdown or explanation.")},
            {"role": "user", "content": f"Task: {question}\nChapter: {section.title}\n"
             f"PDF pages: {section.first_page}-{section.last_page}\n\n{section.text}"},
        ],
    )
    raw = response["message"]["content"].strip()
    start, end = raw.find("{"), raw.rfind("}")
    candidate = raw[start:end + 1] if start >= 0 and end >= start else raw
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        repaired = ollama.chat(
            model=model, think=False, options={"num_ctx": CONTEXT_TOKENS, "temperature": 0},
            messages=[
                {"role": "system", "content": (
                    "Repair the syntax of this JSON object. Preserve every readable item and value. "
                    "Return only a valid JSON object with arrays 'abbreviations' and 'regulations'. "
                    "Do not add facts or commentary.")},
                {"role": "user", "content": candidate[:12_000]},
            ],
        )["message"]["content"]
        data = json.loads(repaired[repaired.find("{"):repaired.rfind("}") + 1])
    if not isinstance(data, dict):
        raise ValueError("Gemma returned an invalid reference list")
    return data


def _add(target: dict, items: object, key: str, section: PdfSection) -> None:
    if not isinstance(items, list):
        return
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get(key, "")).strip()[:120]
        if not name:
            continue
        page = item.get("page")
        try:
            page = int(page)
        except (ValueError, TypeError):
            page = None
        if page is not None and not section.first_page <= page <= section.last_page:
            page = None
        identity = re.sub(r"\s*\([A-Z0-9-]{2,}\)$", "", name).casefold()
        if key == "name" and re.fullmatch(r"[A-Z0-9-]{2,}", name) and item.get("meaning"):
            identity = str(item["meaning"]).casefold()
        saved = target.setdefault(identity, {"name": name, "meaning": "",
                                                 "description": "", "pages": set(),
                                                 "subchapters": set()})
        for field in ("meaning", "description"):
            value = str(item.get(field) or "").strip()[:240]
            if value and not saved[field]:
                saved[field] = value
        if page is not None:
            saved["pages"].add(page)
        subchapter = str(item.get("subchapter") or "").strip()[:120]
        if subchapter:
            saved["subchapters"].add(subchapter)


def _official_link(name: str, cache: dict[str, str]) -> str:
    if name in cache:
        return cache[name]
    from web.internet import search_pages

    try:
        results = search_pages(f"{name} official regulation", "WEB", name)
    except Exception:
        results = []
    terms = [word for word in re.findall(r"[a-z0-9]+", name.casefold()) if len(word) > 2]
    for result in results:
        host = urlparse(result.get("url", "")).hostname or ""
        official = (host.endswith((".gov", ".gov.uk", ".gov.au", ".europa.eu"))
                    or host in {"eur-lex.europa.eu", "legislation.gov.uk"})
        title = (result.get("title", "") + " " + result.get("url", "")).casefold()
        if official and any(term in title for term in terms):
            cache[name] = result["url"]
            return cache[name]
    cache[name] = ""
    return ""


def _chapter_text(title: str, abbreviations: dict, regulations: dict,
                  allow_web: bool, links: dict[str, str]) -> str:
    lines = [f"## {title}", "", "### Abbreviations"]
    if not abbreviations:
        lines.append("None identified.")
    for item in sorted(abbreviations.values(), key=lambda value: value["name"].casefold()):
        location = ", ".join(f"PDF page {page}" for page in sorted(item["pages"])) or "page not verified"
        section = ", ".join(sorted(item["subchapters"])) or "subchapter not identified"
        lines.append(f"- **{item['name']}** — {item['meaning'] or 'meaning not defined here'}; {location}; {section}.")
    lines.extend(["", "### Regulations"])
    if not regulations:
        lines.append("None identified.")
    for item in sorted(regulations.values(), key=lambda value: value["name"].casefold()):
        location = ", ".join(f"PDF page {page}" for page in sorted(item["pages"])) or "page not verified"
        section = ", ".join(sorted(item["subchapters"])) or "subchapter not identified"
        link = _official_link(item["name"], links) if allow_web else ""
        source = f"[official source]({link})" if link else "official link not verified"
        lines.append(f"- **{item['name']}** — {item['meaning'] or 'meaning not defined here'}; "
                     f"{item['description'] or 'description not established'}; {location}; {section}; {source}.")
    return "\n".join(lines) + "\n\n"


def extract_reference_lists(path: str, question: str, model: str,
                            emit: Callable[[dict], None], allow_web: bool = False) -> str:
    overrides = reviewed_page_text(path)
    location, checkpoint = open_checkpoint(path, question, "references", page_overrides=overrides)
    saved = checkpoint["chapters"]
    answer = "".join(item["block"] for item in saved)
    if saved:
        emit({"type": "status", "text": f"Resuming after {saved[-1]['title']}"})
        for item in saved:
            emit({"type": "token", "text": item["block"]})
    if checkpoint["complete"]:
        return answer
    emit({"type": "status", "text": "Checking PDF table review"})
    chapter = None
    chapter_index = -1
    completed = len(saved)
    abbreviations: dict = {}
    regulations: dict = {}
    links: dict[str, str] = {}

    def finish_chapter() -> None:
        nonlocal answer
        if allow_web and regulations:
            emit({"type": "status", "text": f"Checking official links for {chapter}"})
        block = _chapter_text(chapter, abbreviations, regulations, allow_web, links)
        checkpoint["chapters"].append({"title": chapter, "block": block})
        save_checkpoint(location, checkpoint)
        emit({"type": "status", "text": f"Finished {chapter}"})
        emit({"type": "token", "text": block})
        answer += block

    for section in pdf_sections(path, overrides):
        if section.title != chapter:
            if chapter is not None and chapter_index >= completed:
                finish_chapter()
            chapter_index += 1
            chapter = section.title
            abbreviations, regulations = {}, {}
            if chapter_index >= completed:
                emit({"type": "status", "text": f"Starting {chapter}"})
        if chapter_index < completed:
            continue
        emit({"type": "status", "text": f"Checking {chapter}, PDF pages {section.first_page}–{section.last_page}"})
        data = _extract(section, question, model)
        _add(abbreviations, data.get("abbreviations"), "term", section)
        _add(regulations, data.get("regulations"), "name", section)
    if chapter is not None and chapter_index >= completed:
        finish_chapter()
    checkpoint["complete"] = True
    save_checkpoint(location, checkpoint)
    return answer or f"No readable chapters found in {Path(path).name}."
