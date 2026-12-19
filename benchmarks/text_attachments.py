"""Measure bounded plain-text retention with complete UTF-8 validation."""

import argparse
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

from attachments import MAX_BYTES, MAX_CHARS, read_attachment


def legacy(path: str) -> str:
    file = Path(path).expanduser().resolve(strict=True)
    if not file.is_file() or file.stat().st_size > MAX_BYTES:
        raise ValueError("Choose a file smaller than 50 MB")
    content = file.read_text(encoding="utf-8-sig").strip()
    if not content:
        raise ValueError("No readable text found in this file")
    if len(content) > MAX_CHARS:
        content = content[:MAX_CHARS]+f"\n[Document truncated at {MAX_CHARS:,} characters]"
    return content


def measure(mode: str, file: Path) -> dict:
    action = legacy if mode == "legacy" else read_attachment
    times = []
    for _ in range(5):
        began = time.perf_counter()
        result = action(str(file))
        times.append((time.perf_counter()-began)*1000)
    scale = 1024**2 if sys.platform == "darwin" else 1024
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/scale
    tracemalloc.start()
    result = action(str(file))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"mode":mode, "median_ms":round(statistics.median(times), 3),
            "process_peak_rss_mib":round(rss, 2), "traced_peak_bytes":peak,
            "output_sha256":hashlib.sha256(result.encode()).hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("legacy", "current"))
    parser.add_argument("--file", type=Path)
    args = parser.parse_args()
    if args.mode:
        print(json.dumps(measure(args.mode, args.file)))
        return
    rows, fixtures = [], []
    with tempfile.TemporaryDirectory(prefix="gemma-text-bench-") as temporary:
        for name, repeats in (("small", 1), ("large", 256)):
            path = Path(temporary)/f"{name}.txt"
            with path.open("wb") as stream:
                stream.write(b"\xef\xbb\xbf \n")
                block = ("Evidence café: preserve amount 17.50 and negation.\n"*1024).encode()
                for _ in range(repeats): stream.write(block)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            fixtures.append({"fixture":name, "bytes":path.stat().st_size, "sha256":digest})
            for mode in ("legacy", "current", "current", "legacy", "legacy", "current"):
                result = subprocess.run([sys.executable, "-m", "benchmarks.text_attachments",
                    "--mode", mode, "--file", str(path)], capture_output=True, text=True,
                    check=True, timeout=60)
                rows.append({**json.loads(result.stdout), "fixture":name})
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise RuntimeError("Input changed")
            if len({r["output_sha256"] for r in rows if r["fixture"] == name}) != 1:
                raise RuntimeError("Attachment outputs differ")
    keys = ("median_ms", "process_peak_rss_mib", "traced_peak_bytes")
    summary = {name: {mode: {key: statistics.median(r[key] for r in rows
        if r["mode"] == mode and r["fixture"] == name) for key in keys}
        for mode in ("legacy", "current")} for name in ("small", "large")}
    report = {"fixtures":fixtures, "limit_chars":MAX_CHARS,
        "rows":rows, "summary":summary,
        "limits":"Synthetic UTF-8/BOM text fixture; complete input decoded by both readers, same stripped/truncated output and unchanged file hash. Three fresh processes per option, alternating order, five reads each. Process high-water RSS measured before separate tracemalloc run, includes imports/allocator, excludes whole app/OS cache footprint. Current character limit preserved; no C++/Rust port compared. No model or user files."}
    Path(__file__).with_name("text-attachment-results.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
