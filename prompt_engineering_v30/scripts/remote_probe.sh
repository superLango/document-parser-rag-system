#!/bin/bash
set -e
echo "== python/hf =="
python3 -c 'import huggingface_hub, sys; print(huggingface_hub.__version__)' 2>&1 || echo "no hf hub"
echo "== hf-mirror =="
curl -sI -m 10 https://hf-mirror.com/RadixArk/Qwen4-35B-A3B-NVFP4/resolve/main/config.json | head -3
echo "== containers =="
docker ps -a | head -6
echo "== models dir =="
ls ~/models | head
