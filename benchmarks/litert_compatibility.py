"""Probe current GGUF files with isolated LiteRT engines; never download weights."""

import argparse
import importlib.metadata
import json
from pathlib import Path
import platform
import resource
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from model_profiles import MEDIUM, FULL


def worker(model: str, backend: str) -> None:
    import litert_lm

    started = time.monotonic()
    record = {"model": model, "backend": backend}
    try:
        with litert_lm.Engine(
            model_path=model,
            backend=getattr(litert_lm.Backend, backend.upper())(),
            max_num_tokens=16384,
            cache_dir=str(ROOT / ".native-runtime/litert-test/cache"),
        ) as engine:
            record["loaded"] = True
            record["load_s"] = time.monotonic() - started
            with engine.create_conversation(max_output_tokens=16) as conversation:
                record["answer"] = str(conversation.send_message("Reply with OK only."))
    except Exception as error:
        record.update(loaded=False, error_type=type(error).__name__, error=str(error))
    record["elapsed_s"] = time.monotonic() - started
    record["peak_process_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(record), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=2, metavar=("MODEL", "BACKEND"))
    args = parser.parse_args()
    if args.worker:
        worker(*args.worker)
        return
    result = {
        "platform": platform.platform(), "python": sys.version,
        "packages": {name: importlib.metadata.version(name) for name in (
            "litert-lm-nightly", "litert-lm-api-nightly",
            "ai-edge-litert-sdk-apple-coreai-nightly", "coreai-core")},
        "scope": "Current installed GGUF files only; format/load probe, not a speed benchmark",
        "runs": [],
    }
    for profile in (MEDIUM, FULL):
        model = profile.target
        for backend in ("npu", "gpu"):
            row = {"model": str(model.relative_to(ROOT)), "backend": backend,
                   "exists": model.is_file()}
            if model.is_file():
                row["file_bytes"] = model.stat().st_size
                with model.open("rb") as stream:
                    row["magic_hex"] = stream.read(8).hex()
                started = time.monotonic()
                try:
                    process = subprocess.run(
                        [sys.executable, __file__, "--worker", str(model), backend],
                        capture_output=True, text=True, timeout=30, cwd=ROOT,
                    )
                    row.update(returncode=process.returncode, stdout=process.stdout,
                               stderr=process.stderr)
                except subprocess.TimeoutExpired:
                    row["error"] = "30-second probe timeout; worker killed and waited"
                row["wall_s"] = time.monotonic() - started
            result["runs"].append(row)
            print(json.dumps(row), flush=True)
            (ROOT / "benchmarks/litert-compatibility-results.json").write_text(
                json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
