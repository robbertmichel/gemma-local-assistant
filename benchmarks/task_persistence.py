"""Compare atomic task JSON writers using isolated 500-task fixtures."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from unittest.mock import patch

from web import task_store as tasks


def streamed_write(items: list[dict]) -> None:
    tasks.TASKS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = tasks.TASKS_FILE.with_suffix(".tmp")
    with temporary.open("w") as stream:
        json.dump(items, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    temporary.replace(tasks.TASKS_FILE)


class FixedDatetime:
    @staticmethod
    def now():
        return datetime(2026, 12, 19, 12, tzinfo=timezone.utc)


def median_time(action) -> float:
    samples = []
    for _ in range(5):
        began = time.perf_counter()
        for _ in range(5): action()
        samples.append((time.perf_counter()-began)*1000/5)
    return round(statistics.median(samples), 4)


def measure(mode: str) -> dict:
    initial = [{"id":f"{i:032x}", "title":f"English task {i}, café 🦆", "source":"You",
                "state":"doing" if i == 0 else "todo", "progress":"", "updated":"fixture",
                "heartbeat_at":None, "progress_at":None} for i in range(500)]
    writer = tasks._write if mode == "current" else streamed_write
    with tempfile.TemporaryDirectory(prefix="gemma-task-storage-") as temporary, \
         patch.object(tasks, "TASKS_FILE", Path(temporary)/"tasks.json"), \
         patch.object(tasks, "datetime", FixedDatetime), patch.object(tasks, "_write", writer):
        writer(initial)
        read_ms = median_time(tasks.list_tasks)
        write_ms = median_time(lambda: writer(initial))
        update = lambda: tasks.update_task(initial[0]["id"], progress="Fixture progress")
        update_ms = median_time(update)
        scale = 1024**2 if sys.platform == "darwin" else 1024
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/scale
        tracemalloc.start()
        update()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        content = tasks.TASKS_FILE.read_bytes()
        if len(tasks.list_tasks()) != 500 or tasks.TASKS_FILE.with_suffix(".tmp").exists():
            raise RuntimeError("Wrong task state or leftover temporary file")
    return {"mode":mode, "read_ms":read_ms, "write_ms":write_ms, "update_ms":update_ms,
            "process_peak_rss_mib":round(rss, 2), "update_traced_peak_bytes":peak,
            "file_bytes":len(content), "output_sha256":hashlib.sha256(content).hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("current", "streamed"))
    args = parser.parse_args()
    if args.mode:
        print(json.dumps(measure(args.mode)))
        return
    rows = []
    for mode in ("current", "streamed", "streamed", "current", "current", "streamed"):
        child = subprocess.run([sys.executable, "-m", "benchmarks.task_persistence", "--mode", mode],
            capture_output=True, text=True, timeout=60, check=True)
        rows.append(json.loads(child.stdout))
    if len({r["output_sha256"] for r in rows}) != 1:
        raise RuntimeError("Persisted task bytes differ")
    keys = ("read_ms", "write_ms", "update_ms", "process_peak_rss_mib", "update_traced_peak_bytes")
    summary = {mode: {key: statistics.median(r[key] for r in rows if r["mode"] == mode)
                      for key in keys} for mode in ("current", "streamed")}
    report = {"rows":rows, "summary":summary,
        "limits":"Synthetic500-task maximum retained list; fixed clock for byte comparison. Three fresh processes per writer, alternating order, five batches/five actions each; cached local file I/O with atomic replacement, no fsync durability claim. Process high-water RSS measured before separate traced update, includes fixture/imports/allocator, not whole-app physical memory. JSON/string vs incremental writer comparison only; no C++/Rust alternative tested. App tasks/schedules/model untouched."}
    Path(__file__).with_name("task-persistence-results.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
