#!/bin/bash
echo "== pip =="
python3 -m pip --version 2>&1 | head -1
echo "== hf api =="
curl -s -m 15 https://huggingface.co/api/models/RadixArk/Qwen4-35B-A3B-NVFP4 | head -c 300; echo
echo "== mirror api =="
curl -s -m 15 https://hf-mirror.com/api/models/RadixArk/Qwen4-35B-A3B-NVFP4 | head -c 300; echo
echo "== primitive-ai api =="
curl -s -m 15 https://huggingface.co/api/models/primitive-ai/Qwen4-35B-A3B-NVFP4 | head -c 300; echo
echo "== nvidia-smi =="
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv,noheader 2>&1 | head -2
