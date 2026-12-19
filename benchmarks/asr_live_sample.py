"""Compare local ASR on one consented audio file; reports omit transcripts."""

import argparse
import difflib
import hashlib
import json
from pathlib import Path
import platform
import re
import resource
import statistics
import subprocess
import sys
import time
import wave

ROOT = Path(__file__).resolve().parents[1]


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def measure(backend: str, path: Path, locale: str, apple_engine: str = "auto") -> dict:
    began = time.perf_counter()
    if backend == "apple":
        from voice.apple_transcription import transcribe_file
        result = transcribe_file(path, locale=locale, engine=apple_engine)
    elif backend == "python":
        from voice.whisper_check_worker import transcribe_file
        result = transcribe_file(str(path), str(Path.home()/".cache/whisper/base.pt"), locale)
    else:
        from voice.native_checker import transcribe_file
        result = transcribe_file(path, locale)
    result.update(requested_locale=locale, total_wall_ms=round((time.perf_counter()-began)*1000, 2),
                  process_peak_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2, 2),
                  largest_child_peak_rss_mib=round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1024**2, 2))
    return result


def compare(args) -> None:
    from benchmarks.asr_accuracy import assess, tokens
    reference = args.reference.read_text(encoding="utf-8") if args.reference else None
    if reference is not None and not tokens(reference):
        raise ValueError("An accuracy reference must contain words")
    if args.script_formats and reference is None:
        raise ValueError("Script formatting requires --reference")
    rows = []
    backends = tuple(getattr(args, "backends", ("apple", "cpp")))
    if not backends or len(set(backends)) != len(backends) or set(backends)-{"apple", "python", "cpp"}:
        raise ValueError("Choose distinct apple/cpp backends; python is an explicit comparison option")
    jobs = [(index+1, backend) for index in range(args.runs)
            for backend in backends[index%len(backends):]+backends[:index%len(backends)]]
    for round_number, backend in jobs:
        began = time.perf_counter()
        child = subprocess.run([sys.executable, "-m", "benchmarks.asr_live_sample", "--backend", backend,
                                "--audio", str(args.audio), "--locale", args.apple_locale if backend == "apple" and args.apple_locale else args.locale,
                                "--apple-engine", args.apple_engine], cwd=ROOT,
                               capture_output=True, text=True, timeout=150)
        if child.returncode:
            raise RuntimeError(f"{backend} comparison failed: {child.stderr[-2000:]}")
        row = json.loads(child.stdout)
        row.update(round_number=round_number, backend_test=backend, process_wall_ms=round((time.perf_counter()-began)*1000, 2))
        rows.append(row)
    report = {"platform": platform.platform(), "source": args.source, "owner_reported_position": args.position,
              "locale": args.locale, "capture": args.capture_description,
              "runs": [], "agreement": [],
              "limits": f"{args.runs} fresh processes each, rotating first backend. Largest component RSS is not concurrent sum or Apple service memory. Agreement is not accuracy. Reference scores assume the reference matches actual speech. Full transcripts omitted."}
    with args.audio.open("rb") as audio:
        report["audio_sha256"] = hashlib.file_digest(audio, "sha256").hexdigest()
    try:
        with wave.open(str(args.audio), "rb") as audio:
            report["audio_seconds"] = audio.getnframes()/audio.getframerate()
    except (wave.Error, EOFError):
        report["audio_seconds"] = None  # Compressed uploads still work in each adapter.
    if reference is not None:
        report["reference_sha256"] = hashlib.sha256(reference.encode()).hexdigest()
        report["accuracy_policy"] = {"case_and_punctuation_ignored": True,
            "owner_script_number_formats": args.script_formats,
            "limits": "Optional finite formatting rules equate 915 with nine fifteen; literal counts remain available. No semantic accuracy or speaker identification claim."}
    for row in rows:
        entry = {key:row[key] for key in ("round_number", "backend_test", "backend", "requested_locale", "timings", "process_wall_ms", "process_peak_rss_mib",
                                         "largest_child_peak_rss_mib", "reliable") if key in row}
        entry.update(words=len(words(row["text"])), normalized_sha256=hashlib.sha256(" ".join(words(row["text"])).encode()).hexdigest())
        if reference is not None:
            entry["accuracy"] = assess(reference, row["text"], script_formats=args.script_formats)
        report["runs"].append(entry)
    for row in (item for item in rows if "apple" in backends and item["backend_test"] != "apple"):
        apple = next(item for item in rows if item["backend_test"] == "apple" and item["round_number"] == row["round_number"])
        a, b = words(apple["text"]), words(row["text"])
        report["agreement"].append({"round_number":row["round_number"], "pair":"apple/"+row["backend_test"],
                                    "word_sequence_ratio":round(difflib.SequenceMatcher(None, a, b).ratio(), 4),
                                    "exact_words_equal":a == b})
    fields = ("process_wall_ms", "process_peak_rss_mib", "largest_child_peak_rss_mib")
    report["summary"] = {backend:{key:round(statistics.median(row[key] for row in rows if row["backend_test"] == backend), 2)
                                   for key in fields} for backend in backends}
    args.output.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--locale", default="en-US")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--apple-locale", help="Explicit Apple locale override if target assets are unavailable")
    parser.add_argument("--apple-engine", choices=["auto", "transcriber", "dictation"], default="auto")
    parser.add_argument("--source")
    parser.add_argument("--position")
    parser.add_argument("--capture-description", default="Existing consented audio file; capture method unspecified")
    parser.add_argument("--reference", type=Path, help="Known spoken text; never passed to a transcriber")
    parser.add_argument("--script-formats", action="store_true", help="Also score finite number/currency/time formatting rules for the owner English script")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--backend", choices=["apple", "python", "cpp"])
    parser.add_argument("--backends", nargs="+", choices=["apple", "cpp", "python"],
                        default=["apple", "cpp"], help="Comparison engines; Python requires explicit selection")
    args = parser.parse_args()
    args.audio = args.audio.resolve()
    if args.runs < 1:
        parser.error("--runs must be positive")
    if not args.audio.is_file():
        parser.error("Require an existing consented audio file; this tool does not capture or download")
    if args.backend:
        print(json.dumps(measure(args.backend, args.audio, args.locale, args.apple_engine)))
    elif not args.output:
        parser.error("--output is required")
    else:
        compare(args)


if __name__ == "__main__":
    main()
