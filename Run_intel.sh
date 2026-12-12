#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$project_root"
export PATH="$project_root/.native-runtime/llama.cpp/build-native/bin:/opt/local/bin:/opt/local/sbin:$PATH"
export KOKORO_RUNTIME=onnx
export GEMMA_CPU_ONLY=1
exec .venv-app/bin/python web_server.py "$@"
