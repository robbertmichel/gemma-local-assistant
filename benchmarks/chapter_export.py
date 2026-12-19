"""Compare chapter assembly/writes with synthetic already-extracted sections."""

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
import types
from unittest.mock import patch

import pdf_chapter_export as current
from pdf_sections import PdfSection

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = "929b6c6"


def reference():
    source = subprocess.check_output(["git", "show", f"{REFERENCE}:pdf_chapter_export.py"],
                                     cwd=ROOT, text=True, timeout=5)
    module = types.ModuleType("reference_chapter_export")
    exec(compile(source, "reference_chapter_export", "exec"), module.__dict__)
    return module, hashlib.sha256(source.encode()).hexdigest()


def sections(count: int):
    for i in range(count):
        yield PdfSection("Chapter 1", i+1, i+1, f"[Page {i+1}]\nEvidence café {i}: "+"x"*17000)


def measure(mode: str, count: int) -> dict:
    original, source_hash = reference()
    module = original if mode == "legacy" else current
    with tempfile.TemporaryDirectory(prefix="gemma-export-bench-") as temporary:
        root = Path(temporary)
        source = root/"fixture.pdf"
        source.write_bytes(b"Synthetic sections replace PDF parsing in this test")
        with patch.object(module, "FOLDER", root/"output"), \
             patch.object(module, "reviewed_page_text", return_value={}), \
             patch.object(module, "pdf_sections", side_effect=lambda *_: sections(count)):
            times = []
            for _ in range(5):
                began = time.perf_counter()
                files = module.export_chapters(str(source))
                times.append((time.perf_counter()-began)*1000)
            scale = 1024**2 if sys.platform == "darwin" else 1024
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/scale
            tracemalloc.start()
            files = module.export_chapters(str(source))
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            if len(files) != 1 or list((root/"output").rglob("*.tmp")):
                raise RuntimeError("Wrong export or leftover temporary file")
            digest = hashlib.sha256(files[0].read_bytes()).hexdigest()
            size = files[0].stat().st_size
    return {"mode":mode, "sections":count, "median_ms":round(statistics.median(times), 3),
            "process_peak_rss_mib":round(rss, 2), "traced_peak_bytes":peak,
            "output_bytes":size, "output_sha256":digest, "reference_source_sha256":source_hash}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("legacy", "current"))
    parser.add_argument("--sections", type=int, default=10)
    args = parser.parse_args()
    if args.mode:
        print(json.dumps(measure(args.mode, args.sections)))
        return
    rows = []
    for count in (10, 1000):
        for mode in ("legacy", "current", "current", "legacy", "legacy", "current"):
            child = subprocess.run([sys.executable, "-m", "benchmarks.chapter_export",
                "--mode", mode, "--sections", str(count)], capture_output=True, text=True,
                timeout=60, check=True)
            rows.append(json.loads(child.stdout))
        if len({r["output_sha256"] for r in rows if r["sections"] == count}) != 1:
            raise RuntimeError("Export bytes differ")
    keys = ("median_ms", "process_peak_rss_mib", "traced_peak_bytes")
    summary = [{"sections":count, **{mode: {key: statistics.median(r[key] for r in rows
        if r["mode"] == mode and r["sections"] == count) for key in keys}
        for mode in ("legacy", "current")}} for count in (10, 1000)]
    report = {"reference":REFERENCE, "rows":rows, "summary":summary,
        "limits":"Synthetic extracted sections for one chapter; excludes PDF parsing/review/model. Three fresh processes per option/size, alternating order; five exports each, including atomic local file replacement. Process high-water RSS measured before separate traced export; includes fixture/imports/allocator, not whole-app physical memory. Output bytes match by hash. Does not remove retained section strings or qualify complex PDF layout. No C++/Rust alternative tested; Python uses native file/encoding routines."}
    Path(__file__).with_name("chapter-export-results.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
