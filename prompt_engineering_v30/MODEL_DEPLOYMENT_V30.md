# V30 正式路线模型部署文档

> 适用范围：当前正式路线（S1 MinerU → S2–S6 → 一站式对接）所使用的
> 文本模型、草稿模型、MinerU 解析服务、端口隧道与启动顺序。
> 模型权重与环境**不进入 Git**，本文只记录部署事实与操作命令。
> 更新时间：2026-12-13

---

## 1. 两台 DGX Spark 的分工

| 盒子 | 主机名 | 角色 | 当前用途 |
|---|---|---|---|
| 第一台 | `spark-15b6`（DGX01，10.10.1.1） | 备用推理 + 文档库 | Qwen4 vLLM（9988）仅通过 Windows `9990` 隧道访问；保存 doclib/语料与导出脚本 |
| 第二台 | `spark-557d`（DGX02，10.10.1.2） | **正式生产** | Qwen4 vLLM（9988，DFlash）+ MinerU 4.2.3 doclib/parse-server（16580） |

```text
当前正式路线只使用 DGX02：
  文本模型   Windows 127.0.0.1:9989 → SSH 隧道 → DGX02:9988
  MinerU     V30_DGX=hansonDGX02，直接 ssh 到 DGX02 执行 parse
DGX01 的模型（Windows 9990 → DGX01:9988）为备用/对照，不参与正式流程。
```

---

## 2. 文本模型：Qwen4-35B-A3B-NVFP4

### 2.1 模型与量化

| 项 | 内容 |
|---|---|
| 模型名 | `Qwen4-35B-A3B-NVFP4` |
| 架构 | Qwen4 MoE，35B 总参 / 3B 激活 |
| 量化 | NVFP4（权重），KV cache FP8 |
| 权重来源 | `RadixArk/Qwen4-35B-A3B-NVFP4` |
| 权重体积 | 约 44 GB（单机） |
| 上下文 | `max-model-len=131072` |
| 并发 | `max-num-seqs=8`，GPU 显存占比 0.62 |
| 服务名 | `Qwen4-35B-A3B-NVFP4` |

### 2.2 DGX02（正式生产）

```text
容器：qwen4-preston
镜像：docker.1ms.run/vllm/vllm-openai:qwen4-arm64-cu132
入口：/tools/serve.sh
端口：容器 8000 → 主机 9988
GPU：all（DGX Spark GB10，128GB 统一内存）
```

权重与草稿模型路径（主机）：

```text
主模型：/home/litao/models/Qwen4-35B-A3B-NVFP4          → 容器 /model（只读）
草稿：  /home/litao/models/Qwen4-35B-A3B-Dflash2        → 容器 /draft（只读）
工具：  /home/litao/qwen4-preston/tools                 → 容器 /tools（只读）
缓存：  /home/litao/.cache/qwen4-vllm/{vllm,flashinfer,triton}
```

关键环境变量（容器内）：

```text
MODEL_PATH=/model
DFLASH_MODEL_PATH=/draft
SERVED_MODEL_NAME=Qwen4-35B-A3B-NVFP4
HOST=0.0.0.0            PORT=8000
MAX_MODEL_LEN=131072    GPU_MEMORY_UTILIZATION=0.62
KV_CACHE_DTYPE=fp8      INDEXER_KV_DTYPE=fp8
ENGRAM_DISK_OFFLOAD=true  MOE_BACKEND=marlin
ENABLE_PREFIX_CACHING=1
```

启动方式（当前容器即由此启动，重建时使用）：

```bash
docker run -d --name qwen4-preston --gpus all --ipc=host \
  -p 9988:8000 \
  -v /home/litao/models/Qwen4-35B-A3B-NVFP4:/model:ro \
  -v /home/litao/models/Qwen4-35B-A3B-Dflash2:/draft:ro \
  -v /home/litao/qwen4-preston/tools:/tools:ro \
  -v /home/litao/.cache/qwen4-vllm/vllm:/root/.cache/vllm \
  -v /home/litao/.cache/qwen4-vllm/flashinfer:/root/.cache/flashinfer \
  -v /home/litao/.cache/qwen4-vllm/triton:/root/.triton \
  -e MODEL_PATH=/model -e DFLASH_MODEL_PATH=/draft \
  -e SERVED_MODEL_NAME=Qwen4-35B-A3B-NVFP4 \
  -e HOST=0.0.0.0 -e PORT=8000 \
  -e MAX_MODEL_LEN=131072 -e GPU_MEMORY_UTILIZATION=0.62 \
  -e KV_CACHE_DTYPE=fp8 -e INDEXER_KV_DTYPE=fp8 \
  -e ENGRAM_DISK_OFFLOAD=true -e MOE_BACKEND=marlin -e ENABLE_PREFIX_CACHING=1 \
  docker.1ms.run/vllm/vllm-openai:qwen4-arm64-cu132 \
  /tools/serve.sh
```

日常重启：

```bash
docker restart qwen4-preston
docker logs -f --tail 200 qwen4-preston
```

说明：`/tools/serve.sh` 根据环境变量组装 `vllm serve` 参数，
DFlash2 采用 `dflash + block rejection + k=3 + nvfp4 draft lm head`；
容器内还会执行 `apply_dflash2_taps.py` 打补丁。

### 2.3 DFlash 草稿模型

| 项 | 内容 |
|---|---|
| 名称 | Qwen4-35B-A3B-DFlash2 |
| 来源 | `RadixArk/Qwen4-35B-A3B-Dflash2` |
| revision | `cb9d9b21871526620506c9a6fb4d3f5ffff1bdc7` |
| 体积 | 约 754 MB |
| DGX02 路径 | `/home/litao/models/Qwen4-35B-A3B-Dflash2` |
| DGX01 路径 | `/home/grainuser/models/Qwen4-35B-A3B-Dflash2` |
| 作用 | 投机解码草稿（k=3，block 拒绝采样），提升解码吞吐 |

```text
主模型缺失草稿模型时会自动下载（serve.sh 的 snapshot_download 分支），
生产环境使用本地 /draft 挂载，避免启动时联网。
```

### 2.4 DGX01（备用）

```text
容器：qwen4-nvfp4
镜像：docker.m.daocloud.io/vllm/vllm-openai:qwen4
挂载：/home/grainuser/models/Qwen4-35B-A3B-NVFP4 → /model:ro
端口：9988
解码：MTP（--speculative-config '{"method":"mtp","num_speculative_tokens":2}'）
```

```bash
docker restart qwen4-nvfp4
```

> 注意：`~/dsh-spark/start-vllm.sh` 仍指向旧的 Qwen3.6 权重，
> 实际运行的是手工启动的 `qwen4-nvfp4` 容器；以容器配置为准。

### 2.5 Windows 侧隧道与访问

```text
9989 → DGX02:9988   正式路线模型地址（v30 服务使用）
9990 → DGX01:9988   备用模型地址
```

当前隧道进程（Windows）：

```text
ssh -N -L 9989:127.0.0.1:9988 hansonDGX02
ssh -N -L 9990:127.0.0.1:9988 hansonDGX01
```

健康检查：

```bash
curl http://127.0.0.1:9989/v1/models
curl http://127.0.0.1:9990/v1/models
```

```json
{"object":"list","data":[{"id":"Qwen4-35B-A3B-NVFP4","object":"model",...}]}
```

---

## 3. MinerU 解析服务

### 3.1 版本与路径

| 项 | DGX02（生产） | DGX01（备用/文档库） |
|---|---|---|
| MinerU | 4.2.3 | 4.2.3 |
| venv | `/home/litao/mineru4/venv` | `/home/grainuser/mineru4/venv` |
| 模型目录 | `/home/litao/.mineru/models`（约 3.1 GB） | `/home/grainuser/.mineru/models`（约 3.1 GB） |
| 配置 | `/home/litao/.mineru/config.yaml` | `/home/grainuser/.mineru/config.yaml` |
| doclib 数据 | `/home/litao/.mineru/doclib/` + `doclib.db` | `/home/grainuser/.mineru/doclib/` + `doclib.db` |
| 导出脚本 | `/home/litao/v30/export_structured.py` | `/home/grainuser/v30/export_structured.py` |
| 服务状态 | 运行中（doclib + parse-server） | 未运行（仅保留数据/脚本） |

> `config.yaml` 含 doclib auth token，本文不记录具体值；部署时从原机复制并限制权限。

### 3.2 DGX02 服务组成

```text
1) doclib 服务（本地 socket）
   /home/litao/mineru4/venv/bin/python3 -m mineru.doclib.app
   socket: /home/litao/.mineru/doclib.sock
   数据库: /home/litao/.mineru/doclib.db（约 3.4 MB）
   解析缓存: /home/litao/.mineru/doclib/parsed/<sha>/advanced/*.json

2) parse-server（托管 advanced 档）
   /home/litao/mineru4/venv/bin/python3 -m mineru.parser.api_server \
     --tier advanced --host 127.0.0.1 --port 16580 --preload-models --log-level warning
```

当前 PIDs（重启会变）：

```text
doclib:        772424
parse-server:  772455
```

### 3.3 启动 / 停止 / 状态

推荐方式：

```bash
export PATH=/home/litao/mineru4/venv/bin:$PATH
mineru server start        # 启动 doclib + 托管 parse-server
mineru server status       # 查看 doclib/parse-server/工作进程
mineru server restart
mineru server stop
```

直接启动（与当前进程一致，排障时使用）：

```bash
cd /home/litao
nohup /home/litao/mineru4/venv/bin/python3 -m mineru.doclib.app \
  >> /home/litao/.mineru/logs/doclib.stdout.log 2>> /home/litao/.mineru/logs/doclib.stderr.log &

nohup /home/litao/mineru4/venv/bin/python3 -m mineru.parser.api_server \
  --tier advanced --host 127.0.0.1 --port 16580 --preload-models --log-level warning \
  >> /home/litao/.mineru/logs/doclib.parse-server.stdout.log \
  2>> /home/litao/.mineru/logs/doclib.parse-server.stderr.log &
```

日志：

```text
~/.mineru/logs/doclib.log
~/.mineru/logs/doclib.access.log
~/.mineru/logs/doclib.parse-server.stdout.log
~/.mineru/logs/doclib.parse-server.stderr.log
```

### 3.4 健康检查与能力

```bash
curl -s http://127.0.0.1:16580/v1/health
# {"status":"ok","version":"4.2.3","runtime":{"device":"gpu"},...}

curl -s http://127.0.0.1:16580/v1/tiers
# flash / basic / standard / advanced

curl -s http://127.0.0.1:16580/v1/models
# mineru-4.2.3
```

当前状态（`mineru server status`）：

```text
doclib：运行中；已索引 73 篇；解析队列 0
parse-server：健康；tier=advanced；端点 127.0.0.1:16580
历史错误：parse engine_unavailable 7 次（历史记录，非当前阻塞）
```

### 3.5 正式路线 S1 如何调用

Windows 服务（`service/v30_pipeline_server.py`）默认：

```text
V30_DGX=hansonDGX02
V30_DGX_MINERU=/home/litao/mineru4/venv/bin/mineru
V30_DGX_PY=/home/litao/mineru4/venv/bin/python
```

S1 实际命令：

```bash
ssh hansonDGX02 "mkdir -p /tmp/v30/<task_id>"
scp input.pdf hansonDGX02:/tmp/v30/<task_id>/input.pdf
ssh hansonDGX02 "cd /tmp/v30/<task_id> && \
  /home/litao/mineru4/venv/bin/mineru parse input.pdf \
    --tier advanced -p all --wait 1800 -o doc.md"
ssh hansonDGX02 "cd /tmp/v30/<task_id> && \
  /home/litao/mineru4/venv/bin/python ~/v30/export_structured.py \
    --pdf input.pdf --out doc.structured.json --tier advanced"
scp hansonDGX02:/tmp/v30/<task_id>/doc.structured.json .
```

```text
说明：export_structured.py 只从 doclib 缓存导出表格 HTML，
      真正的解析由前面的 mineru parse 完成；doclib 服务必须在运行。
```

---

## 4. 端口与隧道总表

| Windows | 目标 | 服务 | 用途 |
|---:|---|---|---|
| 9989 | DGX02:9988 | vLLM Qwen4 | 正式路线文本模型 |
| 9990 | DGX01:9988 | vLLM Qwen4（MTP） | 备用/对照 |
| 18080 | Windows 本机 | v30 pipeline service | S1–S7 编排 |
| 25173 | Windows/WSL | v20 Web | 前端 |
| 28000 | WSL | api-gateway | `/v1` + 一站式 |
| 28001 | WSL | orchestration | 内部 API/DB |
| 16580 | DGX02 本机 | MinerU parse-server | 仅本机访问 |
| 19000/29000 | WSL | MinIO | 产物/OCR |

```text
安全边界：vLLM 9988 对 10.10.1.0/24 开放；
MinerU parse-server 只绑 127.0.0.1（通过 SSH 使用）；
doclib 走本地 UDS socket。
```

---

## 5. 启动顺序（正式路线）

```text
1) DGX02：启动 vLLM 容器
     docker start qwen4-preston   （或按 §2.2 docker run）
     等到 curl http://127.0.0.1:9988/v1/models 返回模型

2) DGX02：启动 MinerU
     mineru server start
     等到 curl http://127.0.0.1:16580/v1/health 返回 ok

3) Windows：建立模型隧道
     ssh -N -L 9989:127.0.0.1:9988 hansonDGX02

4) Windows：启动 v30 流水线服务
     powershell -File prompt_engineering_v30/service/start_pipeline.ps1
     （V30_VOCAB_PROFILE=ht，V30_BASE_URL=http://127.0.0.1:9989/v1）

5) 前端/网关（如未运行）
     wsl 内 docker compose up -d（extract-doc-v20 栈）
```

验证：

```bash
curl -s http://127.0.0.1:9989/v1/models
curl -s http://127.0.0.1:18080/healthz
curl -s http://127.0.0.1:28000/v1/health
```

---

## 6. 资源与并发建议

```text
- 每台 DGX Spark 同一时间只跑一个 vLLM（两份 44G 权重会挤爆统一内存）；
- DGX02 同时跑 MinerU（占约 3.8GB 权重 + 推理显存）；
- vLLM：max-num-seqs=8，gpu-memory-utilization=0.62（与 MinerU 共存时的实测值）；
- 批量流水线建议 6 并发，交互式请求建议 ≤2 并发；
- 长文档（>64 页）MinerU 会自动分窗，单篇解析约 2–8 秒/页。
```

---

## 7. 常见故障排查

| 现象 | 检查 | 处理 |
|---|---|---|
| `9989/v1/models` 不通 | Windows ssh 隧道进程 | 重建 `ssh -N -L 9989:... hansonDGX02` |
| 模型返回 404 model not found | 请求 model 名 | 使用 `Qwen4-35B-A3B-NVFP4` |
| vLLM OOM / 启动失败 | `docker logs qwen4-preston` | 停掉另一台/另一容器；确认只跑一个 vLLM |
| MinerU `engine_unavailable` | `mineru server status`、parse-server stderr | `mineru server restart`；确认 16580 健康 |
| S1 报 `mineru doclib cache not found` | 解析是否成功、doclib 是否运行 | 先 `mineru parse`，再 export |
| 解析很慢 | parse-server 日志、GPU 占用 | 降低并发/错峰；检查是否回退 CPU |
| 模型输出被截断（8192） | 请求 max_tokens | 服务端输出上限约 8K，宽表需分批 |

---

## 8. 文件清单（部署相关）

```text
DGX02：
  /home/litao/models/Qwen4-35B-A3B-NVFP4/
  /home/litao/models/Qwen4-35B-A3B-Dflash2/
  /home/litao/qwen4-preston/tools/serve.sh
  /home/litao/mineru4/venv/
  /home/litao/.mineru/{config.yaml,models,doclib,doclib.db,logs}
  /home/litao/v30/export_structured.py

DGX01：
  /home/grainuser/models/Qwen4-35B-A3B-NVFP4/
  /home/grainuser/models/Qwen4-35B-A3B-Dflash2/
  /home/grainuser/mineru4/venv/
  /home/grainuser/.mineru/{config.yaml,models,doclib,doclib.db}
  /home/grainuser/v30/export_structured.py

Windows：
  prompt_engineering_v30/service/start_pipeline.ps1
  prompt_engineering_v30/service/v30_pipeline_server.py
  SSH 隧道进程（9989/9990）
```

---

## 9. 与 Git / 交付的边界

```text
本文档进入 Git；
模型权重、MinerU 模型、venv、缓存目录、config.yaml 中的 token 不进入 Git；
模型环境通过本文档 + 机器上的实际文件恢复。
```
