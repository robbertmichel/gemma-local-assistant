"""Read-only formula-heavy audit comparison against the original project code."""

import argparse
import hashlib
import io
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
import types
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import Workbook
from web.workbook_audit import audit_path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "7bfdd8a99cafb5c80d32bb4350d4942440f12234"
BASELINE_SHA = "25ed979ef1a34760b8896e9532b61a7fd31df97bcdbcbc10aa98eb6d72d7068d"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def fixture(path: Path, rows: int = 2000, repeats: int = 40) -> None:
    book = Workbook()
    for row in range(1, rows+1):
        book.active.cell(row, 1, row)
    for row in range(1, repeats+1):
        book.active.cell(row, 2, f"=SUM(A1:A{rows})")
    stream = io.BytesIO()
    book.save(stream)
    book.close()
    with ZipFile(stream) as source, ZipFile(path, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == "xl/worksheets/sheet1.xml":
                xml = ET.fromstring(data)
                for cell in xml.iter(NS+"c"):
                    if cell.find(NS+"f") is not None:
                        cached = cell.find(NS+"v")
                        if cached is None:
                            cached = ET.SubElement(cell, NS+"v")
                        cached.text = str(rows*(rows+1)//2 + (cell.get("r") == "B1"))
                data = ET.tostring(xml)
            target.writestr(info, data)


def legacy_auditor():
    source = subprocess.check_output(["git", "show", f"{BASELINE}:web/workbook_audit.py"], cwd=ROOT)
    if hashlib.sha256(source).hexdigest() != BASELINE_SHA:
        raise RuntimeError("Original audit source fingerprint differs")
    module = types.ModuleType("legacy_workbook_audit")
    exec(compile(source, "legacy_workbook_audit", "exec"), module.__dict__)
    return module.audit_path


def measure(backend: str, path: Path) -> dict:
    action = legacy_auditor() if backend == "legacy" else audit_path
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    result = action(path)
    if result["finding_counts"].get("sum_mismatch") != 1:
        raise RuntimeError("Fixture mismatch not detected")
    samples = []
    for _ in range(5):
        began = time.perf_counter()
        action(path)
        samples.append((time.perf_counter()-began)*1000)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2
    tracemalloc.start()
    action(path)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    if before != hashlib.sha256(path.read_bytes()).hexdigest():
        raise RuntimeError("Audit changed the source workbook")
    return {"backend": backend, "median_ms": round(statistics.median(samples), 3),
            "peak_process_rss_mib": round(rss, 2), "peak_traced_bytes": peak,
            "result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
            "source_unchanged": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["legacy", "current"])
    parser.add_argument("--input", type=Path)
    args = parser.parse_args()
    if args.backend:
        print(json.dumps(measure(args.backend, args.input)))
        return
    rows = []
    with tempfile.TemporaryDirectory(prefix="gemma-audit-bench-") as temporary:
        path = Path(temporary)/"sample.xlsx"
        fixture(path)
        for backend in ("legacy", "current", "current", "legacy", "legacy", "current"):
            child = subprocess.run([sys.executable, "-m", "benchmarks.workbook_audit_comparison",
                                    "--backend", backend, "--input", str(path)], cwd=ROOT,
                                   capture_output=True, text=True, timeout=120, check=True)
            rows.append(json.loads(child.stdout))
    fields = ("median_ms", "peak_process_rss_mib", "peak_traced_bytes")
    summary = {backend: {key: round(statistics.median(row[key] for row in rows if row["backend"] == backend), 3)
                         for key in fields} for backend in ("legacy", "current")}
    report = {"platform": platform.platform(), "baseline_revision": BASELINE,
              "rows": rows, "summary": summary,
              "same_full_report": len({row["result_sha256"] for row in rows}) == 1,
              "limits": "Synthetic 2000 numeric rows, 40 repeated SUM ranges, one deliberately wrong cached total. Three fresh processes per option, five warm batches, alternating order. Current cache is bounded at 128 ranges per sheet/audit. Process RSS excludes input creation and is captured before tracemalloc; not whole-app physical memory. No native arithmetic port or arbitrary formula recalculation."}
    Path(__file__).with_name("workbook-audit-comparison.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
