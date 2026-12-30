#!/usr/bin/env bash
# Install llama.cpp's server for a Linux runner, and fetch a model file: get-llama.sh URL FILE
set -euo pipefail
BUILD=b13815
WORK=${RUNNER_TEMP:-/tmp}/llama
mkdir -p "$WORK" "$(dirname "$2")"
curl -fsSL --retry 5 "https://github.com/ggml-org/llama.cpp/releases/download/$BUILD/llama-$BUILD-bin-ubuntu-x64.tar.gz" \
  | tar -xz -C "$WORK" --strip-components=1
echo "$WORK" >> "$GITHUB_PATH"
curl -fsSL --retry 5 -o "$2" "$1"
ls -la "$2"
