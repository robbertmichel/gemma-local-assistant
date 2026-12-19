"""Compare upload copy buffers through the existing validated storage API."""

import argparse
import hashlib
import io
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

from werkzeug.datastructures import FileStorage
from web import storage


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def measure(size: int, source: Path, in_memory: bool) -> dict:
    class Upload(FileStorage):
        def save(self, destination, buffer_size=16384):
            super().save(destination, buffer_size=size)
    with tempfile.TemporaryDirectory(prefix="gemma-storage-") as temporary:
        with (io.BytesIO(source.read_bytes()) if in_memory else source.open("rb")) as stream, \
             patch.object(storage, "UPLOADS", Path(temporary)/"uploads"):
            upload = Upload(stream=stream, filename="sample.txt")
            times = []
            for _ in range(5):
                stream.seek(0)
                began = time.perf_counter()
                identifier, _ = storage.save_upload(upload)
                times.append((time.perf_counter()-began)*1000)
                saved = storage.uploaded_path(identifier)
                if saved.stat().st_size != source.stat().st_size:
                    raise RuntimeError("Wrong stored size")
                saved.unlink()
                saved.parent.rmdir()
            scale = 1024**2 if sys.platform == "darwin" else 1024
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/scale
            stream.seek(0)
            tracemalloc.start()
            identifier, _ = storage.save_upload(upload)
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            saved = storage.uploaded_path(identifier)
            output_hash = digest(saved)
    return {"buffer_bytes":size, "in_memory_source":in_memory,
            "input_bytes":source.stat().st_size, "median_ms":round(statistics.median(times), 4),
            "process_peak_rss_mib":round(rss, 2), "traced_peak_bytes":peak,
            "output_sha256":output_hash}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--buffer", type=int)
    parser.add_argument("--file", type=Path)
    parser.add_argument("--memory", action="store_true")
    args = parser.parse_args()
    if args.buffer:
        print(json.dumps(measure(args.buffer, args.file, args.memory)))
        return
    rows = []
    with tempfile.TemporaryDirectory(prefix="gemma-storage-input-") as temporary:
        for size in (32768, 24*1024**2):
            path = Path(temporary)/"sample.txt"
            block = b"English source fixture.\n"*1024
            with path.open("wb") as stream:
                left = size
                while left:
                    portion = block[:min(left,len(block))]
                    stream.write(portion)
                    left -= len(portion)
            before = digest(path)
            buffers = (16384, 65536, 262144)
            for index in range(3):
                for buffer in buffers[index:]+buffers[:index]:
                    command = [sys.executable, "-m", "benchmarks.upload_storage", "--buffer", str(buffer), "--file", str(path)]
                    if size == 32768: command.append("--memory")
                    child = subprocess.run(command, capture_output=True, text=True, timeout=60, check=True)
                    row = json.loads(child.stdout)
                    if row["output_sha256"] != before:
                        raise RuntimeError("Stored content changed")
                    rows.append(row)
            if digest(path) != before:
                raise RuntimeError("Source changed")
    keys = ("median_ms", "process_peak_rss_mib", "traced_peak_bytes")
    summary = [{"input_bytes":size, "buffer_bytes":buffer, **{key: statistics.median(r[key]
        for r in rows if r["input_bytes"] == size and r["buffer_bytes"] == buffer) for key in keys}}
        for size in (32768,24*1024**2) for buffer in (16384,65536,262144)]
    report = {"rows":rows, "summary":summary,
        "limits":"Existing storage API and Werkzeug copy, synthetic32KiB BytesIO/24MiB disk stream. Three fresh processes per buffer/size with rotating order; five saves each. File content and input hashes match. RSS includes imports/fixture/allocator, before separate traced save; excludes web-server multipart parsing and whole-app memory. No C++/Rust alternative tested; no app/model/user files."}
    Path(__file__).with_name("upload-storage-results.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
