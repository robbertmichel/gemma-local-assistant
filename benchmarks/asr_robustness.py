"""Probe a consented ASR clip at lower volume and with deterministic added noise."""

import argparse
import array
import hashlib
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import wave

ROOT = Path(__file__).resolve().parents[1]


def transform(samples: array.array, variant: str) -> array.array:
    if not samples or variant not in {"control", "quiet", "noise"}:
        raise ValueError("Require nonempty PCM and control/quiet/noise variant")
    gain = 0.25 if variant == "quiet" else 1.0
    sigma = math.sqrt(sum(x*x for x in samples)/len(samples))/10 if variant == "noise" else 0
    generator = random.Random(42)
    return array.array("h", (max(-32768, min(32767, round(x*gain+(generator.gauss(0, sigma) if sigma else 0))))
                            for x in samples))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--locale", default="en-US")
    parser.add_argument("--script-formats", action="store_true")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--backends", nargs="+", choices=["apple", "cpp", "python"], default=["apple", "cpp"])
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    report = {"variants": {}, "seed": 42,
              "limits": "Synthetic perturbations of one speaker; not other accents, real room noise, VAD or whole-app memory qualification. Noise targets 20 dB whole-clip signal/noise RMS before clipping; quiet gain 0.25 (-12.04 dB)."}
    with args.audio.open("rb") as source:
        report["original_sha256"] = hashlib.file_digest(source, "sha256").hexdigest()
    with tempfile.TemporaryDirectory(prefix="gemma-asr-robustness-") as temporary:
        directory = Path(temporary)
        control = directory/"decoded.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(args.audio.resolve()),
                        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(control)], check=True, timeout=30)
        with wave.open(str(control), "rb") as audio:
            samples = array.array("h", audio.readframes(audio.getnframes()))
        if sys.byteorder != "little": samples.byteswap()
        for variant in ("control", "quiet", "noise"):
            clip, output = directory/(variant+".wav"), directory/(variant+".json")
            changed = transform(samples, variant)
            if sys.byteorder != "little": changed.byteswap()
            with wave.open(str(clip), "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                audio.writeframes(changed.tobytes())
            command = [sys.executable, "-m", "benchmarks.asr_live_sample", "--audio", str(clip),
                       "--reference", str(args.reference.resolve()), "--output", str(output),
                       "--runs", str(args.runs), "--locale", args.locale,
                       "--capture-description", "Synthetic "+variant+" variant of owner-authorised recording"]
            if args.script_formats: command.append("--script-formats")
            command.extend(["--backends", *args.backends])
            subprocess.run(command, cwd=ROOT, stdout=subprocess.DEVNULL, check=True, timeout=450*args.runs)
            report["variants"][variant] = json.loads(output.read_text())
    args.output.write_text(json.dumps(report, indent=2)+"\n")
    print("Wrote", args.output)


if __name__ == "__main__":
    main()
