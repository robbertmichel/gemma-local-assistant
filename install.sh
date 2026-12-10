#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Install Gemma from this checkout on an Apple Silicon Mac.

Usage: bash install.sh [--core-only] [--with-launch-agent]

The default installs core chat, voice, image and browser dependencies, downloads
the Gemma and Kokoro models, and builds the local app wrapper. FLUX downloads its
model on first use. --core-only stops after the core chat setup. The monthly
browser hosts refresh is installed and activated only with --with-launch-agent.
EOF
}

core_only=0
with_launch_agent=0
for argument in "$@"; do
  case "$argument" in
    --core-only) core_only=1 ;;
    --with-launch-agent) with_launch_agent=1 ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'Unknown option: %s\n' "$argument" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ "$core_only" -eq 1 && "$with_launch_agent" -eq 1 ]]; then
  printf '%s\n' '--with-launch-agent requires the full installation.' >&2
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
  brew_packages+=(ffmpeg)
fi
brew install "${brew_packages[@]}"
export PATH="$(brew --prefix)/bin:$PATH"

if ! command -v python3.15 >/dev/null 2>&1; then
  printf '%s\n' 'Homebrew Python 3.15 was not found on PATH.' >&2
  exit 1
fi
if ! command -v llama-server >/dev/null 2>&1; then
  printf '%s\n' 'llama-server was not found on PATH.' >&2
  exit 1
fi
llama_help="$(llama-server --help 2>&1)"
if [[ "$llama_help" != *draft-mtp* ]]; then
  printf '%s\n' 'This llama-server build does not support draft-mtp.' >&2
  exit 1
fi

create_venv() {
  local environment="$1"
  if [[ ! -x "$environment/bin/python" ]]; then
    python3.15 -m venv "$environment"
  fi
}

printf '%s\n' 'Installing core Python packages...'
create_venv .venv-app
.venv-app/bin/python -m pip install -r requirements-app.txt

printf '%s\n' 'Downloading the Gemma model files (this can take a while)...'
.venv-app/bin/python - <<'PY'
from huggingface_hub import hf_hub_download
from model_updates import GEMMA_DIR, GEMMA_FILES, GEMMA_REPO

GEMMA_DIR.mkdir(parents=True, exist_ok=True)
for filename in GEMMA_FILES:
    hf_hub_download(repo_id=GEMMA_REPO, filename=filename, local_dir=GEMMA_DIR)
PY

if [[ "$core_only" -eq 0 ]]; then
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
