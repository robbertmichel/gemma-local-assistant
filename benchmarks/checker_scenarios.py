"""Bounded, file-only English name/negation/amount qualification."""

import argparse
import base64
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import time
import wave

from benchmarks.checker_scenario_score import score
from voice.transcription_check import compare

ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT/"benchmarks/checker-scenarios.json"
AUDIO = ROOT/".native-runtime/checker-scenarios"
OUTPUT = ROOT/"benchmarks/checker-scenarios-results.json"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(cases: list[dict], reuse: bool) -> dict:
    manifest = AUDIO/"manifest.json"
    if reuse:
        saved = json.loads(manifest.read_text())
        assert saved["cases_sha256"] == digest(CASES_PATH)
        for item in saved["audio"]:
            assert digest(ROOT/item["path"]) == item["sha256"]
        return saved
    if manifest.exists():
        raise RuntimeError("Fixtures already exist; use --reuse-audio to preserve them")
    AUDIO.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", KOKORO_RUNTIME="mlx")
    from voice_engine import KokoroVoice
    began = time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()):
        engine = KokoroVoice(voice="af_bella", speed=1.2)
    saved = dict(cases_sha256=digest(CASES_PATH), voice="af_bella", speed=1.2,
                 startup_ms=(time.perf_counter()-began)*1000, audio=[])
    try:
        for case in cases:
            began = time.perf_counter()
            with contextlib.redirect_stdout(io.StringIO()):
                encoded = engine.speak(case["text"], return_audio=True)
            data = base64.b64decode(encoded, validate=True)
            path = AUDIO/(case["id"]+".wav")
            path.write_bytes(data); path.chmod(0o600)
            with wave.open(str(path)) as audio:
                assert audio.getnchannels() == 1 and audio.getsampwidth() == 2
                seconds = audio.getnframes()/audio.getframerate()
                rate = audio.getframerate()
            saved["audio"].append(dict(id=case["id"], path=str(path.relative_to(ROOT)),
                sha256=digest(path), seconds=seconds, sample_rate=rate,
                synthesize_and_ipc_ms=(time.perf_counter()-began)*1000))
    finally:
        engine.close()
    saved.update(worker_exited=engine.worker.poll() is not None,
        parent_peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2,
        largest_child_peak_rss_mib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1024**2)
    manifest.write_text(json.dumps(saved, indent=2)+"\n"); manifest.chmod(0o600)
    return saved


def recognize(cases: list[dict], report: dict, runs: int) -> None:
    deadline = time.monotonic()+600
    audio = {row["id"]: ROOT/row["path"] for row in report["fixtures"]["audio"]}
    for repetition in range(runs):
        for index, case in enumerate(cases):
            pair = {}
            order = ("apple", "cpp") if (repetition+index)%2 == 0 else ("cpp", "apple")
            for backend in order:
                if time.monotonic() > deadline:
                    raise TimeoutError("Ten-minute recognition budget exhausted")
                began = time.perf_counter()
                reply = subprocess.run([sys.executable, "-m", "benchmarks.asr_live_sample",
                    "--backend", backend, "--audio", str(audio[case["id"]]),
                    "--locale", "en-US"], cwd=ROOT, capture_output=True, text=True, timeout=150)
                if reply.returncode:
                    raise RuntimeError(f"{case['id']}/{backend}: {reply.stderr[-2000:]}")
                result = json.loads(reply.stdout)
                result.update(process_wall_ms=(time.perf_counter()-began)*1000,
                    score=score(case, result["text"]))
                pair[backend] = result
            comparison = compare(pair["apple"]["text"], pair["cpp"])
            shared = all(not value["score"]["selected_tokens_preserved"] for value in pair.values())
            report["runs"].append(dict(case=case["id"], category=case["category"],
                repetition=repetition+1, order=order, engines=pair, comparison=comparison,
                shared_selected_token_error_unflagged=shared and not comparison["needs_clarification"]))
            OUTPUT.write_text(json.dumps(report, indent=2)+"\n")
            print(f"{repetition+1}/{runs} {case['id']}: {comparison['state']}", flush=True)


def summarize(report: dict) -> dict:
    result = {}
    for backend in ("apple", "cpp"):
        rows = [row["engines"][backend] for row in report["runs"]]
        result[backend] = dict(samples=len(rows),
            selected_tokens_preserved=sum(row["score"]["selected_tokens_preserved"] for row in rows),
            exact_format_normalized=sum(row["score"]["format_normalized"]["word_errors"] == 0 for row in rows),
            median_process_wall_ms=statistics.median(row["process_wall_ms"] for row in rows),
            median_process_peak_rss_mib=statistics.median(row["process_peak_rss_mib"] for row in rows),
            median_largest_child_peak_rss_mib=statistics.median(row["largest_child_peak_rss_mib"] for row in rows))
    result.update(clarifications=sum(row["comparison"]["needs_clarification"] for row in report["runs"]),
        shared_selected_token_errors_unflagged=sum(row["shared_selected_token_error_unflagged"] for row in report["runs"]))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-audio", action="store_true")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.runs <= 5:
        parser.error("Choose one to five repetitions")
    if OUTPUT.exists():
        parser.error("Preserve the previous result before starting another run")
    from voice.build_apple_speech import EXECUTABLE as apple
    from voice.build_native_checker import EXECUTABLE as checker, MODEL
    if not all(path.is_file() for path in (apple, checker, MODEL)):
        parser.error("Installed Apple and native base checker assets are required; no downloads")
    cases = json.loads(CASES_PATH.read_text())
    for case in cases:
        assert score(case, case["text"])["selected_tokens_preserved"]
    builds = json.loads((ROOT/".native-runtime/builds.json").read_text())
    report = dict(platform=platform.platform(), python=platform.python_version(),
        cases_sha256=digest(CASES_PATH), checker_model_sha256=digest(MODEL),
        native_builds={key:builds[key] for key in ("apple-speech", "whisper-checker")},
        status="preparing", runs=[],
        limits="Synthetic Bella speech only; reference is synthesis text, not independently heard speech. Finite formatting rules and selected-token sequence checks are not general semantic accuracy. Same audio repeated, not independent voices. No recognition prompts. Sequential fresh recognizer processes; OS caches may be warm. Component RSS peaks are not concurrent totals or Apple service/GPU memory. No downloads, microphone, playback, production/default changes or8GB/Intel qualification.")
    try:
        report["fixtures"] = prepare(cases, args.reuse_audio)
        report["status"] = "running"
        recognize(cases, report, args.runs)
        report["summary"] = summarize(report)
        report["status"] = "complete"
    except BaseException as exc:
        report.update(status="failed", error=repr(exc))
        raise
    finally:
        OUTPUT.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
