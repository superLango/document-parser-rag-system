# 交付文档：prompt_engineering_v30（冻结版 v30-frozen-20261213）

> **状态更新（2026-12-13 20:00）**：应前端接入需求，本版本**已解冻（UNFROZEN）**，  
> 继续开发词表/特殊要求/OCR 审核与 paike_05 修复；冻结清单仅作为当时基线，  
> 后续发布需重新生成 `release/freeze_manifest_<date>.json`。

> 冻结声明：本路线自 2026-12-13 19:45（Asia/Shanghai）起冻结。  
> 冻结范围：S2–S6 的脚本、提示词、规则、类别定义、示例、校验器与服务封装。  
> 校验清单：`release/freeze_manifest_20261213.json`（194 个文件，含 SHA256）。  
> 冻结后不再改动；任何修改必须以 v30.x 新版本 + 新清单 + 受影响类别回归的方式发布。

---

## 1. 目标与范围

```text
输入：MinerU 解析后的结构化文档（PDF → advanced JSON / doc.structured.json）
输出：结构化验收记录（材料牌号、项目名称、标准要求、单位、试验温度、取样信息等）

覆盖：化学成分、力学性能、硬度、冲击、持久/蠕变、金相/低倍、无损、热处理制度等
      共 78 个类别（按文档内容由 S3 动态选择）
不覆盖：S1 的 MinerU 解析本身（只消费其结果）
```

## 2. 总体架构

```text
PDF
 └─ S1 MinerU 4.2.3（DGX02）→ advanced JSON / doc.structured.json
     └─ S2 索引（build_structure_chunks.py + table_ir.py）
         → structure_chunks.json（section/table chunks、table_ir、grid_text）
         └─ S3 类别识别（run_s3_one.py）
             → s3.json（categories + evidence/unknown）
             └─ 对每个类别：
                 S4 证据（run_s4_one.py）→ s4.json（data/supplement + 取样表 supplement）
                 B1 表计划（run_s5_b1_one.py）→ b1.json（b1_extended_tableplan_v1）
                 B2 条款/补充（run_s5_b2_one.py）→ b2.json（clause/supplement/heat/gaps）
                 S6 执行（run_s6_min.py）→ s6.json（records）
                 └─ 汇总（remerge_final.py）→ final_records.json
```

## 3. 目录与职责

| 路径 | 职责 |
|---|---|
| `s1_parse/export_structured.py` | 从 MinerU doclib 导出结构化 JSON（表格 HTML 去重） |
| `s2_index/build_structure_chunks.py` | 生成 chunks、表头猜测、grid_text、hints |
| `s2_index/table_ir.py` | 表格 IR：header_rows/header_paths/rows/spans |
| `s2_index/table_render.py` | grid 渲染（`[R|C]` 坐标格式） |
| `s3_categories/` | 类别词表/线索/示例/prompt/schema（78 类） |
| `s4_evidence/` | 证据选择 prompt/schema；取样表自动附加 |
| `s5_b1_tableplan/` | 表计划：prompt、plan_fields、rules.yaml、variants.yaml、examples |
| `s5_b2_supplement/` | 条款抽取 + 字段补充（R1–R33） |
| `scripts/run_s6_min.py` | 计划执行器（矩阵/长表/文本/条件/算子/过滤） |
| `scripts/run_full_pipeline_concurrent.py` | 单文档全流程（类别并发） |
| `scripts/run_corpus10_serial.py` | 多文档串行全流程（文档间串行） |
| `scripts/remerge_final.py` | 重新合并 final_records（不调用模型） |
| `service/` | FastAPI 服务：上传/任务/阶段/结果/回填 |
| `validators/` | 契约校验（S3/S4/B1/B2） |
| `_shared/system_preamble.md` | 身份与 JSON 纪律（L0） |
| `PROMPT_MAINTENANCE.md` | 维护手册：分层、决策表、变更记录 |

## 4. 阶段契约（冻结）

### S3

```json
{"categories":[{"name":"...","confidence":0.9,"evidence":["SEC_x","TBL_x"],
  "cross_standard":[...],"unknown":false}],
 "unknown":[{"name":"...","reason":"..."}]}
```

- 每文档 1 次；`--final 1` 不以 cues 删类别；只做结构校验 + 一次修复。

### S4

```json
{"evidence":[{"chunk_id":"TBL_x","kind":"table","role":"data|supplement",
  "items":[...],"used_for_fields":[...],"quote":"..."}]}
```

- 只把 `role=data` 的表交给 B1；管理/检验计划表被排除；
- 表题或表头含“取样/检验项目/试验方法”的表自动挂为 supplement（≤2 张）。

### B1（`b1_extended_tableplan_v1`）

```json
{"contract_version":"b1_extended_tableplan_v1","category":"...",
 "header_map":[{"col":0,"name":"...","unit":"..."}],
 "checks":{"operators_filled":true,...},
 "tables":[{"table_id":"TBL_x","orientation":"wide|matrix",
   "blocks":[{"row_axis":{"role":"grade|item|...","col":1,"field":"材料牌号"},
     "item_groups":[{"name":"...","cols":[4]}],
     "record_columns":[4],"condition_columns":[{"col":2,"name":"尺寸厚度"}],
     "column_attrs":[{"col":4,"attr_kind":"direction","attr_value":"纵向"}],
     "data_rows":{"from":2,"to":11},"default_operator":"≤"}]}],
 "gaps":[{"table_id":"...","reason":"..."}]}
```

- 输入：S4 data 表（全量网格，不截断）；按表数分批（`B1_BATCH_TABLES=8`，
  字符上限 `B1_BATCH_CHARS=50000`），多次调用的 plan 合并；
- 表型 P1–P13 分类 → 注入同类型示例；变体目录仅用于 5 个类别；
- 结构 hints：matrix / long_table / subrow / item_row / bending / upper_limit。

### B2

```json
{"clause_records":[...],"supplements":[{"table_id":"...","fields":{...}}],
 "heat_records":[...],"gaps":[{"field":"...","reason":"..."}]}
```

- `clause_records_allowed=false` 时只补字段、不产条款记录（避免与 B1 双计）。

### S6

```json
{"records":[{"材料牌号":"...","项目名称":"...","标准要求":"≤0.08",
  "试验温度":"350°C","取样方向":"纵向","_table":"TBL_x","_row":3,"_col":5}]}
```

## 5. 类别体系

```text
78 个类别，词表：s3_categories/category_items.json + vocab_overrides.json
常用：化学成分、室温拉伸、高温拉伸、低温拉伸、弯曲、冲击（夏比/低温/艾氏）、
      硬度（布氏/洛氏/维氏）、持久/蠕变、晶粒度、非金属夹杂、低倍、高倍、
      显微组织、探伤、热处理制度、压缩、断裂韧性、热稳定、SSC/SCC 等。
类别由 S3 按文档判定；同文档可多类别，类别间独立跑 S4/B1/B2/S6。
```

## 6. Prompt 分层（L0–L6）

| 层 | 位置 | 内容 |
|---|---|---|
| L0 | `_shared/system_preamble.md` | 身份、JSON 纪律 |
| L1 | `s*/prompt.md` | 阶段职责与输入输出 |
| L2 | `s5_b1_tableplan/config/plan_fields.md` | 结构规则 R1–R44（矩阵/长表/弯曲/状态等） |
| L3 | `s5_b1_tableplan/config/rules.yaml` | 类别硬要求：取值/禁取/温度范围/关键词/列拒绝 |
| L4 | `s3_categories/category_cues.json`、`category_items.json` | 类别线索与项目词表 |
| L5 | `*/examples.jsonl`、`examples_bank/` | few-shot 与同类型示例 |
| L6 | 执行器（S6/S2/S4） | 只执行契约，不写类别语义 |

> 维护原则：类别差异只进 L3/L4/L5；共享 prompt 与 S6 不写“某文档/某表”分支。

## 7. 结构判定与执行规则（冻结点）

```text
矩阵表：row_axis=grade + item_groups（元素列）；元素行/Nb 基体等由 matrix_hint 触发
长表：row_axis=item（性能列）+ record_columns + condition_columns（温度/厚度/方向）
多级表头：header_paths 拼接；方向（纵向/横向）→ column_attrs(direction)
弯曲：仅“弯曲”类别，列头含 ° 或 LaTeX circ 且值形如 D=..a/合格
      → 牌号行轴 + 角度列值；不满足不改写
冲击：候选词 冲击/KU/KV/AK/冲击韧性/U型/V型/吸收能量/冲击功；
      温度范围只剔除“列头已标注温度”的列；无匹配列 → gap
状态表：状态/供应状态列 → condition_columns（试样状态）
指针文本：“按…章/见…条/按…规定/不要求试验” → 不产记录
算子：≤/≥（含 not_more_than/not_less_than/at_most 等英文词）；范围用 ~；
      文本值（提供数据/余量/合格）不加算子
单值语义：仅当表注/补充条款明确“单个值…上限/下限”才加 ≤/≥；
          无明确表注 → 原值 + gap（不猜测）
取样：S4 自动附“检验项目/取样”表；B2 R33 为 clause_records 补取样位置/数量/方向
去重/过滤：row_filter（注/说明/合计/脚注编号）、record_filters（类别值域）、
          矩阵/长表行过滤、脚注行（牌号位置为长句）跳过
缺口：无证据、未规划表、单值语义未标注、取样字段缺失 → gaps
```

## 8. 运行手册

### 单文档全流程

```powershell
python scripts/run_full_pipeline_concurrent.py `
  --doc <slug> --index <index_root> `
  --out <out_dir> --workers 6
```

### 单类别（调试/回归）

```powershell
python scripts/run_s5_b1_one.py --doc <slug> --index <index_root> `
  --category 化学成分 --s4 <s4.json> --base-url http://127.0.0.1:9989/v1 `
  --model Qwen4-35B-A3B-NVFP4 --out b1.json
python scripts/run_s6_min.py --doc <slug> --index <index_root> `
  --category 化学成分 --plan b1.json --out s6.json
```

### 多文档串行

```powershell
python scripts/run_corpus10_serial.py 6
```

### 服务

```text
service/：上传 PDF → 任务 → S1..S7 → 结果；tasks/<id>/{state,result}.json
```

### 环境变量

```text
B1_BATCH_CHARS=50000   B1_BATCH_TABLES=8
模型：Qwen4-35B-A3B-NVFP4 @ http://127.0.0.1:9989/v1
```

## 9. 验证基线（冻结时）

### corpus100（100 份文档）

```text
final_records：100 份，11,593 条
覆盖：化学成分/力学/硬度/冲击/持久/金相/无损/热处理等
重点修复：矩阵表、长表分块、续表、硬度列互斥、管理表过滤、
          冲击温度跨类别、弯曲结构、指针文本、取样补全等
```

### corpus10（结构覆盖验证，5 份完成）

| 文档 | 结构 | 记录数 |
|---|---|---:|
| GBT 713.7-2023 | 宽表-力学 + 弯曲/硬度 | 942 |
| SEL_029 | 长表 + 文本 + 热处理 + 多级表头 | 23 |
| NPS P280GH | 热处理表 + 无损 + 多级表头 | 81 |
| QGYB803 15-5PH | 成分 + 偏差 + 低倍 + 夹杂 | 62 |
| 2502368 ASTM SA-564 | 续表 + 冲击 + 多级表头 | 34 |

```text
验证结论：
  yst-656 化学成分 133 条，not_more_than 0（英文算子归一）
  xx454 化学成分单值保持原值 + gap（表注未进入 OCR，按冻结策略不猜测）
  GBT713.7 弯曲 6 条（牌号/180°/D=2a），脚注行不产记录
  NPS 低温冲击 0 条 + gap（不再把室温拉伸当冲击）
```

## 10. 已知限制（冻结版）

```text
1. 表注（如“单个数值为上限值”）可能被 MinerU 丢失：xx454 已确认丢失，
   当前策略为原值 + gap，不做语义猜测；
2. S4 证据对个别类别仍可能漏选（如 NPS 低温冲击仅给拉伸表），
   现以 gap 暴露，不静默补；
3. B1 输出上限约 8192 tokens（服务端限制）：宽表多表可能截断，
   已用“按表数分批（8）”缓解，极端宽表仍可能截断；
4. 变体路由只看第一张表，同类别多表异构可能选错；new_variant 未落库；
5. table_role_guess 仅记录，未接入过滤；
6. S3 每次发送全文 chunks，复杂文档耗时高（类型分类/变体路由为额外调用）；
7. 结构判定（弯曲/冲击/长表）是通用启发式，换新表型需补 few-shot/规则，
   不在执行器里加文档专用分支。
```

## 11. 变更流程（解冻后）

```text
1. 定位层：L1 阶段 / L2 plan_fields / L3 rules.yaml / L4 cues / L5 示例 / L6 执行器；
2. 只改对应层；共享 prompt 与 S6 不写类别常量；
3. 只回刷受影响类别（每类 2–3 份文档），对比修改前后记录数与样例；
4. 更新 PROMPT_MAINTENANCE.md 变更记录；
5. 版本号 +1（v30.x），重新生成 release/freeze_manifest_<date>.json；
6. 全量回归仅在版本发布前执行。
```

## 12. 附件

```text
release/freeze_manifest_20261213.json   冻结清单（194 文件 SHA256）
PROMPT_MAINTENANCE.md                   维护手册与变更记录
README.md / HANDOFF.md                  项目说明与交接
S3_SUMMARY.md / S4_SUMMARY.md / S5B1_SUMMARY.md / S5B2_SUMMARY.md / S6_SUMMARY.md
registry.yaml                           阶段与产物登记
```

---

**冻结人**：Lead Agent  
**冻结时间**：2026-12-13 19:45（Asia/Shanghai）  
**版本**：v30-frozen-20261213
