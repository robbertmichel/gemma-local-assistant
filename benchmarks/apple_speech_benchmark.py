"""Benchmark the built Apple helper on local files; never prepare models or capture."""

import argparse
import json
from pathlib import Path
import platform
import re
import subprocess
import threading
import time

from voice.apple_transcription import run_helper


def services() -> list[dict]:
    """RSS observations include shared pages and other apps' use of these services."""
    lines = subprocess.check_output(["ps", "-axo", "pid=,rss=,comm="], text=True, timeout=5)
    rows = []
    for line in lines.splitlines():
        fields = line.strip().split(None, 2)
        if len(fields) != 3:
            continue
        pid, rss, command = fields
        name = Path(command).name
        if ("speech" in name.lower() or "siri" in name.lower() or
                name.lower() in {"aneuralengined", "modelmanagerd", "mlhostd"}):
            rows.append({"pid": int(pid), "name": name, "rss_kib": int(rss)})
    return rows


def normalized(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--locale", default="en-US")
    parser.add_argument("--engine", choices=["auto", "transcriber", "dictation"], default="auto")
    parser.add_argument("--reference", help="Optional public-sample reference; report retains only match/count")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--observe-services", action="store_true", help="Adds a separate sampled memory pass")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.runs < 1 or not args.audio.is_file():
        parser.error("Require an existing local file and positive run count")
    command = ["transcribe", str(args.audio.resolve()), args.locale, args.engine]
    rows = []
    for _ in range(args.runs):
        began = time.perf_counter()
        result = run_helper(command)
        row = {"wall_ms": round((time.perf_counter()-began)*1000, 2),
               "timings": result["timings"], "engine": result["engine"],
               "helper_peak_rss_mib": round(result["peak_process_rss_bytes"]/1024**2, 2),
               "nonempty": bool(result["text"].strip())}
        if args.reference is not None:
            row["normalized_reference_match"] = normalized(result["text"]) == normalized(args.reference)
        rows.append(row)
    report = {"platform": platform.platform(), "locale": args.locale, "runs": rows,
              "limits": "Helper process RSS excludes system models. Repeated one-shot helpers; service caches may already be warm. No full-app or smaller-Mac qualification."}
    if args.observe_services:
        snapshots = [services()]
        stop = threading.Event()
        failures = []
        def observe() -> None:
            while not stop.wait(0.05):
                try:
                    snapshots.append(services())
                except (OSError, subprocess.SubprocessError) as exc:
                    failures.append(type(exc).__name__)
                    return
        monitor = threading.Thread(target=observe)
        monitor.start()
        try:
            run_helper(command)
        finally:
            stop.set()
            monitor.join(6)
        snapshots.append(services())
        report["service_memory_pass"] = {"snapshots": snapshots, "observer_errors": failures,
            "limits": "Separate pass. Selected speech/Siri/ML service RSS only; shared pages can be counted repeatedly. Not total physical or attributable speech memory."}
    args.output.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({key: value for key, value in report.items() if key != "service_memory_pass"}, indent=2))


if __name__ == "__main__":
    main()
