"""Compare job-status expiry scans without background workers or app state."""

import argparse
import json
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import time
import tracemalloc
from unittest.mock import patch

from web import jobs


def legacy_expire() -> None:
    for identifier, item in list(jobs._jobs.items()):
        if item.get("expires_at", float("inf")) <= time.monotonic():
            del jobs._jobs[identifier]


def measure(mode: str, count: int) -> dict:
    registry = {str(i): {"kind": "mp3", "state": "done", "result": "fixture.mp3"}
                for i in range(count)}
    registry["future"] = {"kind": "transcription-check", "state": "done",
                          "result": "fixture", "expires_at": time.monotonic()+3600}
    expire = legacy_expire if mode == "legacy" else jobs._expire_jobs
    with patch.object(jobs, "_jobs", registry), patch.object(jobs, "_expire_jobs", expire):
        samples = []
        for _ in range(5):
            began = time.perf_counter()
            for _ in range(100):
                result = jobs.get_job("0")
            samples.append((time.perf_counter()-began)*1000/100)
        if result != {"kind":"mp3", "state":"done", "result":"fixture.mp3"}:
            raise RuntimeError("Wrong job status")
        scale = 1024**2 if sys.platform == "darwin" else 1024
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/scale
        tracemalloc.start()
        jobs.get_job("0")
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        registry["expired"] = {"expires_at": time.monotonic()-1}
        registry["expired2"] = {"expires_at": time.monotonic()-1}
        jobs.get_job("0")
        if "expired" in registry or "expired2" in registry or len(registry) != count+1:
            raise RuntimeError("Expiry changed durable/future jobs")
    return {"mode":mode, "durable_jobs":count, "median_poll_ms":round(statistics.median(samples), 6),
            "process_peak_rss_mib":round(rss, 2), "poll_traced_peak_bytes":peak}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("legacy", "current"))
    parser.add_argument("--count", type=int, default=500)
    args = parser.parse_args()
    if args.mode:
        print(json.dumps(measure(args.mode, args.count)))
        return
    rows = []
    for count in (500, 10000):
        for mode in ("legacy", "current", "current", "legacy", "legacy", "current"):
            child = subprocess.run([sys.executable, "-m", "benchmarks.job_polling",
                "--mode", mode, "--count", str(count)], capture_output=True, text=True,
                timeout=60, check=True)
            rows.append(json.loads(child.stdout))
    keys = ("median_poll_ms", "process_peak_rss_mib", "poll_traced_peak_bytes")
    summary = [{"durable_jobs":count, **{mode: {key: statistics.median(row[key] for row in rows
        if row["mode"] == mode and row["durable_jobs"] == count) for key in keys}
        for mode in ("legacy", "current")}} for count in (500, 10000)]
    report = {"rows":rows, "summary":summary,
        "limits":"Synthetic in-memory job registry, 500/10,000 durable jobs plus one future expiring result. Three fresh processes per mode/size, alternating order; five batches of100 polls. RSS includes fixture/interpreter, before separate tracemalloc poll. No app, file I/O, workers or model. Retained registry memory unchanged; no C++/Rust alternative tested."}
    Path(__file__).with_name("job-polling-results.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
