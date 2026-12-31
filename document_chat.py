"""Ask Gemma to work through a PDF a bounded section at a time."""

from collections.abc import Callable
from pathlib import Path
import re

import local_gemma as ollama
from model_profiles import FULL
from model_runtime import CONTEXT_TOKENS

from pdf_sections import pdf_sections
from pdf_figures import FigureDescriptions
from pdf_table_review import reviewed_page_text
from pdf_checkpoints import open_checkpoint, save_checkpoint


def requested_figure_page(question: str) -> int | None:
    """Recognise a direct request to describe an attached PDF page's image."""
    if not re.search(r"\b(describe|explain|image|figure|diagram|picture)\b", question, re.I):
        return None
    match = re.search(r"\bpage\s+(\d+)\b", question, re.I)
    return int(match.group(1)) if match else None


def describe_pdf_page(path: str, page: int, model_name: str) -> str:
    figures = FigureDescriptions(path, model_name)
    if page < 1:
        raise ValueError("Page numbers start at 1")
    descriptions = figures.for_page(page)
    if not descriptions:
        return f"PDF page {page}: {figures.describe_uncaptioned_page(page)}"
    return "\n".join(f"{caption} (PDF page {page}): {description}"
                     for caption, description in descriptions)


def _condense(notes: list[str], model_name: str, question: str) -> str:
    response = ollama.chat(model=model_name, messages=[
        {"role": "system", "content": "Condense these section notes accurately into at most 400 words. Preserve chapter names and page references. Do not invent details."},
        {"role": "user", "content": f"Question: {question}\n\n" + "\n".join(notes)},
    ], think=False, options={"num_ctx": CONTEXT_TOKENS})
    return response["message"]["content"]


def discuss_pdf(path: str, question: str, model_name: str,
                respond: Callable[[list[dict[str, str]]], str],
                progress: Callable[[str], None] | None = None,
                replay: Callable[[str], None] | None = None) -> str:
    """Report each section, then synthesize an answer from bounded notes."""
    question = question or "Summarise this PDF chapter by chapter."
    summarise = bool(re.search(r"\b(summarise|summarize|summary|overview|recap)\b",
                               question, re.I)) and not re.search(r"\b(no need to summarize|do not summarize|don't summarize)\b", question, re.I)
    announce = progress or (lambda message: print(f"\n[{message}]", flush=True))
    overrides = reviewed_page_text(path)
    location, checkpoint = open_checkpoint(path, question, "discussion", page_overrides=overrides)
    saved = checkpoint["chapters"]
    completed = len(saved)
    if saved:
        announce(f"Resuming after {saved[-1]['title']}")
        if replay:
            for entry in saved:
                if entry.get("display"):
                    replay(entry["display"])
    if checkpoint["complete"]:
        if replay and checkpoint.get("final"):
            replay(checkpoint["final"])
        return checkpoint.get("final", "")
    notes: list[str] = list(saved[-1]["notes"]) if saved else []
    announce("Checking PDF table reading order...")
    figures = FigureDescriptions(path, model_name)
    last_saved_page = saved[-1].get("last_page", 0) if saved else 0
    figure_notes = lambda page: [] if page <= last_saved_page else figures.for_page(page)
    chapter = None
    chapter_index = -1
    chapter_display = ""
    last_page = 0

    def finish_chapter() -> None:
        checkpoint["chapters"].append({"title": chapter, "notes": notes.copy(),
                                       "display": chapter_display, "last_page": last_page})
        save_checkpoint(location, checkpoint)
        announce(f"Finished {chapter}")

    notes_limit = 20_000 * CONTEXT_TOKENS // FULL.context
    for number, section in enumerate(pdf_sections(path, overrides, figure_notes), start=1):
        if section.title != chapter:
            if chapter is not None and chapter_index >= completed:
                finish_chapter()
            chapter_index += 1
            chapter = section.title
            chapter_display = ""
        if chapter_index < completed:
            continue
        label = f"{section.title}, pages {section.first_page}-{section.last_page}"
        announce(f"Reading section {number}: {label}")
        messages = [
            {"role": "system", "content": ("You are Gemma. Analyse only the supplied PDF section. "
             + ("Give a clear summary of at most 100 words, including page references. "
                "Mention any Figure description, especially arrows or sequence. " if summarise else
                "Extract only findings relevant to the user's task, with PDF page references. "
                "Do not summarize or narrate the section. ")
             + "Do not claim to know the rest of the document.")},
            {"role": "user", "content": f"Question: {question}\nSection: {label}\n\n{section.text}"},
        ]
        summary = (respond(messages) if summarise else
                   ollama.chat(model=model_name, messages=messages, think=False,
                               options={"num_ctx": CONTEXT_TOKENS})["message"]["content"])
        if summarise:
            chapter_display += summary + "\n\n"
        last_page = section.last_page
        notes.append(f"{label}: {summary}")
        if sum(map(len, notes)) > notes_limit:
            notes = [_condense(notes, model_name, question)]
    if chapter is not None and chapter_index >= completed:
        finish_chapter()
    announce("Finished reading PDF. Preparing overall answer.")
    answer = respond([
        {"role": "system", "content": "You are Gemma. Answer using only the section notes. Keep chapter names and page references, and say when evidence is missing."},
        {"role": "user", "content": f"File: {Path(path).name}\nQuestion: {question}\n\nSection notes:\n" + "\n".join(notes)},
    ])
    checkpoint["final"] = answer
    checkpoint["complete"] = True
    save_checkpoint(location, checkpoint)
    return answer
