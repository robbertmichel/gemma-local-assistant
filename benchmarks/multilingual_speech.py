"""Future-reference Dutch probe; current acceptance is English-only."""

import hashlib
import argparse
import difflib
import json
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile

from benchmarks.asr_accuracy import assess, tokens

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = (
    ("nl-NL", "Xander (Dutch (Netherlands))",
     "Hey Gemma, bewaar de factuur en verwijder het bestand niet. Verplaats mijn afspraak naar maandag. Voeg brood en bruiswater toe aan mijn boodschappenlijst."),
)


def probe(locale: str, voice: str, reference: str, folder: Path) -> dict:
    aiff, wav = folder/(locale+".aiff"), folder/(locale+".wav")
    record = {"locale": locale, "voice": voice, "reference_words": len(tokens(reference)),
              "reference_sha256": hashlib.sha256(reference.encode()).hexdigest(), "engines": {}}
    try:
        subprocess.run(["/usr/bin/say", "-v", voice, "-r", "170", "-o", str(aiff), reference],
                       capture_output=True, check=True, timeout=30)
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(aiff), "-ac", "1", "-ar", "16000", str(wav)],
                       capture_output=True, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        record["synthesis_error"] = type(exc).__name__
        return record
    with wav.open("rb") as audio:
        record["audio_sha256"] = hashlib.file_digest(audio, "sha256").hexdigest()
    saved = ROOT/"web/data/asr-tests"/("synthetic-"+locale+"-"+record["audio_sha256"]+".wav")
    saved.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not saved.exists():
        with wav.open("rb") as source, saved.open("xb") as target:
            saved.chmod(0o600)
            shutil.copyfileobj(source, target, 64*1024)
    record["fixture"] = str(saved.relative_to(ROOT))
    for engine in ("apple", "cpp"):
        child = subprocess.run([sys.executable, "-m", "benchmarks.asr_live_sample", "--backend", engine,
            "--audio", str(wav), "--locale", locale], cwd=ROOT, capture_output=True, text=True, timeout=150)
        if child.returncode:
            record["engines"][engine] = {"state": "unavailable", "detail": child.stderr[-600:]}
            continue
        result = json.loads(child.stdout)
        expected, heard = tokens(reference), tokens(result["text"])
        edits = [(expected[a:b], heard[c:d]) for op, a, b, c, d in
            difflib.SequenceMatcher(None, expected, heard, autojunk=False).get_opcodes() if op != "equal"]
        print(locale, engine, "synthetic differing spans:", json.dumps(edits, ensure_ascii=False))
        record["engines"][engine] = {key: result[key] for key in (
            "backend", "requested_locale", "reliable", "timings", "total_wall_ms",
            "process_peak_rss_mib", "largest_child_peak_rss_mib") if key in result}
        record["engines"][engine].update(state="complete", accuracy=assess(reference, result["text"]),
            normalized_sha256=hashlib.sha256(" ".join(tokens(result["text"])).encode()).hexdigest())
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--locale", choices=["nl-NL"], required=True,
                        help="Explicit future-reference probe; no multilingual tests run by default")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="gemma-multilingual-") as temporary:
        rows = [probe(*fixture, Path(temporary)) for fixture in FIXTURES if fixture[0] == args.locale]
    report = {"cases": rows,
              "limits": "One synthetic case per locale/engine, fixed order; not repeated timing, a language winner, real speakers, accent or room qualification. Existing listed macOS voices only; no explicit model download, preparation, playback or microphone in this harness. Script not passed to recognizers. Literal distance includes spelling/formatting and TTS pronunciation. Hashed WAV fixtures retained in ignored local test storage; generation temporary files cleaned. Full transcripts omitted from this JSON; differing synthetic spans printed for review."}
    output = Path(__file__).with_name("multilingual-speech-results.json")
    output.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
