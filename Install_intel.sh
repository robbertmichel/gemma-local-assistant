#!/usr/bin/env bash
set -euo pipefail

# Intel Mac add-on installer.
#
# This is an Intel add-on. It leaves install_arm.sh and the MLX/Metal setup intact;
# voice_engine.py and local_gemma.py contain opt-in CPU backends used by
# Run_intel.sh.

usage() {
  cat <<'EOF'
Install the CPU chat profile on an Intel Mac.

Usage: bash Install_intel.sh [--profile small|medium|large] [--with-native-whisper]

This installs:
  - MacPorts Python, Tk, CMake, LLVM, llama.cpp, FFmpeg, and eSpeak NG
  - a pinned native CPU llama.cpp build with Apple Accelerate (requires Apple Command Line Tools)
  - the core Python environment
  - the selected Gemma profile
  - Kokoro through ONNX Runtime on the CPU
  - Stagehand browser tools in a separate Python environment

Not installed on Intel:
  - FLUX image generation: the current implementation requires MLX/Metal

Start the app after installation with:
  bash Run_intel.sh
C++ Whisper base checking and small transcription are compiled locally during installation.
--with-native-whisper is retained for compatibility; it is no longer needed.
EOF
}

profile="small"
profile_explicit=0
with_native_whisper=1
while [[ "$#" -gt 0 ]]; do
  case "$1" in
    --profile)
      case "${2-}" in
        small|medium|large) profile="$2"; profile_explicit=1; shift ;;
        *) printf '%s\n' '--profile requires small, medium, or large.' >&2; exit 2 ;;
      esac ;;
    --with-native-whisper) with_native_whisper=1 ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'Unknown option: %s\n\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

if [[ "${profile}" == "large" ]]; then
  model_profile="full"
else
  model_profile="${profile}"
fi

if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "x86_64" ]]; then
  printf '%s\n' 'This add-on installer is for Intel (x86_64) macOS only.' >&2
  exit 1
fi
export PATH="/opt/local/bin:/opt/local/sbin:$PATH"
if ! command -v port >/dev/null 2>&1; then
  printf '%s\n' 'Install MacPorts for Intel macOS from https://www.macports.org/install.php and run this script again.' >&2
  exit 1
fi

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$project_root"

printf '%s\n' 'Installing Intel-compatible MacPorts packages...'
# MacPorts has no general assume-yes flag for this confirmation, so feed it
# affirmative answers. sudo may still ask for the administrator password once.
port_yes() {
  set +e
  set +o pipefail
  yes | sudo port "$@"
  local port_status=${PIPESTATUS[1]}
  set -o pipefail
  set -e
  return "$port_status"
}

sudo port selfupdate
port_yes upgrade outdated
port_yes install python312 py312-tkinter cmake llvm-22 llama.cpp ffmpeg espeak-ng
export PATH="/opt/local/bin:/opt/local/sbin:$PATH"

printf '%s\n' 'Building native Intel llama.cpp with Apple Accelerate...'
# Pin the revision benchmarked on this Intel Mac; leave MacPorts untouched.
native_revision="1579b0254"
native_source="$project_root/.native-runtime/llama.cpp"
developer_tools="${DEVELOPER_DIR:-/Library/Developer/CommandLineTools}"
if [[ ! -x "$developer_tools/usr/bin/clang" ]]; then
  printf '%s\n' 'Apple Command Line Tools are required. Run xcode-select --install, then rerun this installer.' >&2
  exit 1
fi
export DEVELOPER_DIR="$developer_tools"
native_sdk="$(xcrun --sdk macosx --show-sdk-path)"
mkdir -p "$project_root/.native-runtime"
if [[ ! -d "$native_source" ]]; then
  git clone --filter=blob:none --no-checkout https://github.com/ggml-org/llama.cpp.git "$native_source"
fi
git -C "$native_source" checkout --detach "$native_revision"
cmake -S "$native_source" -B "$native_source/build-native" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER="$developer_tools/usr/bin/clang" \
  -DCMAKE_CXX_COMPILER="$developer_tools/usr/bin/clang++" \
  -DCMAKE_MAKE_PROGRAM="$developer_tools/usr/bin/make" \
  -DCMAKE_OSX_SYSROOT="$native_sdk" \
  -DGGML_NATIVE=ON -DGGML_ACCELERATE=ON -DGGML_METAL=OFF \
  -DGGML_OPENMP=OFF -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON
cmake --build "$native_source/build-native" --target llama-server llama-bench -j 4
"$native_source/build-native/bin/llama-server" --version
export PATH="$native_source/build-native/bin:$PATH"

llvm_config="$(find /opt/local -type f -name LLVMConfig.cmake -print -quit 2>/dev/null || true)"
if [[ -n "$llvm_config" ]]; then
  export LLVM_DIR="$(dirname "$llvm_config")"
fi

python_command="$(command -v python3.12 || true)"
if [[ -z "$python_command" ]]; then
  printf '%s\n' 'MacPorts Python 3.12 was not found on PATH.' >&2
  exit 1
fi
if ! command -v llama-server >/dev/null 2>&1; then
  printf '%s\n' 'llama-server was not found on PATH.' >&2
  exit 1
fi


if [[ ! -x .venv-app/bin/python ]]; then
  "$python_command" -m venv .venv-app
fi
printf '%s\n' 'Updating pip...'
.venv-app/bin/python -m pip install --upgrade pip
printf '%s\n' 'Installing core Python packages...'
.venv-app/bin/python -m pip install -r requirements-intel-app.txt
if [[ "$profile_explicit" -eq 0 && -f "${GEMMA_CONFIG:-$project_root/gemma.ini}" ]]; then
  model_profile="$(.venv-app/bin/python -c 'from gemma_config import setting; print(setting("installation", "profile"))')"
fi
printf '%s\n' 'Detecting hardware and writing unified gemma.ini...'
.venv-app/bin/python configure_install.py --profile "$model_profile" --full-install --check-runtime
printf '%s\n' 'Preparing private browser sign-in; existing credentials are preserved.'
.venv-app/bin/python configure_web_access.py --install
if [[ "${GEMMA_BUILD_DORY:-0}" == 1 ]]; then
  printf '%s\n' 'Building the optional pinned Dory CPU experiment on this Mac; no model is selected.'
  .venv-app/bin/python -m native_build --dory-experiment
fi
printf '%s\n' 'Compiling the selected PCM audio converter for this Mac...'
.venv-app/bin/python -m native_build --pcm-backend c

if [[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 26 ]]; then
  printf '%s\n' 'Building Apple speech and preparing English transcription with a Whisper base checker...'
  .venv-app/bin/python -m native_build --apple-speech
  ".native-runtime/Gemma Speech.app/Contents/MacOS/GemmaSpeech" prepare en-US auto
fi

if [[ "$with_native_whisper" -eq 1 ]]; then
  printf '%s\n' 'Building the default C++ Whisper checker from pinned source on this Mac...'
  .venv-app/bin/python - <<'CACHE_WHISPER'
from pathlib import Path
import whisper
for name in ("base", "small"):
    if not (Path.home()/f".cache/whisper/{name}.pt").is_file():
        model = whisper.load_model(name, device="cpu")
        del model
CACHE_WHISPER
  .venv-app/bin/python -m native_build --whisper-checker --whisper-small --prepare-whisper
fi

printf '%s\n' 'Installing CPU Kokoro through ONNX Runtime...'
# Kokoro declares NumPy 2; Intel Torch needs NumPy 1. Keep both valid.
if [[ ! -x .venv-onnx/bin/python ]]; then
  "$python_command" -m venv .venv-onnx
fi
.venv-onnx/bin/python -m pip install --upgrade pip
.venv-onnx/bin/python -m pip install -r requirements-intel-kokoro.txt
.venv-onnx/bin/python -m pip check
onnx_python="$(.venv-app/bin/python -c 'from gemma_config import path_setting; print(path_setting("tts", "onnx_worker_python"))')"
"$onnx_python" -c 'import kokoro_onnx,numpy; assert int(numpy.__version__.split(".")[0]) >= 2'
# Do not remove the legacy parent package unless its replacement is separate.
"$onnx_python" - "$project_root/.venv-app" <<'CHECK_ONNX_ENV'
from pathlib import Path
import sys
if Path(sys.prefix).resolve() == Path(sys.argv[1]).resolve():
    raise SystemExit('Configure tts.onnx_worker_python in a separate environment.')
CHECK_ONNX_ENV
.venv-app/bin/python -m pip uninstall -y kokoro-onnx
.venv-app/bin/python -m pip check

printf '%s\n' 'Installing Stagehand browser packages...'
# Keep the directory name expected by browser_agent/bridge.py. Intel uses
# MacPorts Python 3.12 here; the suffix is a legacy name, not a version check.
if [[ ! -x .venv-stagehand315/bin/python ]]; then
  "$python_command" -m venv .venv-stagehand315
fi
.venv-stagehand315/bin/python -m pip install --upgrade pip
.venv-stagehand315/bin/python -m pip install -r browser_agent/requirements.txt
.venv-stagehand315/bin/python -c 'from stagehand import Stagehand, local_browser; import browser_agent.agent; print("Stagehand imports OK")'
if [[ ! -d '/Applications/Google Chrome.app' && ! -d "$HOME/Applications/Google Chrome.app" ]]; then
  printf '%s\n' 'Browser setup also needs Google Chrome. Install it from https://www.google.com/chrome/ before using web browsing.'
fi

onnx_model="$(.venv-app/bin/python -c 'from gemma_config import path_setting; print(path_setting("tts", "onnx_model"))')"
onnx_voices="$(.venv-app/bin/python -c 'from gemma_config import path_setting; print(path_setting("tts", "onnx_voices"))')"
mkdir -p "$(dirname "$onnx_model")" "$(dirname "$onnx_voices")"
if [[ ! -s "$onnx_model" ]]; then
  curl --fail --location --retry 2 --output "$onnx_model" \
    https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.onnx
fi
if [[ ! -s "$onnx_voices" ]]; then
  curl --fail --location --retry 2 --output "$onnx_voices" \
    https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin
fi

printf 'Downloading the %s Gemma profile (this can take a while)...\n' "$profile"
.venv-app/bin/python - "$model_profile" <<'PY'
import sys

from model_profiles import PROFILES
from model_updates import install_gemma

install_gemma(PROFILES[sys.argv[1]], prepare_draft=True)
PY

printf '\n%s\n' 'Building this Intel Mac’s app launcher locally and checking its Python bootstrap and signature...'
.venv-app/bin/python setup_local.py

printf '\n%s\n' 'Configuring optional RAG/SSH before local model validation...'
.venv-app/bin/python configure_helper.py --install
printf '\n%s\n' 'Validating this installation with the local Stop/switch test...'
if ! PATH="$project_root/.native-runtime/llama.cpp/build-native/bin:$PATH" \
  .venv-app/bin/python runtime_smoke.py; then
  printf '%s\n' 'Local model validation failed; this installation remains partially validated.' >&2
  printf '%s\n' 'Optional RAG/SSH setup ran separately. Retry it with: .venv-app/bin/python configure_helper.py --install' >&2
  printf '%s\n' 'Shared-client check (requires a ready host): .venv-app/bin/python helper_check.py --exercise' >&2
  exit 1
fi

printf '%s\n' 'Intel installation complete.'
printf '%s\n' 'Intel launches prefer the native CPU llama.cpp build; MacPorts remains installed as a fallback.'
printf '%s\n' 'The original MLX/Metal installer remains unchanged.'
printf '%s\n' 'Kokoro voice uses ONNX Runtime on the CPU.'
printf '%s\n' 'Stagehand browser packages are installed in .venv-stagehand315 using Python 3.12.'
printf '%s\n' 'FLUX image generation is unavailable in this Intel version.'
printf '\n%s\n' 'Start Gemma with:'
printf '  %s\n' 'bash Run_intel.sh'

