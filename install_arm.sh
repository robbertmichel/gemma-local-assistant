#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Install Gemma from this checkout on an Apple Silicon Mac.

Usage: bash install_arm.sh [--profile small|medium|full] [--core-only] [--with-launch-agent] [--with-native-whisper] [--with-swift-audio-player]

The medium profile is the default. Full uses Gemma 4 26B and needs at least
32 GB of unified memory; small uses E2B and runs on an 8 GB Mac.
The installer sets up core chat, voice, image and browser dependencies, downloads
the Gemma and Kokoro models, and builds the local app wrapper. FLUX downloads its
model on first use. --core-only stops after the core chat setup. The monthly
browser hosts refresh is installed and activated only with --with-launch-agent.
Voice installation builds the default C++ Whisper checker locally.
--with-native-whisper is retained for compatibility; it is no longer needed.
--with-swift-audio-player builds the playback experiment without enabling it.
EOF
}

profile=medium
core_only=0
with_launch_agent=0
with_native_whisper=0
with_swift_audio_player=0
while [[ "$#" -gt 0 ]]; do
  case "$1" in
    --profile)
      case "${2-}" in
        small|medium|full) profile="$2"; shift ;;
        *) printf '%s\n' '--profile requires small, medium, or full.' >&2; exit 2 ;;
      esac ;;
    --core-only) core_only=1 ;;
    --with-launch-agent) with_launch_agent=1 ;;
    --with-native-whisper) with_native_whisper=1 ;;
    --with-swift-audio-player) with_swift_audio_player=1 ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

if [[ "$core_only" -eq 1 && ( "$with_launch_agent" -eq 1 || "$with_native_whisper" -eq 1 || "$with_swift_audio_player" -eq 1 ) ]]; then
  printf '%s\n' 'Voice/browser options cannot be combined with --core-only.' >&2
  exit 2
fi
if [[ "$(uname -s)" != Darwin || "$(uname -m)" != arm64 ]]; then
  printf '%s\n' 'This installer requires macOS on Apple Silicon.' >&2
  exit 1
fi
if ! command -v brew >/dev/null 2>&1; then
  printf '%s\n' 'Install Homebrew from https://brew.sh/ and run this script again.' >&2
  exit 1
fi

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$project_root"

printf '%s\n' 'Installing Homebrew packages...'
brew_packages=(python@3.15 python-tk@3.15 llama.cpp)
if [[ "$core_only" -eq 0 ]]; then
  brew_packages+=(ffmpeg cmake)
fi
brew install "${brew_packages[@]}"
export PATH="$(brew --prefix)/bin:$PATH"

printf '%s\n' 'Updating Homebrew and installed packages...'
brew update
brew upgrade

if ! command -v python3.15 >/dev/null 2>&1; then
  printf '%s\n' 'Homebrew Python 3.15 was not found on PATH.' >&2
  exit 1
fi
if ! command -v llama-server >/dev/null 2>&1; then
  printf '%s\n' 'llama-server was not found on PATH.' >&2
  exit 1
fi
llama_help="$(llama-server --help 2>&1)"
if [[ "$profile" != small && "$llama_help" != *draft-mtp* ]]; then
  printf '%s\n' 'This llama-server build does not support draft-mtp.' >&2
  exit 1
fi

create_venv() {
  local environment="$1"
  if [[ ! -x "$environment/bin/python" ]]; then
    python3.15 -m venv "$environment"
  fi
  "$environment/bin/python" -m pip install --upgrade pip
}

printf '%s\n' 'Installing core Python packages...'
create_venv .venv-app
.venv-app/bin/python -m pip install -r requirements-app.txt

printf 'Downloading Gemma model files for %s (this can take a while)...\n' "$profile"
.venv-app/bin/python - "$profile" <<'DOWNLOAD'
import sys
from model_updates import install_gemma
from model_profiles import PROFILES

install_gemma(PROFILES[sys.argv[1]])
DOWNLOAD

if [[ "$core_only" -eq 0 ]]; then
  printf '%s\n' 'Compiling the selected PCM audio converter for this Mac...'
  .venv-app/bin/python -m native_build --pcm-backend c
  if [[ "$with_swift_audio_player" -eq 1 ]]; then
    .venv-app/bin/python -m native_build --audio-player
  fi
  if [[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 26 ]]; then
    printf '%s\n' 'Building Apple speech and preparing English transcription with a Whisper base checker...'
    .venv-app/bin/python -m native_build --apple-speech
    ".native-runtime/Gemma Speech.app/Contents/MacOS/GemmaSpeech" prepare en-US auto
  fi
  printf '%s\n' 'Building the default C++ Whisper checker from pinned source on this Mac...'
  .venv-app/bin/python -c 'from pathlib import Path; import whisper; None if (Path.home()/".cache/whisper/base.pt").is_file() else whisper.load_model("base")'
  .venv-app/bin/python -m native_build --whisper-checker --prepare-whisper
  printf '%s\n' 'Installing speech packages and building Kokoro...'
  create_venv .venv-mlx315
  .venv-mlx315/bin/python -m pip install --ignore-requires-python -r voice/requirements-mlx.txt
  .venv-mlx315/bin/python -m spacy download en_core_web_sm
  .venv-mlx315/bin/python -m voice.build_mlx_model

  printf '%s\n' 'Installing FLUX image packages...'
  create_venv .venv-image
  .venv-image/bin/python -m pip install -r flux/requirements.txt

  printf '%s\n' 'Installing Stagehand browser packages...'
  create_venv .venv-stagehand315
  .venv-stagehand315/bin/python -m pip install -r browser_agent/requirements.txt

  printf '%s\n' 'Building the local macOS app wrapper...'
  .venv-app/bin/python setup_local.py

  if [[ "$with_launch_agent" -eq 1 ]]; then
    printf '%s\n' 'Installing the monthly browser hosts refresh...'
    .venv-app/bin/python -m browser_agent.install_launchagent
    launch_agent="${HOME}/Library/LaunchAgents/com.gemma.pihole-update.plist"
    if launchctl print "gui/$(id -u)/com.gemma.pihole-update" >/dev/null 2>&1; then
      printf '%s\n' 'The LaunchAgent is already active. Reload it manually if you changed its plist.'
    else
      launchctl bootstrap "gui/$(id -u)" "$launch_agent"
    fi
  fi
fi

.venv-app/bin/python - "$profile" <<'SELECT'
import sys
from tempfile import NamedTemporaryFile
from pathlib import Path
from model_profiles import PROFILE_FILE

PROFILE_FILE.parent.mkdir(exist_ok=True)
with NamedTemporaryFile(mode="w", dir=PROFILE_FILE.parent, delete=False) as selection:
    selection.write(sys.argv[1] + "\n")
Path(selection.name).replace(PROFILE_FILE)
SELECT

printf '\n%s\n' 'Installed versions:'
brew list --versions "${brew_packages[@]}"
printf 'Python: %s\n' "$(python3.15 --version)"
llama_version="$(llama-server --version 2>&1)"
printf 'llama-server: %s\n' "${llama_version%%$'\n'*}"
printf '\n%s\n' 'Installation complete. Start Gemma with:'
printf '  %s\n' '.venv-app/bin/python web_server.py'
if [[ "$core_only" -eq 0 ]]; then
  printf '%s\n' 'Or open dist/Voice Assistant.app from this checkout.'
fi
