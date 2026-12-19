"""Synthetic, file-only baselines for remaining module boundaries. No models."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import resource
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc

CASES = ("speech_text", "sentences", "transcript_compare", "wake_filter", "context_filter",
         "document_chunks", "pdf_pypdf", "pdf_pymupdf", "excel_stream", "excel_eager", "excel_audit")


def action_for(name: str, folder: Path):
    text = "# Heading\n**Hello world.** Dr. Smith said yes. [Source](https://example.com)\n" * 50
    if name in {"speech_text", "sentences"}:
        from voice.speech_text import prepare_for_speech, complete_sentences
        return lambda: (prepare_for_speech if name == "speech_text" else complete_sentences)(text)
    if name == "transcript_compare":
        from voice.transcription_check import compare
        return lambda: compare("Keep the invoice for 15 euros", {"text": "Delete the invoice for 50 euros", "reliable": True})
    if name == "wake_filter":
        from voice.transcription import wake_text
        segments = [{"text": "Hey Gemma", "no_speech_prob": 0.1,
                     "avg_logprob": -0.2, "compression_ratio": 1.0}] * 20
        return lambda: wake_text({"segments": segments})
    if name == "context_filter":
        from web.context_filter import relevant_history
        history = [{"role": "user", "content": "DAMA task" if i % 2 else "A normal chat"} for i in range(100)]
        return lambda: relevant_history("What is a city builder?", history)
    if name == "document_chunks":
        from web.document_search import _chunks
        return lambda: list(_chunks("plain searchable paragraph " * 4000))
    if name == "pdf_pypdf":
        from pypdf import PdfReader
        return lambda: "\n".join(page.extract_text() or "" for page in PdfReader(folder/"sample.pdf").pages)
    if name == "pdf_pymupdf":
        import pymupdf
        def pdf_text():
            with pymupdf.open(folder/"sample.pdf") as doc:
                return "\n".join(page.get_text("text") for page in doc)
        return pdf_text
    if name.startswith("excel_"):
        if name == "excel_audit":
            from web.workbook_audit import audit_path
            return lambda: audit_path(folder/"sample.xlsx")
        from openpyxl import load_workbook
        def values():
            book = load_workbook(folder/"sample.xlsx", read_only=name == "excel_stream", data_only=True)
            try:
                return list(book.active.iter_rows(values_only=True))
            finally:
                book.close()
        return values
    raise ValueError(name)


def fixtures(folder: Path) -> None:
    import pymupdf
    from openpyxl import Workbook
    with pymupdf.open() as doc:
        for index in range(30):
            page = doc.new_page()
            page.insert_text((72, 72), f"Page {index+1}\n" + "A simple record with amount 123.45.\n" * 20)
        doc.save(folder/"sample.pdf")
    book = Workbook()
    book.active.append(["Transaction ID", "Amount", "Balance after"])
    for row in range(1, 2001):
        book.active.append([row, 1, row])
    book.save(folder/"sample.xlsx")
    book.close()


def measure(name: str, folder: Path) -> dict:
    action = action_for(name, folder)
    divisor = 1024**2 if sys.platform == "darwin" else 1024
    baseline = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor
    result = action()
    if name.startswith("pdf_"):
        canonical = " ".join(re.findall(r"\w+", result))
    else:
        canonical = json.dumps(result, sort_keys=True, default=str)
    output_hash = hashlib.sha256(canonical.encode()).hexdigest()
    del result
    number = 1 if name.startswith(("pdf_", "excel_")) else 100
    samples = []
    for _ in range(5):
        start = time.perf_counter()
        for _ in range(number):
            action()
        samples.append((time.perf_counter()-start)*1000/number)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor
    tracemalloc.start()
    result = action()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"module": name, "median_ms": round(statistics.median(samples), 4),
            "baseline_peak_rss_mib": round(baseline, 2), "peak_rss_mib": round(rss, 2),
            "peak_traced_bytes": peak, "output_sha256": output_hash}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--folder", type=Path)
    args = parser.parse_args()
    if args.case:
        if not args.folder:
            parser.error("--case requires --folder")
        print(json.dumps(measure(args.case, args.folder)))
        return
    rows = []
    with tempfile.TemporaryDirectory(prefix="gemma-boundary-bench-") as temporary:
        folder = Path(temporary)
        fixtures(folder)
        before = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}
        for name in CASES:
            process = subprocess.run([sys.executable, "-m", "benchmarks.module_boundaries",
                                      "--case", name, "--folder", str(folder)],
                                     capture_output=True, text=True, timeout=120, check=True)
            rows.append(json.loads(process.stdout))
        after = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}
        if before != after:
            raise RuntimeError("Read-only benchmark changed its input")
    hashes = {row["module"]: row["output_sha256"] for row in rows}
    report = {"platform": platform.platform(), "python": platform.python_version(),
              "pdf_normalized_equal": hashes["pdf_pypdf"] == hashes["pdf_pymupdf"],
              "excel_values_equal": hashes["excel_stream"] == hashes["excel_eager"],
              "inputs_unchanged": True, "rows": rows,
              "limits": "Synthetic fixtures only: 30 simple PDF pages, 2000 transaction rows. Five warm timing batches in fresh process per module; no cold-cache or whole-app claim. RSS excludes parent fixture generation, includes module imports and retained allocators; measured before tracemalloc. Traced allocations exclude native allocations. No alternative-language winner from a baseline alone."}
    Path(__file__).with_name("module-boundaries.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
