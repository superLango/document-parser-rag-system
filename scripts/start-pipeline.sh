#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

export EXTRACT_BASE="${EXTRACT_BASE:-$ROOT}"
export PIPELINE_BASE="${PIPELINE_BASE:-$ROOT}"
export PIPELINE_ROUTE_B="${PIPELINE_ROUTE_B:-1}"
export PIPELINE_ROUTE_B_DIR="${PIPELINE_ROUTE_B_DIR:-$ROOT/route_b}"
export PIPELINE_PORT="${PIPELINE_PORT:-18080}"
export PIPELINE_PYTHON="${PIPELINE_PYTHON:-python3}"
export PIPELINE_MINERU="${PIPELINE_MINERU:-mineru}"
export PIPELINE_TASKS="${PIPELINE_TASKS:-$ROOT/pipeline/tasks}"
export EXTRACT_LLM_URL="${EXTRACT_LLM_URL:-http://192.168.188.75:9988/v1/chat/completions}"

mkdir -p "$PIPELINE_TASKS" "$ROOT/pipeline/ocr_cache"

exec "$PIPELINE_PYTHON" "$ROOT/pipeline/server.py"
