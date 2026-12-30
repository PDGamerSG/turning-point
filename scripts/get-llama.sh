#!/usr/bin/env bash
# Install llama.cpp on a Linux runner, and fetch a model file if one is named: get-llama.sh [URL FILE]
set -euo pipefail
BUILD=b11960
SHA=31cc3a6bc638ac6c48dc4b1b74888f1eaadf3d14227c1e5f67daf9a49541d97a
WORK=${RUNNER_TEMP:-/tmp}/llama
mkdir -p "$WORK"
curl -fsSL --retry 8 --retry-all-errors --retry-delay 3 -o "$WORK/llama.tar.gz" \
  "https://github.com/ggml-org/llama.cpp/releases/download/$BUILD/llama-$BUILD-bin-ubuntu-x64.tar.gz"
echo "$SHA  $WORK/llama.tar.gz" | sha256sum -c
tar -xzf "$WORK/llama.tar.gz" -C "$WORK" --strip-components=1
echo "$WORK" >> "$GITHUB_PATH"
if [ $# -eq 2 ]; then
  mkdir -p "$(dirname "$2")"
  curl -fsSL --retry 8 --retry-all-errors --retry-delay 3 -o "$2" "$1"
  ls -la "$2"
fi
