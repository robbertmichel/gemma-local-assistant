"""Measure an existing whisper.cpp CLI process; no installs or downloads."""

import argparse
import json
from pathlib import Path
import platform
import resource
import subprocess
import time


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.binary, args.model, args.audio):
        if not path.is_file():
            parser.error(f"Missing input: {path}")
    command = [str(args.binary.resolve()), "-m", str(args.model.resolve()),
               "-t", "4", "-ng", "-nf", "-bs", "1", "-bo", "1", "-l", "auto",
               "--prompt", "Hey Gemma. Bye Gemma.", *[str(args.audio.resolve())]*3]
    began = time.perf_counter()
    result = subprocess.run(command, capture_output=True, text=True, timeout=180, check=True)
    elapsed = time.perf_counter()-began
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    report = {"platform": platform.platform(), "threads": 4, "device": "cpu",
              "files_in_one_process": 3, "wall_seconds_including_load": round(elapsed,3),
              "peak_child_rss_mib": round(rss/(1024**2 if platform.system()=="Darwin" else 1024),2),
              "timing_log": [line for line in result.stderr.splitlines() if "whisper_print_timings:" in line],
              "limits": "CLI child high-water RSS; not total app memory. Converted F16 weights vs PyTorch FP32 execution. No quality equivalence claim."}
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
