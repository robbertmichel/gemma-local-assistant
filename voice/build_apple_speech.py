"""Build Gemma's optional file-only Apple speech helper; no model downloads."""

import os
from pathlib import Path
import platform
import plistlib
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / ".native-runtime" / "Gemma Speech.app"
EXECUTABLE = BUNDLE / "Contents" / "MacOS" / "GemmaSpeech"
IDENTIFIER = "com.gemma.speech-helper"


def build() -> Path:
    if platform.system() != "Darwin" or platform.machine() not in {"arm64", "x86_64"}:
        raise RuntimeError("Build the helper locally on an Apple Silicon or Intel Mac")
    runtime = ROOT / ".native-runtime"
    runtime.mkdir(exist_ok=True)
    sources = Path(__file__).resolve().parent / "apple_speech"
    EXECUTABLE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="apple-speech-", dir=runtime) as temporary:
        compiled = Path(temporary) / "GemmaSpeech"
        subprocess.run([
            "xcrun", "swiftc", "-O", "-whole-module-optimization", "-parse-as-library",
            "-target", f"{platform.machine()}-apple-macos26.0",
            "-module-cache-path", str(runtime / "swift-module-cache"),
            str(sources / "Analysis.swift"), str(sources / "Main.swift"),
            "-o", str(compiled)], check=True)
        os.replace(compiled, EXECUTABLE)
    metadata = {"CFBundleIdentifier": IDENTIFIER, "CFBundleExecutable": EXECUTABLE.name,
                "CFBundleName": "Gemma Speech", "CFBundlePackageType": "APPL",
                "CFBundleVersion": "1", "CFBundleShortVersionString": "0.1",
                "LSMinimumSystemVersion": "26.0", "LSUIElement": True,
                "NSSpeechRecognitionUsageDescription":
                    "Gemma transcribes recordings you choose using on-device Apple speech models."}
    with (BUNDLE / "Contents" / "Info.plist").open("wb") as handle:
        plistlib.dump(metadata, handle)
    subprocess.run(["codesign", "--force", "--sign", "-", "--identifier", IDENTIFIER,
                    str(BUNDLE)], check=True)
    subprocess.run(["codesign", "--verify", "--strict", str(BUNDLE)], check=True)
    return EXECUTABLE


if __name__ == "__main__":
    print(build())
