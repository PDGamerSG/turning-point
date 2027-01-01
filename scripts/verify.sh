#!/usr/bin/env bash
# Every check that needs no Virtax server, no Docker and no keys, in one command. It needs uv.
# The workflow `check` runs the same steps, and the training tests too.
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n==> %s\n' "$*"; }

step "Lint and format"
uv run --extra virtax ruff check .
uv run --extra virtax ruff format --check .

step "Tests"
uv run --extra virtax pytest -q

step "A second model checks every move of our own 14 incidents"
uv run --extra virtax python -m turning_point.paper results/tables

step "The published numbers, from the committed files"
uv run --extra virtax python scripts/published_numbers.py

printf '\nAll checks passed.\n'
