# 模型服务与推理加速（Qwen4-35B-A3B on DGX Spark GB10）

> 版本：v1 ｜ 日期：2026-12-12 ｜ 环境：2× NVIDIA DGX Spark（GB10，sm_121a，128GB 统一内存）
> 适用：S4/B1/B2/S6 流水线的模型服务端选型、部署、基准与回退
> 结论先行：**批量流水线（8 并发）用 MTP 足够；交互式/低并发用社区 DFlash2 配方，单请求快 1.6×**

---

## 1. 硬件与运行环境

```text
DGX01（第一个盒子）: spark-15b6，10.10.1.1，CUDA 13，python 3.12，docker（需 sudo systemctl start docker）
DGX02（第二个盒子）: spark-557d，10.10.1.2，CUDA 13，python 3.12，docker
两机高速互联: 10.10.1.0/24（ConnectX），实测 HTTP 传输 1.16–1.25 GB/s
```

- 模型权重、KV cache、engram（n-gram 表）共享 128GB 统一内存；
- 一个盒子同一时间**只跑一个推理实例**（两份 47GB 权重会挤爆内存）；
- 解码是带宽瓶颈（实测 ~222 GB/s），prefill 是算力瓶颈。

## 2. 模型与量化版本

| 模型 | 仓库 | 大小 | 说明 |
|---|---|---|---|
| Qwen4-35B-A3B-FP8 | 本地 `~/models/Qwen4-35B-A3B-FP8` | ~57GB | 原始基线 |
| Qwen4-35B-A3B-NVFP4 | `RadixArk/Qwen4-35B-A3B-NVFP4` | **46.9GB（11 分片）** | 路由专家 NVFP4，推荐 |
| DFlash2 drafter | `RadixArk/Qwen4-35B-A3B-Dflash2` | **790MB** | 5 层块扩散草稿模型 |
| MTP | 主模型自带 | — | 2B MTP 层，无需额外模型 |

### 2.1 下载（魔搭，国内）

```bash
python3 -m pip install --user --break-system-packages modelscope
python3 - <<'PY'
from modelscope import snapshot_download
snapshot_download("RadixArk/Qwen4-35B-A3B-NVFP4", local_dir="/home/<user>/models/Qwen4-35B-A3B-NVFP4")
snapshot_download("RadixArk/Qwen4-35B-A3B-Dflash2", local_dir="/home/<user>/models/Qwen4-35B-A3B-Dflash2")
PY
```

注意：NVFP4 仓库根目录的 tokenizer/processor 文件不在分片清单里，需补齐：

```text
preprocessor_config.json, processor_config.json, processing_qwen4.py,
tokenization_qwen4.py, tokenizer_config.json, tiktoken.model,
video_preprocessor_config.json, model.safetensors.index.json, qwen4_detector.py,
tokenizer-compat/{chat_template.jinja,merges.txt,tokenizer.json,tokenizer_config.json,vocab.json}
```

下载 URL 形式：`https://www.modelscope.cn/models/RadixArk/Qwen4-35B-A3B-NVFP4/resolve/master/<文件>`

### 2.2 两机传输（10G 线，37 秒传 46.9GB）

```bash
# DGX01 起 HTTP 服务（服务 ~/models 目录）
cd ~/models && python3 -m http.server 8899 --bind 0.0.0.0 &

# DGX02 从 10.10.1.1 拉取（约 1.25 GB/s）
python3 - <<'PY'
import html, re, urllib.request
base = "http://10.10.1.1:8899/Qwen4-35B-A3B-NVFP4/"
names = [html.unescape(x) for x in re.findall(r'href="([^"]+)"',
         urllib.request.urlopen(base).read().decode())]
for n in names:
    if n not in ("..", "/") and not n.endswith("/"):
        urllib.request.urlretrieve(base + n, n)
PY
```

校验：11 个分片总和应为 **46,877,915,780 bytes**。

## 3. MTP 启动方式（DGX01，生产推荐）

镜像：`docker.m.daocloud.io/vllm/vllm-openai:qwen4`（24GB 级，支持 Qwen4 + modelopt NVFP4）

```bash
docker run -d --name qwen4-nvfp4 --gpus all --ipc=host -p 9988:8000 \
  -v /home/grainuser/models/Qwen4-35B-A3B-NVFP4:/model:ro \
  docker.m.daocloud.io/vllm/vllm-openai:qwen4 \
  --model /model --served-model-name Qwen4-35B-A3B-NVFP4 --trust-remote-code \
  --max-model-len 131072 --gpu-memory-utilization 0.62 \
  --kv-cache-dtype fp8 --max-num-seqs 8 \
  --speculative-config '{"method":"mtp","num_speculative_tokens":2}'
```

要点：

```text
- --kv-cache-dtype fp8：SM121 上 NVFP4 KV 会回退（勿用 nvfp4 KV）
- MTP=2：2 个草稿 token，C1 +78%（相对无投机）
- 首次启动有 FlashInfer/FlashInfer-CAKE JIT，约 2–3 分钟
- 容器内 vLLM: v0.1.dev26393
```

访问：

```bash
# 本机隧道（Windows → DGX01:9988）
ssh -N -L 9990:127.0.0.1:9988 hansonDGX01
curl http://127.0.0.1:9990/v1/models
```

## 4. DFlash2 启动方式（DGX02，社区 preston 配方）

来源：[prestonlogan/Qwen4-35B-Single-DGX-Spark](https://github.com/prestonlogan/Qwen4-35B-Single-DGX-Spark)
镜像：`vllm/vllm-openai:qwen4-arm64-cu132`（国内：`docker.1ms.run/vllm/vllm-openai:qwen4-arm64-cu132`）

### 4.1 为什么不能直接在 qwen4 镜像开 dflash

```text
1) Qwen4Exp 白名单只允许 mtp / ngram / ngram_gpu（config.py 硬校验）；
2) 强行改白名单后报：
   AssertionError: Model instance must inherit from EagleModelMixin
   （Qwen4Exp 未暴露 DFlash2 需要的 5 层中间 hidden states）
3) 社区配方通过 tools/apply_dflash2_taps.py 在容器内给 vLLM 打补丁解决。
```

### 4.2 部署

```bash
# 1) 取仓库 tools（ghproxy 可用）
curl -sL -o /tmp/preston.zip \
  https://ghproxy.net/https://github.com/prestonlogan/Qwen4-35B-Single-DGX-Spark/archive/refs/heads/main.zip
unzip -q /tmp/preston.zip -d /tmp/preston
cp -r /tmp/preston/Qwen4-35B-Single-DGX-Spark-main/tools ~/qwen4-preston/

# 2) 拉镜像
docker pull docker.1ms.run/vllm/vllm-openai:qwen4-arm64-cu132

# 3) 启动（serve.sh 内含 taps 补丁、marlin、rust frontend、draft 量化配置）
docker run -d --name qwen4-preston --gpus all --ipc=host -p 9988:8000 \
  -v ~/qwen4-preston/tools:/tools:ro \
  -v ~/models/Qwen4-35B-A3B-NVFP4:/model:ro \
  -v ~/models/Qwen4-35B-A3B-Dflash2:/draft:ro \
  -v ~/.cache/qwen4-vllm/vllm:/root/.cache/vllm \
  -v ~/.cache/qwen4-vllm/flashinfer:/root/.cache/flashinfer \
  -v ~/.cache/qwen4-vllm/triton:/root/.triton \
  -e MODEL_PATH=/model -e DFLASH_MODEL_PATH=/draft \
  -e SERVED_MODEL_NAME=Qwen4-35B-A3B-NVFP4 -e PORT=8000 -e HOST=0.0.0.0 \
  -e GPU_MEMORY_UTILIZATION=0.62 -e MAX_MODEL_LEN=131072 \
  -e KV_CACHE_DTYPE=fp8 -e INDEXER_KV_DTYPE=fp8 \
  -e ENGRAM_DISK_OFFLOAD=true -e DISABLE_FLASHINFER_AUTOTUNE=1 \
  -e MOE_BACKEND=marlin -e VLLM_USE_RUST_FRONTEND=1 -e ENABLE_PREFIX_CACHING=1 \
  --entrypoint bash \
  docker.1ms.run/vllm/vllm-openai:qwen4-arm64-cu132 /tools/serve.sh
```

serve.sh 生成的投机配置（关键，缺一不可）：

```json
{"method":"dflash","model":"/draft","num_speculative_tokens":3,
 "draft_sample_method":"probabilistic","rejection_sample_method":"block",
 "draft_lm_head_quantization":"nvfp4",
 "quantization_config":{"targets":{
   "re:.*\\.mlp\\.(gate_up_proj|down_proj)$":"nvfp4_weight_only",
   "re:.*\\.fc$":"nvfp4_weight_only"}}}
```

主模型额外参数：

```text
--moe-backend marlin
--attention-config.indexer_kv_dtype fp8
--engram-config '{"disk_offload":true}'
--disable-flashinfer-autotune
--quantization-config '{"targets":{"re:.*\\.linear_attn\\.(in_proj_qkvz|out_proj)$":"nvfp4_weight_only",
  "re:.*\\.mlp\\.shared_expert\\.(gate_up_proj|down_proj)$":"nvfp4_weight_only",
  "re:.*\\.self_attn\\.(qkv_proj|o_proj)$":"fp8_per_channel"}}'
```

## 5. 基准方法

脚本：`scripts/bench_client.py`（并发请求 + TTFT + output tok/s，stream + usage）

```bash
python3 bench_client.py http://127.0.0.1:9988/v1 <model> 4 1 512 256    # C1
python3 bench_client.py http://127.0.0.1:9988/v1 <model> 32 8 512 256   # C8
python3 bench_client.py http://127.0.0.1:9988/v1 <model> 4 1 4096 300   # C1 4K
```

## 6. 实测对比（2026-12-12，temperature=0）

| 配置 | C1 512→256 | C8 512→256 | C1 4096→300 | C1 TTFT |
|---|---:|---:|---:|---:|
| FP8（DGX02 基线） | 28.95 t/s | 110.2 t/s | 26.71 t/s | 880 ms |
| NVFP4 基础（无投机） | 35.13 | 169.6 | 32.08 | 145 ms |
| **NVFP4 + MTP=2** | **62.22** | **235.9** | **55.25** | 170 ms |
| **NVFP4 + DFlash2（preston）** | **101.61** | **324.31** | **97.20** | 197 ms |

相对 FP8：MTP 2.1×；DFlash2 3.5×（C1）/2.9×（C8）/3.6×（4K）
相对 MTP：DFlash2 C1 +63%、C8 +37%、4K +76%

### 6.1 真实任务（138 室温拉伸 B1）

| 配置 | 耗时 |
|---|---:|
| FP8 | 50.8 s |
| MTP | 26.7 s |
| DFlash2 | **17.3 s** |

### 6.2 全流水线（138，16 类别 × 8 并发）

| 配置 | 记录数 | 墙钟 |
|---|---:|---:|
| MTP | 43 | 1.9 min |
| DFlash2 | 50 | 1.8 min |

```text
8 并发时墙钟接近：流水线 prefill 主导，DFlash2 的 decode 优势被稀释；
单请求/低并发（交互式）场景 DFlash2 优势明显。
```

## 7. 质量对比

共同正确项：

```text
操作符 ≤/≥（化学 Fe ≤0.25、室温拉伸 ≥950、缺口 ≤1.3）
温度（室温/600）、单位（HBW/MPa/%）
热处理 2 条工序、材料牌号、取样位置/方向
```

差异（主要来自 B2 规则修改与随机性，不是量化）：

| 项 | MTP | DFlash2 |
|---|---|---|
| 探伤 | 0 | 1（逐根100%超声） |
| 相变点 | 0 | 1（实测） |
| 高倍/显微 | 1 / 2 | 4 / 4 |
| 高温光滑持久 | 3 | 2（漏应力行） |
| 化学成分 Ti | 缺 | 缺（B1 随机性，重跑可恢复） |
| 热稳定材料牌号 | 有 | 空 |

结论：**质量基本持平**；差异需按 B2 规则（探伤/相变点已改为“判定性要求也算验收要求”）与 B1 稳定性收口。

## 8. 运维与回退

```bash
# 停止
docker rm -f qwen4-nvfp4 qwen4-preston

# 恢复 FP8 基线（DGX02）
docker start qwen4        # 端口 9988

# 查看服务
curl http://127.0.0.1:9988/v1/models

# 日志
docker logs -f qwen4-nvfp4
docker logs -f qwen4-preston
```

端口与隧道约定：

```text
DGX01:9988  NVFP4+MTP      → 本地 9990
DGX02:9988  FP8 或 DFlash2 → 本地 9989
```

## 9. 选型建议

| 场景 | 推荐 |
|---|---|
| 批量流水线（8 并发、prefill 重） | **MTP**（部署简单，墙钟持平） |
| 交互式/低并发/长上下文 | **DFlash2（preston 配方）**（+63%~76%） |
| 需要最小依赖 | MTP（无 drafter、无补丁） |
| 需要极致单请求速度 | DFlash2 + taps 补丁镜像 |

## 10. 路线 B 默认接入（DFlash2，2026-12-12 起）

路线 B（S3→S4→B1→B2→S6）的默认模型已切到 **DFlash2 服务**：

```text
服务：DGX02 preston 容器（vLLM + DFlash2），端口 9988
隧道：ssh -N -L 9989:127.0.0.1:9988 hansonDGX02
默认 base_url：http://127.0.0.1:9989/v1
默认 model：Qwen4-35B-A3B-NVFP4
```

已修改的脚本默认值：

```text
run_s3_one.py / run_s3_batch.py          base_url 9989，model Qwen4-35B-A3B-NVFP4
run_s4_one.py / run_s5_b1_one.py          model Qwen4-35B-A3B-NVFP4
run_s5_b2_one.py                          model Qwen4-35B-A3B-NVFP4
run_full_pipeline_concurrent.py           model Qwen4-35B-A3B-NVFP4
run_pipeline_0cr13.py / run_b1_s6_5cases.py / call_model.py  同步更新
registry.yaml defaults                    model / base_url 已更新
```

验证（默认参数直接跑）：

```bash
python scripts/run_s5_b1_one.py --doc 138_Ti60 --index <index> \
  --category 室温拉伸 --s4 <s4.json> --out out/b1.json
# 实测 call 7.2s，走 DFlash2
```

回退到 MTP：

```bash
# DGX01 起 MTP（见 §3），隧道 9990
python scripts/run_s5_b1_one.py ... --base-url http://127.0.0.1:9990/v1
```

## 11. 已知问题与后续

```text
- 官方 SGLang 路线（lmsysorg/sglang:qwen4 + DFLASH）未完成验证：镜像拉取超时，已停止
- DFlash2 的 spec=7 不可用：QSA ring capacity 与 block size 不整除
- DFlash2 日志提示 drafter 不吃多模态 embedding（text-only draft）
- 热稳定材料牌号、持久/蠕变应力行需 B1/B2 规则收口
- DFlash2 依赖社区补丁镜像，升级 vLLM 时需重新验证 taps 兼容性
```

## 12. 参考

- [RadixArk/Qwen4-35B-A3B-NVFP4](https://huggingface.co/RadixArk/Qwen4-35B-A3B-NVFP4)
- [RadixArk/Qwen4-35B-A3B-Dflash2](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2)
- [prestonlogan/Qwen4-35B-Single-DGX-Spark](https://github.com/prestonlogan/Qwen4-35B-Single-DGX-Spark)
- [NVIDIA 论坛：Qwen4-35B-A3B NVFP4 C1 60.4 / MTP 71.5 / DFlash2 101.5 tps](https://forums.developer.nvidia.com/t/qwen4-35b-a3b-single-spark-native-vllm-nvfp4-c1-60-4-71-5-101-5-tps-base-mtp-dflash/391496)
- [vLLM on DGX Spark](https://vllm.ai/blog/2026-06-01-vllm-dgx-spark)
