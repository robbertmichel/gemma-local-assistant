"""Send local text or document sections to Kokoro's MP3 worker."""

import json
import re
import subprocess
from pathlib import Path
from typing import Iterator

from attachments import read_attachment
from pdf_sections import pdf_sections
from pdf_figures import FigureDescriptions
from pdf_table_review import reviewed_page_text
from voice.speech_text import complete_sentences, prepare_for_speech
from voice.speed import DEFAULT_SPEED, speech_speed


ROOT = Path(__file__).resolve().parent
WORKER = ROOT / ".venv-mlx315/bin/python"
VOICE_LANGUAGES = {"bf_emma": "b", "af_heart": "a", "af_bella": "a"}


def speech_chunks(text: str, limit: int = 450) -> Iterator[str]:
    """Keep synthesis chunks near sentence boundaries and below the model limit."""
    cleaned = prepare_for_speech(text)
    sentences, tail = complete_sentences(cleaned + " ")
    pending = ""
    for sentence in [*sentences, tail.strip()]:
        sentence = sentence.strip()
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit + 1)
            cut = cut if cut > limit // 2 else limit
            if pending:
                yield pending
                pending = ""
            yield sentence[:cut].strip()
            sentence = sentence[cut:].strip()
        if not sentence:
            continue
        if pending and len(pending) + len(sentence) + 1 > limit:
            yield pending
            pending = ""
        pending = f"{pending} {sentence}".strip()
    if pending:
        yield pending


def source_text(path: str | None, text: str) -> Iterator[str]:
    if path:
        if Path(path).suffix.lower() == ".pdf":
            last_title = None
            overrides = reviewed_page_text(path)
            figures = FigureDescriptions(path)
            for section in pdf_sections(path, overrides, figures.for_page):
                if section.title != last_title and section.title != "Opening pages":
                    yield section.title + "."
                yield re.sub(r"(?m)^\[Page \d+\]\n?", "", section.text)
                last_title = section.title
        else:
            yield read_attachment(path, max_chars=None)
    elif text.strip():
        yield text
    else:
        raise ValueError("Type text, attach a file, or wait for Gemma's reply")


def export_mp3(output: str, voice: str, *, text: str = "", path: str | None = None,
               speed: float = DEFAULT_SPEED) -> str:
    """Generate one MP3 without sending audio to the speakers."""
    if voice not in VOICE_LANGUAGES:
        raise ValueError("Unknown Kokoro voice")
    speed = speech_speed(speed)
    if Path(output).suffix.lower() != ".mp3":
        raise ValueError("Choose a .mp3 filename")
    log = ROOT / "voice/mp3-export.log"
    with log.open("a") as errors:
        worker = subprocess.Popen([str(WORKER), "-u", "-m", "voice.mp3_worker"],
                                  cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=errors, text=True, bufsize=1)
        try:
            assert worker.stdin is not None
            worker.stdin.write(json.dumps({"output": output, "voice": voice,
                                           "lang_code": VOICE_LANGUAGES[voice],
                                           "speed": speed}) + "\n")
            count = 0
            for block in source_text(path, text):
                for chunk in speech_chunks(block):
                    worker.stdin.write(json.dumps({"text": chunk}) + "\n")
                    count += 1
            if not count:
                raise ValueError("No readable text to export")
            worker.stdin.close()
            response = worker.stdout.read()
            worker.wait()
            result = json.loads(response.strip().splitlines()[-1]) if response.strip() else {}
            if not result.get("ok"):
                raise RuntimeError(result.get("error", "MP3 worker failed; see voice/mp3-export.log"))
            return result["path"]
        except Exception:
            worker.kill()
            worker.wait()
            raise
