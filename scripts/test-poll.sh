#!/usr/bin/env bash
set -euo pipefail
RUN_ID="${1:?run id}"
for i in $(seq 1 80); do
  body="$(curl -sS -m 10 "http://127.0.0.1:28000/v1/runs/${RUN_ID}")"
  status="$(printf '%s' "$body" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("status",""))')"
  stage="$(printf '%s' "$body" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("stage",""))')"
  echo "$i $status $stage"
  case "$status" in
    STRUCTURED_READY|DONE|FAILED) break ;;
  esac
  sleep 3
done
