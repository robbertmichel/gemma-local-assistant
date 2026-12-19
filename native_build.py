"""Installation-only native build entry point; never imported by app startup."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / ".native-runtime"
MANIFEST = RUNTIME / "builds.json"


def fingerprint(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def record(component: str, artifact: Path, sources: list[Path], **details) -> None:
    """Record an installation build only after verifying its local architecture."""
    architecture = platform.machine()
    architectures = subprocess.check_output(
        ["lipo", "-archs", str(artifact)], text=True, timeout=15).split()
    if architecture not in architectures:
        raise RuntimeError(f"{component} does not contain local architecture {architecture}")
    data = json.loads(MANIFEST.read_text()) if MANIFEST.is_file() else {}
    data[component] = {"architecture": architecture, "macos": platform.mac_ver()[0],
                       "artifact": str(artifact.relative_to(ROOT)),
                       "artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
                       "source_sha256": fingerprint(sources), **details}
    RUNTIME.mkdir(exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=RUNTIME, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, indent=2)
            handle.write("\n")
        os.replace(temporary, MANIFEST)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def build_apple() -> Path:
    from voice.build_apple_speech import build
    artifact = build()
    sources = [ROOT / "voice/build_apple_speech.py", *sorted((ROOT/"voice/apple_speech").glob("*.swift"))]
    compiler = subprocess.check_output(["xcrun", "swiftc", "--version"], text=True, timeout=15)
    record("apple-speech", artifact, sources, compiler=compiler.strip())
    return artifact


def build_audio_player() -> Path:
    """Install the optional playback experiment without enabling it in the app."""
    destination = RUNTIME / "audio-player"
    destination.mkdir(parents=True, exist_ok=True)
    artifact = destination / "GemmaAudioPlayer"
    sources = sorted((ROOT / "native/audio_player").glob("*.swift"))
    architecture = platform.machine()
    minimum = "11.0" if architecture == "arm64" else "10.15"
    with tempfile.TemporaryDirectory(prefix=".building-", dir=destination) as temporary:
        staged = Path(temporary) / artifact.name
        subprocess.run(["xcrun", "swiftc", "-O", "-whole-module-optimization", "-parse-as-library",
                        "-target", f"{architecture}-apple-macos{minimum}",
                        "-module-cache-path", str(RUNTIME / "swift-module-cache"),
                        *map(str, sources), "-o", str(staged)], check=True)
        architectures = subprocess.check_output(["lipo", "-archs", str(staged)], text=True, timeout=15).split()
        if architecture not in architectures:
            raise RuntimeError("Audio player has the wrong architecture; previous installation preserved")
        compiler = subprocess.check_output(["xcrun", "swiftc", "--version"], text=True, timeout=15).strip()
        os.replace(staged, artifact)
        record("audio-player", artifact, [*sources, Path(__file__)], compiler=compiler, minimum_macos=minimum)
    return artifact


def _compile_pcm(backend: str, artifact: Path) -> tuple[list[Path], str]:
    """Compile into staging; publication happens only after successful checks."""
    import shutil
    source = ROOT / "native/audio_pcm"
    if backend == "c":
        compiler = subprocess.check_output(["xcrun", "--find", "clang"], text=True, timeout=15).strip()
        sdk = subprocess.check_output(["xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True, timeout=15).strip()
        cpu_flag = "-mcpu=native" if platform.machine() == "arm64" else "-march=native"
        subprocess.run([compiler, "-isysroot", sdk, "-O3", cpu_flag, "-Wall", "-Wextra", "-Werror",
                        "-dynamiclib", str(source/"pcm.c"), "-o", str(artifact)], check=True)
        version = subprocess.check_output([compiler, "--version"], text=True, timeout=15)
        sources = [source/"pcm.c", Path(__file__)]
    elif backend == "rust":
        environment = os.environ.copy()
        environment["RUSTFLAGS"] = environment.get("RUSTFLAGS", "") + " -C target-cpu=native"
        target = RUNTIME / "pcm-rust-target"
        subprocess.run(["cargo", "build", "--manifest-path", str(source/"Cargo.toml"),
                        "--target-dir", str(target), "--release", "--locked", "--offline"],
                       env=environment, check=True)
        shutil.copy2(target/"release/libgemma_pcm.dylib", artifact)
        version = subprocess.check_output(["rustc", "--version"], text=True, timeout=15)
        sources = [source/"Cargo.toml", source/"Cargo.lock", source/"src/lib.rs",
                   source/"src/bin/checker_launcher.rs", Path(__file__)]
    else:
        raise ValueError("PCM backend must be c or rust")
    return sources, version.strip()


def build_pcm(backend: str) -> Path:
    destination = RUNTIME / "audio-pcm"
    destination.mkdir(parents=True, exist_ok=True)
    artifact = destination / f"libgemma_pcm_{backend}.dylib"
    with tempfile.TemporaryDirectory(prefix=".building-", dir=destination) as temporary:
        staged = Path(temporary) / artifact.name
        sources, compiler = _compile_pcm(backend, staged)
        architectures = subprocess.check_output(["lipo", "-archs", str(staged)], text=True, timeout=15).split()
        if platform.machine() not in architectures:
            raise RuntimeError("PCM build has the wrong architecture; previous installation was preserved")
        os.replace(staged, artifact)
        record(f"audio-pcm-{backend}", artifact, sources, compiler=compiler, backend=backend)
    return artifact


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apple-speech", action="store_true", help="Compile the Swift helper on this Mac")
    parser.add_argument("--audio-player", action="store_true", help="Compile the optional Swift playback experiment")
    parser.add_argument("--pcm-backend", choices=["c", "rust"], help="Compile a PCM candidate locally")
    parser.add_argument("--whisper-checker", action="store_true", help="Compile the native confidence checker")
    parser.add_argument("--prepare-whisper", action="store_true", help="Installer: fetch/build pinned source and convert cached base weights")
    args = parser.parse_args()
    if platform.system() != "Darwin" or platform.machine() not in {"arm64", "x86_64"}:
        parser.error("Build locally on the destination Apple Silicon or Intel Mac")
    if args.prepare_whisper and not args.whisper_checker:
        parser.error("--prepare-whisper requires --whisper-checker")
    if not args.apple_speech and not args.audio_player and not args.pcm_backend and not args.whisper_checker:
        parser.error("Choose a native component to build")
    if args.apple_speech:
        print(build_apple())
    if args.audio_player:
        print(build_audio_player())
    if args.pcm_backend:
        print(build_pcm(args.pcm_backend))
    if args.whisper_checker:
        from voice.build_native_checker import build
        print(build(prepare=args.prepare_whisper))


if __name__ == "__main__":
    main()
