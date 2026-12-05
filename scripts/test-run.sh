#!/usr/bin/env bash
set -euo pipefail
DOC_ID="${1:?doc id}"
curl -sS -m 60 -X POST "http://127.0.0.1:28000/v1/documents/${DOC_ID}/runs" \
  -H 'Content-Type: application/json' \
  -d '{"engine":"v2"}'
