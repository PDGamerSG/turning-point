#!/usr/bin/env bash
# Get the student model: official weights for training, and a 4-bit GGUF made from them for llama-server.
# Needs uv, git, llama-quantize (part of llama.cpp) and about 10 GB of free disk while it runs.
set -euo pipefail

REPO=Qwen/Qwen3.5-2B # Apache-2.0. Qwen publishes no GGUF of it, so we convert the weights ourselves.
REVISION=15852e8c16360a2fea060d615a32b45270f8a8fc
CONVERTER=v0.8.0 # llama.cpp release whose converter matches the llama-server we use

cd "$(dirname "$0")/.."
WEIGHTS=models/Qwen3.5-2B
FULL=models/qwen3.5-2b-f16.gguf
SMALL=models/qwen3.5-2b-q4_k_m.gguf
export HF_HUB_DISABLE_TELEMETRY=1

[ -f "$SMALL" ] && [ -f "$WEIGHTS/config.json" ] && { echo "$SMALL is here already"; exit 0; }
command -v llama-quantize >/dev/null || { echo "install llama.cpp first (macOS: brew install llama.cpp)"; exit 1; }

mkdir -p models
uvx --from huggingface_hub hf download "$REPO" --revision "$REVISION" --local-dir "$WEIGHTS"
if [ ! -f "$SMALL" ]; then
  [ -d models/llama.cpp ] || git clone -q --depth 1 --branch "$CONVERTER" https://github.com/ggml-org/llama.cpp models/llama.cpp
  uv run --group train --with sentencepiece python models/llama.cpp/convert_hf_to_gguf.py "$WEIGHTS" --outtype f16 --outfile "$FULL"
  llama-quantize "$FULL" "$SMALL" Q4_K_M
  rm "$FULL"
fi
echo "$SMALL is ready"
