"""Read-only setup/resource diagnostics; never starts workers or loads models."""

import json
import importlib.util
import os
from pathlib import Path
import platform
import re
import resource
import shutil
import subprocess
import sys

from gemma_config import config_path, load, path_setting, setting
from model_profiles import active_profile, PROFILES
from voice.apple_transcription import configured_backend
from voice.retention import warm_enabled

ROOT = Path(__file__).resolve().parents[1]


def _capture(command: list[str]) -> str | None:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=2, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def memory() -> dict:
    total = load(config_path()).getint("hardware", "memory_bytes") or None
    free, inactive = None, None
    if platform.system() == "Darwin":
        if total is None and not config_path().is_file():
            amount = _capture(["sysctl", "-n", "hw.memsize"])
            if amount and amount.isdigit():
                total = int(amount)
        text = _capture(["vm_stat"]) or ""
        page = re.search(r"page size of (\d+) bytes", text)
        if page:
            for label in ("free", "inactive"):
                value = re.search(rf"Pages {label}:\s+(\d+)", text)
                amount = int(value.group(1))*int(page.group(1)) if value else None
                if label == "free": free = amount
                else: inactive = amount
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {"total_bytes": total, "free_page_bytes": free, "inactive_page_bytes": inactive,
            "process_peak_rss_bytes": peak if sys.platform == "darwin" else peak*1024,
            "limits": "Free/inactive pages are separate OS counters, not a safe model budget. RSS is this process high-water mark, not total app/Metal/OS-service physical memory."}


def asset(name: str, path: Path, required: bool, action: str, *, executable: bool = False) -> dict:
    try:
        size = path.stat().st_size if path.is_file() else 0
        ready = bool(size) and (not executable or os.access(path, os.X_OK))
    except OSError:
        size, ready = None, False
    try:
        display = str(path.relative_to(ROOT))
    except ValueError:
        display = str(path).replace(str(Path.home()), "~", 1)
    return {"name": name, "path": display, "required": required, "ready": ready,
            "file_bytes": size, "action": None if ready else action}


def snapshot() -> dict:
    from voice.build_apple_speech import EXECUTABLE as apple_helper
    from voice.build_native_checker import EXECUTABLE as checker, MODEL as checker_model
    from voice_engine import WORKER_PYTHON, ONNX_MODEL, ONNX_VOICES
    errors, sections = [], {name: [] for name in ("chat", "transcription", "checker", "speech", "browser")}
    profile, profile_name = None, None
    try:
        profile = active_profile()
        profile_name = next(name for name, value in PROFILES.items() if value == profile)
    except (OSError, KeyError, ValueError, StopIteration):
        errors.append("Selected Gemma profile is invalid or unreadable; choose small, medium or full during installation.")
    if profile:
        for filename in profile.files:
            sections["chat"].append(asset(filename, profile.directory/filename,
                filename != profile.projector, "Install the selected Gemma profile; no download was attempted."))
    chat_backend = setting('chat', 'backend')
    work_backend = setting('chat', 'work_backend')
    if 'litert' in (chat_backend, work_backend):
        sections['chat'].append(asset('LiteRT worker Python', path_setting('litert','python'),
            True, 'Restore the qualified LiteRT environment or select Native.', executable=True))
        sections['chat'].append(asset('LiteRT bundled model', path_setting('litert','model'),
            True, 'Restore the qualified LiteRT asset or select Native.'))
    for name in ("llama-server", "ffmpeg"):
        executable = shutil.which(name) or shutil.which(name, path="/opt/homebrew/bin:/usr/local/bin")
        sections["chat" if name == "llama-server" else "transcription"].append(
            {"name": name, "ready": executable is not None, "required": True,
             "action": None if executable else "Rerun installation and start with its configured PATH."})
    backend = configured_backend()
    if backend == "apple":
        sections["transcription"].append(asset("Apple speech helper", apple_helper, True,
            "Build Apple speech during installation and explicitly prepare the chosen locale.", executable=True))
    elif backend == "whisper":
        from voice.small_transcription import configured_backend as small_backend
        from voice.build_native_checker import SMALL_EXECUTABLE, SMALL_MODEL
        try:
            if small_backend() == "cpp":
                for name, path in (("C++ small transcriber", SMALL_EXECUTABLE), ("Native small weights", SMALL_MODEL)):
                    sections["transcription"].append(asset(name, path, True,
                        "Rerun voice installation to build native small locally.", executable=path == SMALL_EXECUTABLE))
            else:
                sections["transcription"].append(asset("Whisper small checkpoint", Path.home()/".cache/whisper/small.pt",
                    True, "Prepare the explicit Python small override during installation."))
        except ValueError:
            errors.append("GEMMA_WHISPER_SMALL_BACKEND must be cpp or python.")
    else:
        errors.append("GEMMA_STT_BACKEND must be apple or whisper.")
    checking = os.getenv("GEMMA_TRANSCRIPTION_CHECK", "1") != "0" and backend == "apple"
    checker_backend = setting("asr", "checker_backend", "GEMMA_WHISPER_CHECK_BACKEND")
    if checking:
        if checker_backend == "cpp":
            for name, path in (("C++ checker", checker), ("Native base weights", checker_model)):
                sections["checker"].append(asset(name, path, True, "Rerun voice installation to build the C++ checker locally.", executable=path == checker))
        elif checker_backend == "python":
            sections["checker"].append(asset("Python base checkpoint", Path.home()/".cache/whisper/base.pt",
                True, "Prepare Python base explicitly, or use the default C++ checker."))
        else:
            errors.append("GEMMA_WHISPER_CHECK_BACKEND must be cpp or python.")
    runtime = setting("tts", "runtime", "KOKORO_RUNTIME").lower()
    if runtime == "onnx":
        worker = path_setting('tts', 'onnx_worker_python')
        legacy = False
        if not worker.is_file():
            try:
                legacy = importlib.util.find_spec('kokoro_onnx') is not None
            except (ImportError, ValueError):
                pass
        sections['speech'].append(asset('ONNX worker Python', worker, not legacy,
            'Run the Intel voice installer.', executable=True))
        for path in (ONNX_MODEL, ONNX_VOICES):
            sections["speech"].append(asset(path.name, path, True, "Run the Intel voice installer."))
    else:
        sections["speech"].append(asset("MLX worker Python", WORKER_PYTHON, True,
            "Run the Apple Silicon voice installer.", executable=True))
        directory = path_setting("tts", "mlx_model")
        for filename in ("model.safetensors", "config.json"):
            sections["speech"].append(asset(filename, directory/filename, True, "Build Kokoro during installation."))
    sections["speech"].append(asset("C PCM converter", ROOT/".native-runtime/audio-pcm/libgemma_pcm_c.dylib",
        True, "Rerun installation to compile the C PCM helper on this Mac."))
    voice = setting("tts", "voice", "KOKORO_VOICE")
    if voice not in {"af_heart", "af_bella", "bf_emma"}:
        errors.append("KOKORO_VOICE must be af_heart, af_bella or bf_emma.")
    elif runtime != "onnx":
        sections["speech"].append(asset("Selected Kokoro voice", directory/"voices"/(voice+".safetensors"),
            True, "Build the selected Kokoro voice during installation."))
    if runtime not in {"mlx", "onnx"}:
        errors.append("KOKORO_RUNTIME must be mlx or onnx.")
    sections["browser"].append(asset("Browser worker Python", ROOT/".venv-stagehand315/bin/python",
        True, "Run the browser dependency installation.", executable=True))
    ready = {name: all(item["ready"] for item in items if item["required"])
             for name, items in sections.items()}
    ready["chat"] = ready["chat"] and profile is not None
    ready["transcription"] = ready["transcription"] and backend in {"apple", "whisper"}
    ready["checker"] = ready["checker"] and checker_backend in {"cpp", "python"} if checking else None
    ready["speech"] = ready["speech"] and runtime in {"mlx", "onnx"} and voice in {"af_heart", "af_bella", "bf_emma"}
    return {"platform": {"system": platform.system(), "architecture": platform.machine(), "os": platform.release()},
            "configured": {"profile": profile_name, "context_tokens": profile.context if profile else None,
                "chat_backend": chat_backend,
                "work_backend": work_backend or None,
                "transcription": backend if backend in {"apple", "whisper"} else "invalid",
                "checker": checker_backend if checking and checker_backend in {"cpp", "python"} else "disabled" if not checking else "invalid",
                "speech": runtime if runtime in {"mlx", "onnx"} else "invalid",
                "speech_keep_warm": warm_enabled(),
                "voice": voice if voice in {"af_heart", "af_bella", "bf_emma"} else "invalid"},
            "files_ready": ready, "assets": sections, "errors": errors, "memory": memory(),
            "limits": "File checks only: no worker started, model loaded, build, download, microphone or package importability probe. Apple exact-locale assets, ABI/architecture, running-service health and Chrome readiness are not established."}


if __name__ == "__main__":
    print(json.dumps(snapshot(), indent=2))
