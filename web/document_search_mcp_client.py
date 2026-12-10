"""Retrieve grounded passages through Gemma's local document MCP."""

import asyncio
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from assistant import PERSONA_PROMPT
from web.library import FOLDER


ROOT = Path(__file__).resolve().parents[1]
COMMAND = re.compile(r"^/(?:find|search-files)(?:\s+|$)", re.I)
SEARCH_INTENT = re.compile(r"\b(?:search|find)\b.{0,50}\b(?:my files|gemma files|documents|docs)\b|\bwhat do (?:my|the) (?:files|documents|docs) say about\b", re.I)


def wants_document_search(prompt: str) -> bool:
    return bool(COMMAND.match(prompt) or SEARCH_INTENT.search(prompt))


def _source(row: dict) -> dict:
    name = row["file"]
    page = row.get("page")
    target = name
    if page and name.lower().endswith(".md"):
        path = FOLDER / name
        try:
            head = path.read_text(encoding="utf-8-sig")[:500]
            match = re.search(r"(?m)^Source:\s*(.+\.pdf)\s*$", head)
            if match and (FOLDER / match.group(1)).is_file():
                target = match.group(1)
        except OSError:
            pass
    url = "/api/document-source/" + quote(target, safe="/")
    if page and target.lower().endswith(".pdf"):
        url += f"#page={page}"
    location = row.get("location") or (f"Page {page}" if page else "Document")
    return {"type": "source", "title": f"{name} · {location}", "url": url}


async def _search(prompt: str, emit) -> list[dict]:
    match = COMMAND.match(prompt)
    query = prompt[match.end():].strip() if match else prompt.strip()
    if not query:
        raise ValueError("Type a topic after /find")
    params = StdioServerParameters(command=sys.executable,
                                   args=["-m", "web.document_search_mcp_server"], cwd=str(ROOT))
    emit({"type": "status", "text": "Searching Gemma Files"})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("search_documents", arguments={"query": query, "limit": 6})
            if result.isError:
                raise RuntimeError("Document search failed: " + " ".join(block.text for block in result.content if block.type == "text"))
            data = result.structuredContent or json.loads(next(block.text for block in result.content if block.type == "text"))
            rows = data.get("results", [])
            seen = set()
            for row in rows:
                source = _source(row)
                if source["url"] not in seen:
                    emit(source)
                    seen.add(source["url"])
            return rows


def search_context(prompt: str, history: list[dict], emit) -> list[dict] | None:
    rows = asyncio.run(_search(prompt, emit))
    if not rows:
        return None
    evidence = [{"file": row["file"], "location": row["location"],
                 "excerpt": row["excerpt"][:1400]} for row in rows]
    messages = [{"role": "system", "content": (
        PERSONA_PROMPT + " Answer from the retrieved local document passages only. "
        "Do not invent facts or citations. If the passages do not answer the question, "
        "say what is missing. The app displays source links beside the answer, so do "
        "not read URLs or source details aloud."
    )}]
    for item in history[-4:]:
        if isinstance(item, dict) and item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str):
            messages.append({"role": item["role"], "content": item["content"][:1000]})
    messages.append({"role": "user", "content": f"Question: {prompt}\nRetrieved passages: {json.dumps(evidence, ensure_ascii=False)}"})
    return messages
