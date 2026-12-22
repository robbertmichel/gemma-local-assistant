"""Local FLUX image generation for explicit chat requests."""

import os
from pathlib import Path
import re
import subprocess
import threading
import time
from uuid import uuid4

import local_gemma as ollama

from assistant import MODEL_NAME
from attachments import read_image_attachment
from web.context_filter import FOLLOWUP_REFERENCE


ROOT = Path(__file__).resolve().parents[1] / "flux"
IMAGES = ROOT / "images"
CACHE = ROOT / "cache"
WORKER = Path(__file__).resolve().parents[1] / ".venv-image" / "bin" / "mflux-generate-flux2"
MODEL = "mlx-community/flux2-klein-4b-4bit"
IDENTIFIER = re.compile(r"^[0-9a-f]{32}$")
DRAW_COMMAND = re.compile(r"^/(?:draw|create-image)(?:\s+|$)", re.I)
DRAW_INTENT = re.compile(
    r"^(?:(?:gemma|hey gemma)[,!:]?\s+)?"
    r"(?:(?:please|can you(?: please)?|could you(?: please)?|would you(?: please)?|"
    r"will you|i want you to|i(?:'d| would) like you to)\s+)?"
    r"(?:(?:have|get|ask)\s+(?:flux(?:\.2)?\s+)?(?:to\s+)?|use\s+flux(?:\.2)?\s+to\s+)?"
    r"(?:draw|paint|illustrate|sketch|generate|create|make)\s+(.+)$", re.I)
IMAGE_NOUN = re.compile(r"\b(?:image|picture|illustration|artwork|drawing|portrait|photo|diagram|comic(?: strip)?)\b", re.I)
CAPABILITY_QUESTION = re.compile(r"^(?:what|how|why|when|where)\b", re.I)
IMAGE_DESIRE = re.compile(r"^(?:i want|i(?:'d| would) like)\s+(?:an?\s+)?"
                          r"(image|picture|illustration|artwork|drawing|portrait|photo|diagram|comic(?: strip)?)\b(.+)$", re.I)
_generation_lock = threading.Lock()


def image_request(prompt: str) -> str | None:
    match = DRAW_COMMAND.match(prompt)
    if match:
        return prompt[match.end():].strip()
    prompt = prompt.strip()
    if CAPABILITY_QUESTION.match(prompt):
        return None
    desire = IMAGE_DESIRE.match(prompt)
    if desire:
        return (desire.group(1) + desire.group(2)).strip()
    match = DRAW_INTENT.match(prompt.strip())
    if not match:
        return None
    request = match.group(1).strip()
    if re.match(r"(?:a\s+|some\s+)?conclusions?\b", request, re.I):
        return None
    # "Create a file" and similar requests belong to the normal chat path.
    verb = re.search(r"\b(draw|paint|illustrate|sketch|generate|create|make)\b", prompt, re.I)
    if verb and verb.group(1).lower() in {"generate", "create", "make"} and not IMAGE_NOUN.search(request):
        return None
    return request or None


def assistant_draw_request(answer: str) -> str | None:
    """Find a /draw command Gemma wrote on its own line."""
    for line in answer.splitlines():
        match = DRAW_COMMAND.match(line.strip())
        if match:
            request = line.strip()[match.end():].strip()
            if request:
                return request
    return None


def image_path(identifier: str) -> Path:
    if not IDENTIFIER.fullmatch(identifier):
        raise ValueError("Unknown image")
    path = IMAGES / f"{identifier}.png"
    if not path.is_file():
        raise ValueError("Image is no longer available")
    return path


def compose_prompt(request: str, history: list[dict], *, cancelled: threading.Event | None = None) -> str:
    if not request:
        raise ValueError("Describe what you want to draw after /draw")
    messages = [{"role": "system", "content": (
        "Write one concise English prompt for a text-to-image model. Use the user's request "
        "and relevant conversation context for subject, style, composition and colors. "
        f"{FOLLOWUP_REFERENCE} "
        "For every human or animal in the scene, the final prompt MUST include an explicit "
        "limb count in a separate sentence, even when the user omitted it. For example: "
        "'The person has exactly two arms and two legs. The fox has exactly four legs.' "
        "Use normal species anatomy by default. Keep any deliberate exceptions from the user. "
        "If hands are visible, specify five fingers per human hand unless requested otherwise. "
        "For requested lettering, quote the exact text with its original spelling, case, "
        "and punctuation, and ask for clear, correctly formed letters. "
        "Preserve the user's intent. Do not invent facts, labels, or exact text. "
        "Return only the image prompt, with no preface or Markdown."
    )}]
    for item in history[-8:]:
        if isinstance(item, dict) and item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str):
            messages.append({"role": item["role"], "content": item["content"][:1500]})
    messages.append({"role": "user", "content": request[:2000]})
    response = ollama.chat(model=MODEL_NAME, messages=messages, think=False,
                           options={"num_ctx": 4096, "num_predict": 180}, cancelled=cancelled)
    result = (response["message"]["content"] or "").strip().strip('"')
    return result[:1200] or request[:1200]


def review_image(path: Path, request: str, prompt: str, *,
                 cancelled: threading.Event | None = None) -> str:
    """Use local Gemma vision to flag visible anatomy and lettering issues."""
    messages = [
        {"role": "system", "content": (
            "Review the finished image for visible anatomy and lettering. Check each person "
            "or animal for extra, missing, duplicated, or incorrectly attached visible limbs "
            "and fingers, using normal species anatomy unless the user requested otherwise. "
            "Do not count obscured or out-of-frame limbs as missing. Check visible letters "
            "for malformed glyphs and compare requested text character by character, including "
            "spelling, capitalization and punctuation. Report only a clear issue, or uncertainty "
            "if requested lettering cannot be read. Reply PASS if you see no issue or the check "
            "does not apply. Otherwise reply with one short sentence describing what you see."
        )},
        {"role": "user", "content": f"User request: {request[:2000]}\nImage prompt: {prompt}",
         "images": [read_image_attachment(str(path))]},
    ]
    response = ollama.chat(model=MODEL_NAME, messages=messages, think=False,
                           options={"num_predict": 100, "temperature": 0}, cancelled=cancelled)
    return (response["message"]["content"] or "").strip()


def generate_image(request: str, history: list[dict], emit, cancelled: threading.Event | None = None) -> str:
    if not WORKER.is_file():
        raise RuntimeError("FLUX is not installed. Run .venv-image/bin/python -m pip install mflux")
    while not _generation_lock.acquire(timeout=0.2):
        if cancelled and cancelled.is_set():
            raise InterruptedError("Image generation stopped")
    try:
        emit({"type": "status", "text": "Gemma is preparing the image prompt"})
        prompt = compose_prompt(request, history, cancelled=cancelled)
        with ollama.exclusive_model_runtime(cancelled=cancelled):
            if cancelled and cancelled.is_set():
                raise InterruptedError("Image generation stopped")
            emit({"type": "status", "text": "Loading FLUX and creating the image"})
            from voice.retention import release_idle
            release_idle()
            # Release Gemma's unified memory before loading the image model.
            ollama.stop_server()
            IMAGES.mkdir(parents=True, exist_ok=True)
            CACHE.mkdir(parents=True, exist_ok=True)
            identifier = uuid4().hex
            output = IMAGES / f"{identifier}.png"
            prompt_file = output.with_suffix(".txt")
            command = [str(WORKER), "--model", MODEL, "--base-model", "flux2-klein-4b",
                       "--low-ram", "--prompt", prompt,
                       "--steps", "4", "--width", "768", "--height", "768",
                       "--output", str(output)]
            env = os.environ.copy()
            env["HF_HOME"] = str(CACHE)
            log_path = ROOT / "worker.log"
            if cancelled and cancelled.is_set():
                raise InterruptedError("Image generation stopped")
            with log_path.open("w") as log:
                process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                           env=env)
                start = time.monotonic()
                try:
                    while process.poll() is None:
                        if cancelled and cancelled.is_set():
                            raise InterruptedError("Image generation stopped")
                        if time.monotonic() - start > 900:
                            raise TimeoutError("FLUX took longer than 15 minutes")
                        time.sleep(0.2)
                    if process.returncode or not output.is_file():
                        output_text = log_path.read_text(errors="replace")[-3000:]
                        raise RuntimeError(f"FLUX could not create the image: {output_text.strip() or 'no output'}")
                    if cancelled and cancelled.is_set():
                        raise InterruptedError("Image generation stopped")
                    emit({"type": "status", "text": "Gemma is checking anatomy and lettering"})
                    try:
                        review = review_image(output, request, prompt, cancelled=cancelled)
                    except (ollama.RequestError, ollama.ResponseError, OSError, ValueError):
                        review = ""
                    if cancelled and cancelled.is_set():
                        raise InterruptedError("Image generation stopped")
                    prompt_file.write_text(prompt + "\n", encoding="utf-8")
                    emit({"type": "generated_image", "url": f"/api/flux/images/{identifier}",
                          "prompt": prompt})
                    answer = "I made this image with FLUX.2 Klein 4B."
                    if not review:
                        answer += " I couldn’t complete the anatomy and lettering check."
                    elif review.rstrip(".").casefold() != "pass":
                        answer += f" Image check: {review}"
                    emit({"type": "token", "text": answer})
                    return answer
                except BaseException:
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()
                    output.unlink(missing_ok=True)
                    prompt_file.unlink(missing_ok=True)
                    raise
    finally:
        _generation_lock.release()
