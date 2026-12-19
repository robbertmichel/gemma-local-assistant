"""Compare original traversal against current scanner and full local FTS path."""

import argparse
import json
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from unittest.mock import patch

from web import document_search as search


def legacy_files():
    # Original project scanner, retained only to reproduce the comparison.
    found = {}
    search.FOLDER.mkdir(exist_ok=True)
    for path in search.FOLDER.rglob("*"):
        if not path.is_file() or path.is_symlink() or path.suffix.lower() not in search.SUFFIXES:
            continue
        relative = path.relative_to(search.FOLDER)
        if (any(part.startswith(".") for part in relative.parts)
                or not path.resolve().is_relative_to(search.FOLDER.resolve())
                or not 0 < path.stat().st_size <= search.MAX_BYTES):
            continue
        found[relative.as_posix()] = path
    return found


def timed(action, runs=5):
    samples = []
    for _ in range(runs):
        began = time.perf_counter()
        result = action()
        samples.append((time.perf_counter()-began)*1000)
    return round(statistics.median(samples), 3), result


def measure(backend: str, folder: Path, database: Path):
    original = search._files
    scanner = legacy_files if backend == "legacy" else original
    with patch.object(search, "FOLDER", folder), patch.object(search, "DB", database), \
         patch.object(search, "_files", scanner):
        names = sorted(scanner())
        scan_ms, _ = timed(scanner)
        began = time.perf_counter()
        cold = search.refresh_index()
        index_ms = (time.perf_counter()-began)*1000
        warm_ms, warm = timed(search.refresh_index)
        query_ms, found = timed(lambda: search.search_documents("needle interoperability"))
        if cold["files"] != 500 or warm["updated"] != 0 or len(found) != 6:
            raise RuntimeError("Unexpected index/search result")
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2
        tracemalloc.start()
        held = scanner()
        _, scan_bytes = tracemalloc.get_traced_memory()
        del held
        tracemalloc.stop()
        return {"backend": backend, "scan_ms": scan_ms, "scan_traced_bytes": scan_bytes,
                "initial_index_ms": round(index_ms, 3), "unchanged_refresh_ms": warm_ms,
                "full_query_ms": query_ms, "files": len(names),
                "peak_process_rss_mib": round(rss, 2),
                "result_files": sorted(item["file"] for item in found)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["legacy", "current"])
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--database", type=Path)
    args = parser.parse_args()
    if args.backend:
        print(json.dumps(measure(args.backend, args.folder, args.database)))
        return
    rows = []
    with tempfile.TemporaryDirectory(prefix="gemma-search-bench-") as temporary:
        root = Path(temporary)
        folder = root/"files"
        folder.mkdir()
        hidden = folder/".cache"
        hidden.mkdir()
        for i in range(500):
            (folder/f"doc{i:04}.md").write_text(f"[Page {i+1}]\nneedle interoperability record {i}\n")
            (hidden/f"private{i}.txt").write_text("must not index")
        for index, backend in enumerate(("legacy", "current", "current", "legacy", "legacy", "current")):
            child = subprocess.run([sys.executable, "-m", "benchmarks.document_search_comparison",
                                    "--backend", backend, "--folder", str(folder),
                                    "--database", str(root/f"{index}-{backend}.sqlite")],
                                   capture_output=True, text=True, timeout=120, check=True)
            rows.append(json.loads(child.stdout))
    keys = ("scan_ms", "scan_traced_bytes", "initial_index_ms", "unchanged_refresh_ms", "full_query_ms", "peak_process_rss_mib")
    summary = {backend: {key: round(statistics.median(row[key] for row in rows if row["backend"] == backend), 3)
                         for key in keys} for backend in ("legacy", "current")}
    report = {"platform": platform.platform(), "rows": rows, "summary": summary,
              "same_result_files": all(row["result_files"] == rows[0]["result_files"] for row in rows),
              "limits": "Synthetic 500 visible/500 hidden files; three fresh processes per backend in alternating order, five warm batches per process. Initial index includes OS/SQLite IO and is noisy. RSS includes interpreter/imports/SQLite before tracemalloc; not whole-app physical memory. No Rust/C port of orchestration tested."}
    Path(__file__).with_name("document-search-comparison.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
