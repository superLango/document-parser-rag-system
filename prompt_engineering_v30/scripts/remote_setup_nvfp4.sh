#!/bin/bash
echo "== install hf =="
python3 -m pip install --user -q --break-system-packages huggingface_hub hf_transfer 2>&1 | tail -2
python3 -c 'import huggingface_hub; print("hf", huggingface_hub.__version__)'
echo "== start fp8 container =="
docker start qwen4 2>&1 | head -1
echo "== launch nvfp4 download =="
mkdir -p ~/models/Qwen4-35B-A3B-NVFP4
nohup env HF_ENDPOINT=https://hf-mirror.com HF_HUB_ENABLE_HF_TRANSFER=1 python3 - <<'PY' > ~/models/download_nvfp4.log 2>&1 &
from huggingface_hub import snapshot_download
snapshot_download("RadixArk/Qwen4-35B-A3B-NVFP4",
                  local_dir="/home/litao/models/Qwen4-35B-A3B-NVFP4",
                  max_workers=8)
print("DOWNLOAD_DONE")
PY
echo "download_pid=$!"
sleep 8
tail -3 ~/models/download_nvfp4.log 2>/dev/null || true
