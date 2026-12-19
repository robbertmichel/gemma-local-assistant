"""Compare cached hosts-file parsing; no browser, network or model starts."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import time
import tracemalloc
from unittest.mock import patch

from browser_agent import pihole_filter as hosts


def legacy_domains() -> set[str]:
    domains = set()
    for line in hosts.LIST_FILE.read_text(errors="replace").splitlines():
        parts = line.split("#", 1)[0].split()
        if len(parts) < 2 or parts[0] not in {"0.0.0.0", "127.0.0.1"}:
            continue
        domains.update(domain.lower() for domain in parts[1:] if hosts.DOMAIN.fullmatch(domain.lower()))
    domains.discard("localhost")
    return domains


def measure(backend: str, path: Path) -> dict:
    parser = legacy_domains if backend == "legacy" else hosts.load_domains
    samples = []
    with patch.object(hosts, "LIST_FILE", path), patch.object(hosts, "update_filter_list", return_value=False):
        for _ in range(5):
            began = time.perf_counter()
            domains = parser()
            samples.append((time.perf_counter()-began)*1000)
            count = len(domains)
            del domains
        scale = 1024**2 if sys.platform == "darwin" else 1024
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / scale
        tracemalloc.start()
        domains = parser()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        digest = hashlib.sha256("\n".join(sorted(domains)).encode()).hexdigest()
    return {"backend": backend, "median_ms": round(statistics.median(samples), 3),
            "samples_ms": [round(x, 3) for x in samples], "domains": count,
            "result_sha256": digest, "process_peak_rss_mib": round(rss, 2),
            "traced_peak_bytes": peak}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("legacy", "current"))
    parser.add_argument("--file", type=Path, default=hosts.LIST_FILE)
    args = parser.parse_args()
    if args.backend:
        print(json.dumps(measure(args.backend, args.file)))
        return
    before = hashlib.sha256(args.file.read_bytes()).hexdigest()
    rows = []
    for backend in ("legacy", "current", "current", "legacy", "legacy", "current"):
        result = subprocess.run([sys.executable, "-m", "benchmarks.browser_domains",
            "--backend", backend, "--file", str(args.file)],
            capture_output=True, text=True, timeout=60, check=True)
        rows.append(json.loads(result.stdout))
    if len({row["result_sha256"] for row in rows}) != 1:
        raise RuntimeError("Parser outputs differ")
    if hashlib.sha256(args.file.read_bytes()).hexdigest() != before:
        raise RuntimeError("Input changed during measurement")
    keys = ("median_ms", "process_peak_rss_mib", "traced_peak_bytes")
    report = {"platform": platform.platform(), "file_bytes": args.file.stat().st_size,
        "file_sha256": before, "rows": rows,
        "summary": {backend: {key: statistics.median(row[key] for row in rows if row["backend"] == backend)
                              for key in keys} for backend in ("legacy", "current")},
        "limits": "Existing local hosts snapshot, unchanged SHA-256; no refresh/network/browser/model. Three fresh processes per parser, alternating order, five parses each. Process high-water RSS measured before a separate tracemalloc run; includes interpreter/imports and allocator retention, not Chrome or whole-app physical memory. No Rust/C++ parser compared."}
    Path(__file__).with_name("browser-domain-results.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
