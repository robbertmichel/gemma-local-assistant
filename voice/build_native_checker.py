"""Installation-only build of the file-only whisper.cpp confidence bridge."""

from pathlib import Path
from gemma_config import path_setting
import os
import platform
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".native-runtime/whisper.cpp"
REVISION = "c331e9ca30b539cb5104150cabd654b6d6cd011c"
LIBRARIES = SOURCE / "build-cpu/bin"
MODEL = path_setting("asr", "base_model")
EXECUTABLE = ROOT / ".native-runtime/whisper-checker/GemmaWhisperCheck"
SMALL_MODEL = path_setting("asr", "small_model")
SMALL_EXECUTABLE = ROOT / ".native-runtime/whisper-small/GemmaWhisperSmall"


def prepare_dependencies(model_size: str = "base") -> None:
    """Explicit installer operation; never called during transcription."""
    if model_size not in {"base", "small"}:
        raise ValueError("Prepare only the qualified base or small model")
    import importlib.util
    import sys
    if not SOURCE.exists():
        SOURCE.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--filter=blob:none", "--no-checkout",
                        "https://github.com/ggml-org/whisper.cpp.git", str(SOURCE)], check=True)
        subprocess.run(["git", "-C", str(SOURCE), "checkout", "--detach", REVISION], check=True)
    revision = subprocess.check_output(["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True).strip()
    if revision != REVISION:
        raise RuntimeError("Existing Whisper source is a different revision; it was not overwritten")
    subprocess.run(["git", "-C", str(SOURCE), "diff", "--quiet", "HEAD"], check=True)
    sdk = subprocess.check_output(["xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True).strip()
    subprocess.run(["cmake", "-S", str(SOURCE), "-B", str(SOURCE/"build-cpu"),
                    "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_OSX_SYSROOT={sdk}",
                    f"-DCMAKE_OSX_ARCHITECTURES={platform.machine()}", "-DBUILD_SHARED_LIBS=ON",
                    "-DGGML_NATIVE=ON", "-DGGML_ACCELERATE=ON", "-DGGML_BLAS=ON",
                    "-DGGML_BLAS_VENDOR=Apple", "-DGGML_METAL=OFF", "-DGGML_OPENMP=OFF",
                    "-DWHISPER_BUILD_TESTS=OFF", "-DWHISPER_BUILD_EXAMPLES=OFF",
                    "-DWHISPER_BUILD_SERVER=OFF", "-DWHISPER_CURL=OFF"], check=True)
    subprocess.run(["cmake", "--build", str(SOURCE/"build-cpu"), "--target", "whisper", "-j", "2"], check=True)
    weights = Path.home()/f".cache/whisper/{model_size}.pt"
    destination = MODEL if model_size == "base" else SMALL_MODEL
    spec = importlib.util.find_spec("whisper")
    if not weights.is_file() or spec is None or spec.origin is None:
        raise RuntimeError(f"Cache multilingual Whisper {model_size} and install openai-whisper before preparing native weights")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".convert-", dir=destination.parent) as temporary:
        subprocess.run([sys.executable, str(SOURCE/"models/convert-pt-to-ggml.py"), str(weights),
                        str(Path(spec.origin).parent.parent), temporary], check=True)
        os.replace(Path(temporary)/"ggml-model.bin", destination)


def build(prepare: bool = False, *, model_size: str = "base") -> Path:
    if model_size not in {"base", "small"}:
        raise ValueError("Build the multilingual base checker or small transcriber")
    executable = EXECUTABLE if model_size == "base" else SMALL_EXECUTABLE
    if prepare:
        prepare_dependencies(model_size)
    revision = subprocess.check_output(["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True).strip()
    if revision != REVISION:
        raise RuntimeError("Whisper source differs from the assessed pin; preserve it and check installation")
    subprocess.run(["git", "-C", str(SOURCE), "diff", "--quiet", "HEAD"], check=True)
    if not (LIBRARIES/"libwhisper.dylib").is_file():
        raise RuntimeError("Native Whisper library missing; rerun installation with dependency preparation")
    compiler = subprocess.check_output(["xcrun", "--find", "clang++"], text=True, timeout=15).strip()
    sdk = subprocess.check_output(["xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True, timeout=15).strip()
    source = ROOT / "native/whisper_check/main.cpp"
    executable.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".building-", dir=executable.parent) as temporary:
        staged = Path(temporary)/executable.name
        subprocess.run([compiler, "-isysroot", sdk, "-O3", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                        *(["-DGEMMA_WHISPER_SMALL"] if model_size == "small" else []),
                        "-I", str(SOURCE/"include"), "-I", str(SOURCE/"ggml/include"), str(source),
                        "-L", str(LIBRARIES), "-lwhisper", f"-Wl,-rpath,{LIBRARIES}",
                        "-o", str(staged)], check=True)
        architectures = subprocess.check_output(["lipo", "-archs", str(staged)], text=True, timeout=15).split()
        if platform.machine() not in architectures:
            raise RuntimeError("Native checker has the wrong architecture")
        os.replace(staged, executable)
    from native_build import record
    version = subprocess.check_output([compiler, "--version"], text=True, timeout=15).strip()
    record("whisper-checker" if model_size == "base" else "whisper-small", executable, [source, Path(__file__)],
           compiler=version, upstream_revision=revision, model=model_size,
           threads=2 if model_size == "base" else 4, device="cpu")
    return executable
