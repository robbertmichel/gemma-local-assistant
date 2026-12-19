"""Compare Apple's supported model-retention policies, using local audio only."""

import argparse
import json
from pathlib import Path
import statistics
import subprocess
import threading
import time

from benchmarks.apple_speech_benchmark import normalized, services
from voice.apple_transcription import run_helper

POLICIES = ("while-in-use", "lingering", "process-lifetime")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--locale", default="en-US")
    parser.add_argument("--reference", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--observe-services", action="store_true")
    parser.add_argument("--one-shot", action="store_true", help="Match the app: a fresh helper per recording")
    args = parser.parse_args()
    if not args.audio.is_file():
        parser.error("Require an existing local audio file")
    rows = []
    orders = (POLICIES, tuple(reversed(POLICIES)), (POLICIES[1], POLICIES[2], POLICIES[0]))
    for round_index, order in enumerate(orders):
        for policy in order:
            if args.one_shot:
                results = []
                for _ in range(6):
                    began = time.perf_counter()
                    result = run_helper(["transcribe", str(args.audio.resolve()), args.locale, "auto", policy])
                    result["wall_ms"] = (time.perf_counter()-began)*1000
                    results.append(result)
            else:
                results = run_helper(["batch", str(args.audio.resolve()), args.locale, "auto", policy])["runs"]
            for index, result in enumerate(results):
                rows.append({"round": round_index, "index": index, "policy": policy,
                             "total_ms": result["timings"]["total_ms"],
                             "analysis_ms": result["timings"]["analysis_ms"],
                             "wall_ms": result.get("wall_ms"),
                             "helper_peak_rss_mib": result["peak_process_rss_bytes"]/1024**2,
                             "reference_match": normalized(result["text"]) == normalized(args.reference)})
    summary = {}
    for policy in POLICIES:
        group = [row for row in rows if row["policy"] == policy]
        summary[policy] = {"median_total_ms": round(statistics.median(row["total_ms"] for row in group),2),
                           "median_analysis_ms": round(statistics.median(row["analysis_ms"] for row in group),2),
                           "max_helper_rss_mib": round(max(row["helper_peak_rss_mib"] for row in group),2),
                           "all_reference_match": all(row["reference_match"] for row in group)}
        if args.one_shot:
            summary[policy]["median_wall_ms"] = round(statistics.median(row["wall_ms"] for row in group),2)
    report = {"summary": summary, "runs": rows, "one_shot": args.one_shot,
              "limits": "Three policy orders, already-warm OS models; no cold-cache or full-app result. Lifetime retention ends with each helper process."}
    if args.observe_services:
        observations = []
        failures = []
        for policy in POLICIES:
            stop = threading.Event()
            observations.append({"policy": policy, "phase": "before", "services": services()})
            def observe() -> None:
                while not stop.wait(0.05):
                    try:
                        observations.append({"policy": policy, "phase": "during", "services": services()})
                    except (OSError, subprocess.SubprocessError) as exc:
                        failures.append(type(exc).__name__)
                        return
            monitor = threading.Thread(target=observe)
            monitor.start()
            try:
                for _ in range(6 if args.one_shot else 1):
                    run_helper(["transcribe" if args.one_shot else "batch", str(args.audio.resolve()), args.locale, "auto", policy])
            finally:
                stop.set()
                monitor.join(6)
            observations.append({"policy": policy, "phase": "after", "services": services()})
        report["service_observations"] = observations
        report["observer_errors"] = failures
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(summary,indent=2))


if __name__ == "__main__":
    main()
