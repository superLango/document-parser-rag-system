#!/usr/bin/env bash
# Refresh PIPELINE_URL for the v20 stack to point at the Windows-hosted V30 service.
# Run inside WSL after a reboot / when the WSL gateway IP changes.
set -euo pipefail
GW=$(ip route | awk '/^default/{print $3; exit}')
URL="http://${GW}:18080"
cd /home/lango/projects/extract_doc_v20
if grep -q '^PIPELINE_URL=' .env 2>/dev/null; then
  sed -i "s#^PIPELINE_URL=.*#PIPELINE_URL=${URL}#" .env
else
  echo "PIPELINE_URL=${URL}" >> .env
fi
docker compose up -d orchestration >/dev/null 2>&1 || true
echo "PIPELINE_URL=${URL}"
curl -s -m 3 "${URL}/healthz" || true
echo
