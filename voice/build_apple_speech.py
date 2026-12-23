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


def _build_candidate(bundle: Path, runtime: Path) -> Path:
    if platform.system() != "Darwin" or platform.machine() not in {"arm64", "x86_64"}:
        raise RuntimeError("Build the helper locally on an Apple Silicon or Intel Mac")
    runtime.mkdir(exist_ok=True)
    sources = Path(__file__).resolve().parent / "apple_speech"
    executable = bundle / "Contents" / "MacOS" / EXECUTABLE.name
    executable.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="apple-speech-", dir=runtime) as temporary:
        compiled = Path(temporary) / "GemmaSpeech"
        subprocess.run([
            "xcrun", "swiftc", "-O", "-whole-module-optimization", "-parse-as-library",
            "-target", f"{platform.machine()}-apple-macos26.0",
            "-module-cache-path", str(runtime / "swift-module-cache"),
            str(sources / "Analysis.swift"), str(sources / "Main.swift"),
            "-o", str(compiled)], check=True)
        os.replace(compiled, executable)
    metadata = {"CFBundleIdentifier": IDENTIFIER, "CFBundleExecutable": executable.name,
                "CFBundleName": "Gemma Speech", "CFBundlePackageType": "APPL",
                "CFBundleVersion": "1", "CFBundleShortVersionString": "0.1",
                "LSMinimumSystemVersion": "26.0", "LSUIElement": True,
                "NSSpeechRecognitionUsageDescription":
                    "Gemma transcribes recordings you choose using on-device Apple speech models."}
    with (bundle / "Contents" / "Info.plist").open("wb") as handle:
        plistlib.dump(metadata, handle)
    subprocess.run(["codesign", "--force", "--sign", "-", "--identifier", IDENTIFIER,
                    str(bundle)], check=True)
    subprocess.run(["codesign", "--verify", "--strict", str(bundle)], check=True)
    return executable


def build() -> Path:
    import shutil
    from uuid import uuid4

    if platform.system() != "Darwin" or platform.machine() not in {"arm64", "x86_64"}:
        raise RuntimeError("Build the helper locally on an Apple Silicon or Intel Mac")
    if BUNDLE.is_symlink() or (BUNDLE.exists() and not BUNDLE.is_dir()):
        raise RuntimeError("Speech bundle path is not a regular app directory")
    runtime = ROOT / ".native-runtime"
    runtime.mkdir(exist_ok=True)
    # Keep recovery outside the temporary tree: a failed rollback must not
    # let TemporaryDirectory delete the previous working installation.
    backup = runtime / f".speech-previous-{uuid4().hex}.app"
    with tempfile.TemporaryDirectory(prefix="speech-install-", dir=runtime) as temporary:
        candidate = Path(temporary) / BUNDLE.name
        _build_candidate(candidate, runtime)
        previous = BUNDLE.exists()
        try:
            if previous:
                os.replace(BUNDLE, backup)
            os.replace(candidate, BUNDLE)
        except BaseException:
            if previous and backup.exists() and not BUNDLE.exists():
                try:
                    os.replace(backup, BUNDLE)
                except OSError as error:
                    raise RuntimeError(f"Speech install rollback failed; previous app retained at {backup}") from error
            raise
        if previous:
            shutil.rmtree(backup)
    return EXECUTABLE


if __name__ == "__main__":
    print(build())
