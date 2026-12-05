#!/usr/bin/env bash
set -euo pipefail
PDF="${1:-/mnt/f/hanson/标准-委外报告拆分/stardand/C-43.pdf}"
curl -sS -m 120 -F "file=@${PDF};filename=C-43.pdf" http://127.0.0.1:28000/v1/documents
