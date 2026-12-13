# 路线 B 交接文档（S1→S6 + 模型服务 + B1 提示词工程）

> 日期：2026-12-12 ｜ 状态：S3 冻结、S4 可用、B1 重构中、B2/S6 可用
> 适用：接手继续开发/调优的人（含模型服务运维）

---

## 1. 项目目标

从材料/核电技术条件 PDF 中抽取结构化验收记录（12 字段：材料牌号/项目名称/标准要求/单位/试验方法/试验温度/取样数量/取样位置/取样方向/取样说明/尺寸厚度/试样状态）。

阶段链：**S1 解析 → S2 索引 → S3 类别 → S4 取证 → S5-B1 表计划 → S5-B2 条款/字段补充 → S6 记录执行**。

原则：

```text
1. 不截取：表格/条款全文进入 prompt；
2. 不编造：缺失写 unresolved/gaps；
3. 结构化输出由 schema 引导解码；
4. 测试必须走真实链路（S4 输出 → B1 runner），不用手拼 prompt 的探针；
5. few-shot 必须结构完整（算子/条件/块全覆盖），人工手写，脚本只做抽取/统计。
```

---

## 2. 路线与产物

| 阶段 | 目录/脚本 | 输入 | 输出 | 状态 |
|---|---|---|---|---|
| S1 解析 | `s1_parse/`、DGX02 MinerU | PDF | `*.structured.json`（含 table_body HTML） | 可用 |
| S2 索引 | `s2_index/build_structure_chunks.py` | structured.json | `structure_chunks.json`（html + table_ir + grid_text） | 可用 |
| S3 类别 | `s3_categories/`、`run_s3_one.py` | chunks | categories + evidence 提示 | **v2.0 frozen** |
| S4 取证 | `s4_evidence/`、`run_s4_one.py` | chunks + category | evidence(data/supplement/common)、category 文件 | v1.3 |
| S5-B1 | `s5_b1_tableplan/`、`run_s5_b1_one.py` | S4 category + 候选表 | TablePlan（b1_extended_tableplan_v1） | **重构中（分层）** |
| S5-B2 | `s5_b2_supplement/`、`run_s5_b2_one.py` | S4 supplement + data 表 | clause_records/supplements/heat_records/gaps | v2.4 |
| S6 | `scripts/run_s6_min.py` | B1 plan + B2 输出 | 12 字段记录 | v1.1 |

关键约定：

```text
- S4 决定 data / supplement：data 进 B1，supplement 进 B2；
- B1 不能越权取 supplement 表；S4 漏表时允许“全表兜底”，但打 s4_miss 标记；
- S2 输出是 B1 的唯一表格来源（grid_text 与 table_ir 同源）。
```

---

## 3. 模型服务（两台 DGX Spark GB10）

### 3.1 机器与端口

```text
DGX01: spark-15b6，10.10.1.1，用户 grainuser
  服务：NVFP4 + MTP=2，端口 9988
  隧道：ssh -N -L 9990:127.0.0.1:9988 hansonDGX01
DGX02: spark-557d，10.10.1.2，用户 litao
  服务：NVFP4 + DFlash2（preston 配方），端口 9988
  隧道：ssh -N -L 9989:127.0.0.1:9988 hansonDGX02
```

### 3.2 模型与镜像

```text
主模型：RadixArk/Qwen4-35B-A3B-NVFP4（46.9GB，11 分片，魔搭下载）
DFlash2 drafter：RadixArk/Qwen4-35B-A3B-Dflash2（790MB）
MTP：主模型自带（num_speculative_tokens=2）
镜像：
  DGX01: docker.m.daocloud.io/vllm/vllm-openai:qwen4
  DGX02: docker.1ms.run/vllm/vllm-openai:qwen4-arm64-cu132（preston 配方镜像）
补丁镜像（实验）：docker.1ms.run/myllmbox/qwen4-35b-a3b-vllm:v1.1
```

### 3.3 启动命令

MTP（DGX01）：

```bash
docker run -d --name qwen4-nvfp4 --gpus all --ipc=host -p 9988:8000 \
  -v /home/grainuser/models/Qwen4-35B-A3B-NVFP4:/model:ro \
  docker.m.daocloud.io/vllm/vllm-openai:qwen4 \
  --model /model --served-model-name Qwen4-35B-A3B-NVFP4 --trust-remote-code \
  --max-model-len 131072 --gpu-memory-utilization 0.62 \
  --kv-cache-dtype fp8 --max-num-seqs 8 \
  --speculative-config '{"method":"mtp","num_speculative_tokens":2}'
```

DFlash2（DGX02，preston 配方）：

```bash
docker run -d --name qwen4-preston --gpus all --ipc=host -p 9988:8000 \
  -v ~/qwen4-preston/tools:/tools:ro \
  -v ~/models/Qwen4-35B-A3B-NVFP4:/model:ro \
  -v ~/models/Qwen4-35B-A3B-Dflash2:/draft:ro \
  -e MODEL_PATH=/model -e DFLASH_MODEL_PATH=/draft \
  -e GPU_MEMORY_UTILIZATION=0.62 -e MAX_MODEL_LEN=131072 \
  -e KV_CACHE_DTYPE=fp8 -e INDEXER_KV_DTYPE=fp8 \
  -e ENGRAM_DISK_OFFLOAD=true -e DISABLE_FLASHINFER_AUTOTUNE=1 \
  -e MOE_BACKEND=marlin -e VLLM_USE_RUST_FRONTEND=1 -e ENABLE_PREFIX_CACHING=1 \
  --entrypoint bash \
  docker.1ms.run/vllm/vllm-openai:qwen4-arm64-cu132 /tools/serve.sh
```

### 3.4 性能（实测，C1/C8/4K，t/s）

| 配置 | C1 | C8 | 4K |
|---|---:|---:|---:|
| FP8 基线 | 28.95 | 110.2 | 26.7 |
| NVFP4 基础 | 35.1 | 169.6 | 32.1 |
| **NVFP4 + MTP=2** | **62.2** | **235.9** | **55.3** |
| NVFP4 + DFlash2（preston） | 101.6 | 324.3 | 97.2 |

真实任务：B1 单类 FP8 50.8s → MTP 26.7s → DFlash2 17.3s。
路由：批量流水线用 MTP；交互/低并发用 DFlash2（详见 `MODEL_SERVING.md`）。

---

## 4. B1 表计划：契约与提示词结构

### 4.1 契约（b1_extended_tableplan_v1）

```text
tables[]:
  table_id / table_type / content_type / table_use / table_role / use / orientation
  blocks[]:
    header_rows / data_rows{from,to} / row_axis{role,col,field}
    record_columns / columns[] / item_groups[] / column_attrs[]
    condition_columns[] / row_keys / row_filter / unresolved / footnote_rows
    value_mode / item_name_map
gaps[]
```

### 4.2 四层提示词（当前形态）

```text
L0  s5_b1_tableplan/config/prompt_core.md      12 条不变量
L0' s5_b1_tableplan/config/plan_fields.md      字段含义 + 通用填写方法（结构速查）
L1  s5_b1_tableplan/config/rules.yaml          table_types(P1–P13) + category_requirements
L2  s5_b1_tableplan/config/variants.yaml       5 类 × 2 变体（模型路由用）
L3  s5_b1_tableplan/examples_bank/             结构×类别手写示例（P1/P2/P3/P5 各 1 条）
    s5_b1_tableplan/schema.json                name 禁算子、required [col,name]
    s5_b1_tableplan/prompt.md v2               任务/输入/字段枚举/输出格式/自检（无长规则）
```

runner（`run_s5_b1_one.py`）拼装：

```text
prompt.md + prompt_core.md + plan_fields.md + header_map + decision_flow
+ category_rules（旧，逐步废弃）
+ rules.yaml 的 category_requirements（JSON 注入）
+ examples_bank（按类型/变体）
```

### 4.3 类型体系（P1–P13）

```text
P1 grade_wide / P2 item_rows_matrix / P3 record_transposed /
P4 side_by_side / P5 multi_block / P6 long_list / P7 key_value /
P9 flat_wide / P11 continuation / P12 meta / P13 supplement
修饰：M1 合并 / M2 多级表头 / M3 范围值 / M4 纵横向
```

判定：**模型调用**（`scripts/type_classify.py`，一次/批 ≤8 表），输出 type + confidence；
role 不再由模型判，交 S4。

### 4.4 变体路由（新增）

```text
scripts/variant_router.py
  route(base_url, model, category, grid_text, variants)
  → {variant_id, new_variant, confidence, reason}
无匹配：返回 null + new_variant=true（人工新增变体，不自动入库）
```

已验证：持久/蠕变表选中 P2_two_blocks，confidence 0.93。

---

## 5. 测试与基线（真实链路）

### 5.1 138 各版本

| 版本 | 记录数 | 说明 |
|---|---:|---|
| full_138_v2 | 50 | 旧 prompt，7 分钟 |
| full_138_nvfp4 | 43 | MTP，S6 修复前 |
| full_138_invivo3 | **55** | 全表兜底 + 空计划守卫 + R 规则 |
| full_138_v5（收敛 v2） | 42 | 删 R 规则后回退（结构说明缺失） |

结论：**v2 收敛版不可用**；R 规则中的结构操作必须保留/迁移完整后再删。

### 5.2 表级审核（30 张数据表 + 22 张真实表）

```text
完全正确约 50–60%；解析 30/30；
主要缺陷：算子进 name、Grade 未进 row_axis、多块/重复列过度展开、
         空计划、条件列缺失、OCR 范围值损坏（12.2513.25）。
```

### 5.3 类型判定初测

```text
type 31.7%（枚举未锁死，模型自造 P2_item_rows_matrix 等名）
role 82.9%（已决定 role 交 S4，废弃该项）
```

---

## 6. 已知问题清单（按优先级）

```text
P0  B1 收敛过度：删 R 规则导致冲击/硬度/断裂/持久/蠕变不产记录（42 vs 55）
P0  S4 化学成分漏选合金元素表（只给杂质表 → 6 条；全表兜底后 15 条）
P1  持久/蠕变行选择不稳定（σ/τ 取错行；温度条件丢失）
P1  热稳定材料牌号为空；条件值（温度/时间/冷却）未进记录
P1  探伤泛化行“逐根100%检验”与具体记录并存
P2  216 类 Grade 行轴、224 算子进 name、223 重复列过度展开
P2  类型判定枚举未锁死，准确率低
P2  空计划守卫已加，但空计划仍无 gap 说明
P3  源 PDF 两行数字导致范围损坏（如 12.2513.25）——按业务决定不修
```

---

## 7. 修复路线图（建议顺序）

```text
第 1 步：恢复基线
  - prompt.md 回到含 R1–R41 的 v1（或把结构操作完整迁入 plan_fields/rules.yaml）后，
    138 恢复 55 条；
  - 保留 prompt_core/rules.yaml/schema 作为新增层。

第 2 步：类别变体接线
  - run_s5_b1_one 接入 variant_router.route()；
  - 命中变体 → 用该变体 structure_hint + 示例；未命中 → base + gap；
  - 先补持久/蠕变/冲击/硬度/断裂 5 类示例（手写）。

第 3 步：schema 硬约束
  - value_operator 在有算子列时 required；
  - 热稳定/持久/蠕变 condition_columns required；
  - row_axis.role=grade（牌号表）。

第 4 步：类型判定锁枚举
  - type ∈ P1..P13，禁止自造名；重新测 41 张，目标 ≥85%。

第 5 步：gold 与回归
  - 40 张表（结构×类别）+ 138/0Cr13/GH3230；
  - regress_gold.py：记录数、关键字段、正确率、两次稳定性；
  - 不达标不合入。

第 6 步：0Cr13 + GH3230 全量
第 7 步：吞吐/并发（MTP vs DFlash2，8 并发）
```

---

## 8. 运行手册

```bash
# 单类 B1（真实 S4）
python scripts/run_s5_b1_one.py --doc 138_Ti60 \
  --index eval/reports/index_138 --category 室温拉伸 \
  --s4 eval/reports/full_138_v2/室温拉伸/s4.json \
  --out out/b1.json

# 单类 B2
python scripts/run_s5_b2_one.py --doc 138_Ti60 \
  --index eval/reports/index_138 --category 室温拉伸 \
  --b1 out/b1.json --s4 <s4.json> --common <common.json> \
  --fields "材料牌号,试验方法,试验数量,取样位置,取样方向,取样说明" \
  --out out/b2.json

# S6
python scripts/run_s6_min.py --doc 138_Ti60 --index eval/reports/index_138 \
  --category 室温拉伸 --plan out/b1.json --out out/s6.json

# 全流程（138）
python scripts/run_full_pipeline_concurrent.py --doc 138_Ti60 \
  --index eval/reports/index_138 --out eval/reports/full_138_x --workers 8

# 类型判定验证
python scripts/validate_type_classifier.py

# 变体路由单测
python -c "from variant_router import route; ..."
```

常见问题：

```text
- MinerU：需先 mineru server start，PATH 加 venv/bin（ninja）；
- 空计划：run_s5_b1_one 已加 plan={} 守卫；
- S4 漏表：全表兜底已开启（s4_hint 仅提示）；
- 隧道：9990→DGX01:9988(MTP)，9989→DGX02:9988(DFlash2)。
```

---

## 9. 文件清单（关键）

```text
s5_b1_tableplan/
  prompt.md                  v2（任务/输入/字段/输出/自检）
  schema.json                name 禁算子 + required
  config/prompt_core.md      12 条不变量
  config/plan_fields.md      字段填写方法
  config/rules.yaml          table_types + category_requirements
  config/variants.yaml       5 类 × 2 变体
  config/rule_migration.md   R1–R41 迁移台账
  examples_bank/*.jsonl      P1/P2/P3/P5 手写示例
scripts/
  run_s5_b1_one.py           B1 runner（含类型判定/变体注入）
  type_classify.py           模型类型判定
  variant_router.py          模型变体路由
  run_s5_b2_one.py / run_s6_min.py / run_full_pipeline_concurrent.py
  validate_type_classifier.py
eval/reports/
  full_138_v2/ … v5/         各版本基线
  data30*/annot_labels_*     人工标注
MODEL_SERVING.md             模型服务与性能对比
TABLE_STRATEGY.md            B1 语料/结构/方案
```

---

## 10. 教训（务必保留）

```text
1. 不要在没有金标准的情况下批量改 prompt；先固定 gold，再改；
2. 规则迁移必须“逐条迁移 + 单类回归 + 全量回归”后才删旧规则；
3. few-shot 必须结构完整且人工手写，脚本生成的示例可能本身有缺陷；
4. 类别差异（持久/蠕变/冲击/硬度）要用“变体 + 模型路由”，
   不要用关键词/结构启发式；
5. S4 的 data/supplement 是职责边界，B1 不应重复判定 role；
6. 测试必须走真实 S4→B1 链路，手拼 prompt 的探针只能做诊断；
7. 模型输出波动：同 prompt 两次结果可能不同，回归要跑两次；
8. 源 PDF 的 OCR 损坏（12.2513.25）不要在 S2/S6 用启发式修。
```

---

## 11. 当前直接可接手的第一步

```text
1. 恢复 prompt.md 结构规则（或把 R5–R16/R24–R28 完整迁入 plan_fields/rules.yaml）；
2. 跑 138 全量确认回到 55 条；
3. 接 variant_router + 补 5 类变体示例；
4. 按第 7 节路线推进。
```

---

## 12. 更新记录（2026-12-12 晚）

### 12.1 热处理制度 = B2-only 特殊类别（B1 不参与）

```text
pipeline：category == 热处理制度 时跳过 run_s5_b1_one，
          直接 run_s5_b2_one（不带 --b1），写空 b1.json/s6.json
B2：support_tables(heat=True) 收录 热处理/固溶/时效/淬火/回火 表；
    prompt R23 允许从 support_tables 抽 heat_records，
    复合单元格必须拆成 保温温度/保温时间/冷却介质
合并：项目名称=工序名称，标准要求=温度+时间+冷却，单位=°C
```

验证：

```text
138：固溶（相变点以下10~80°C / 2h / 油冷）、时效（680~720°C / 2~10h / 空冷）2 条，字段齐全
0Cr13：固溶 + 6 个时效（H510~H620）共 7 条，温度/时间/冷却齐全
```

### 12.2 两个关键 bug

```text
1. 模型重复输出两份 JSON → parse 失败 → 空计划
   修复：parse_json 用 raw_decode 解析第一个完整对象；
   修复后 138 冲击/硬度/持久 3 类恢复（50 → 55）。
2. S6 用 column_attrs 的 grade 覆盖行轴牌号
   修复：跳过挂在 row_axis 列上的 grade 属性；
   修复后 0Cr13 室温拉伸 牌号从“全 H620”变为 H510/H540/H550/H565/H595/H620。
```

### 12.3 探伤 inspection 表过滤

```text
初版：探伤类别保留所有 inspection 表 → 检验项目汇总表被误收（138 涨到 82 条）
终版：仅当列名含 检验项目/取样数量/取样部位/章条/试验方法 才丢弃；
      UT 要求表（直径/平底孔/噪声）保留 → 138 探伤 5 条（4 具体 + 1 条款）
```

### 12.4 当前基线

```text
138：55 条，16 类齐全（v10）
0Cr13：75~97 条，波动来自 B2 的“纯洁度/非金属夹杂明细”是否展开；
       热处理 7 条、室温拉伸 24 条（6 牌号）稳定
```

### 12.5 已知仍未解决

```text
1. 化学成分区间被 MinerU 拼接（12.2513.25 等）——源解析问题，按约定不修；
2. 表 3 纵/横两行被合并（1010/4535/3923/实测值实测值）——源解析问题；
3. B2 明细类记录（纯洁度/夹杂）运行间波动，需复跑或提示词稳定；
4. 晶粒度/铁素体取样列偶发为空；
5. 化学成分多一条“N 不允许超过最大值”条款噪声。
```

---

## 13. v20 前端接入 V30 路线（2026-12-12）

### 13.1 架构

```text
浏览器 http://127.0.0.1:25173  (v20 web 容器, nginx)
  -> /v1 反代 api-gateway:28000
  -> orchestration:28001  (pipeline_v2 runner)
      -> PIPELINE_URL=http://172.25.112.1:18080  (Windows 宿主机)
          -> V30 pipeline service (FastAPI, port 18080)
              S1 MinerU(DGX02) -> S2 chunks -> S3 -> S4 -> B1/B2 -> S6 -> aggregate
      <- /tasks/{id}/status, /tasks/{id}/result
  -> records/result 落 minio + postgres
```

### 13.2 V30 服务

```text
文件: prompt_engineering_v30/service/v30_pipeline_server.py
接口: POST /upload, GET /tasks/{id}/status, /result, /ocr, /healthz
任务目录: service/tasks/<task_id>/{input.pdf,doc.structured.json,index,out,state.json,result.json}
启动: powershell -File service/start_pipeline.ps1
自启: HKCU\...\Run 键 V30PipelineService（已注册）
日志: service/service.log / service.err.log
模型: V30_BASE_URL=http://127.0.0.1:9989/v1 (NVFP4+DFlash2)
热处理: 该类别 B2-only（B1 跳过）
```

### 13.3 v20 侧配置

```text
/home/lango/projects/extract_doc_v20/.env
  PIPELINE_URL=http://172.25.112.1:18080   # WSL 网关 = Windows 宿主
  WEB_PORT=25173
脚本: scripts/sync_v30_endpoint.sh  # 重启后重算网关并更新 PIPELINE_URL
```

### 13.4 数据库清理

```text
已执行:
  docker compose down -v            # 删 postgres-data / minio-data 卷
  rm -rf app/services/orchestration/data/*   # 后由 git checkout 恢复种子
  docker compose up -d              # 重新迁移 + seed（默认配置(paike)）
现状: documents/runs 为空，仅有 seed profile
```

### 13.5 端到端验证（已通过）

```text
1. 通过 28000 上传测试 PDF -> document id
2. POST /v1/documents/{id}/runs {"engine":"v2"}
3. 轮询 /v1/runs/{id}: RECEIVED -> OCR_RUNNING -> SANDBOX_RUNNING -> STRUCTURED_READY
   端到端约 2 分钟（MinerU 命中缓存）
4. GET /v1/runs/{id}/records -> 40 条（室温拉伸）
5. 经 25173 反代访问 /v1/documents 正常
6. 测试文档已删除，DB 恢复为空
```

### 13.6 已知问题

```text
1. V30 服务跑在 Windows 宿主，WSL 网关 IP 变化后需执行 sync_v30_endpoint.sh；
2. 样例 PDF 出现 “16001.2” 这类拼接值，需确认是 MinerU 合并单元格还是 B1 列映射；
3. v20 的 OCR/沙箱/复核仍为 fake（SIMULATION_MODE），当前仅走 pipeline_v2 抽取；
4. 服务进程为 HKCU 自启，非 Windows 服务，崩溃后需手动/重登录拉起。
```
