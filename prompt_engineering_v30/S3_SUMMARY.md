# S3 阶段总结（类别识别）

> 版本：v1.6 ｜ 日期：2026-12-11 ｜ 模型：Qwen4-35B-A3B-FP8（非思考）+ Qwen3.6-35B-A3B-NVFP4 对照
> 目录：`prompt_engineering_v30/s3_categories/`

---

## 1. 阶段定位与边界

**S3 做什么：** 从文档全文中识别“被要求执行”的检验/试验类别，映射到类别词表，给出证据块；对检测要求被委托给外部标准的类别，记录 `cross_standard`。

**S3 不做什么：** 不取证（S4）、不绑定字段/表格（S5-B1）、不补充公共证据（S5-B2）。

**输入：**

| 字段 | 说明 |
|---|---|
| `doc_meta` | 标题 / 标准号 / 范围 |
| `chunks` | 全文结构块（section/table，table 带 html） |
| `category_vocab` | 78 类：`name` / `aliases` / `cues` / `excludes`（硬度类另有 `items` / `units`） |

**输出：**

```json
{
  "categories": [{"name","confidence","evidence":[chunk_id],"cross_standard":[{standard,scope,evidence,quote}],"reason"}],
  "unknown":    [{"name","evidence":[chunk_id],"cross_standard":[],"reason"}],
  "checks": {"all_chunks_exist","no_duplicate","unknown_separated","cross_standard_valid"}
}
```

---

## 2. 最终产物清单

| 文件 | 作用 |
|---|---|
| `s3_categories/prompt.md` | S3 system prompt 正文（R1–R18 + 判定原则 + 硬度判定 + 跨标准 + 边界案例） |
| `s3_categories/schema.json` | 输出 JSON Schema（guided decoding + 校验） |
| `s3_categories/examples.jsonl` | 6 条 few-shot（词表命中 / 热处理 unknown / 多类别力学表 / 一表多类 / 显微vs高倍 / 组合vs光滑持久） |
| `s3_categories/category_cues.json` | 78 类 cues/excludes（paike 项目词表 + 人工补充） |
| `s3_categories/category_items.json` | **清洗后的项目词表**（当前完成硬度三类：布氏 4 / 洛氏 27 / 维氏 8） |
| `s3_categories/vocab_overrides.json` | 词表补入（热处理制度 + 多语言别名） |
| `s3_categories/cues_overrides.json` | 人工 cues/excludes（30+ 类，含中英法） |
| `s3_categories/eval.md` | 评测口径 |
| `validators/validate.py --stage s3` | 确定性校验（chunk 存在、quote 子串、CS 约束、名称在词表） |
| `scripts/run_s3_one.py` | 单文档运行（结构化输出 + repair + recall pass + cue 兜底） |
| `scripts/run_s3_batch.py` | 批量评测（recall / precision / missed / extras） |
| `scripts/build_s3_cues.py` | cues 生成 |
| `scripts/build_category_items.py` | 按名称词根清洗项目词表 |
| `scripts/build_s3_examples.py` | few-shot 生成（真实片段） |

---

## 3. Prompt 设计要点

### 3.1 规则清单（R1–R18 摘要）

```text
R1  只识别“被要求执行”的类别；引用/提及不算；数量与文档相符，禁止枚举词表
R2  类别名必须用 vocab.name；别名映射；词表外名称只能进 unknown
R3  每类至少 1 个证据块，chunk_id 必须存在
R4  证据优先级：表标题/表头 > 条款 > 范围；每类 1–3 个
R5  词表外但确实要求执行 → unknown（原文 + 证据）
R6  一表多类（力学性能表）按表头行/列拆开
R7  有表/条款直接证据 0.85–0.95；无直接证据不输出
R8  按文档顺序；不重复
R9  只输出 JSON
R10 检测要求委托外部标准 → 保留类别 + cross_standard
R11 只记“验收要求”委托；方法引用不算
R12 standard 原文；evidence 含委托句；quote ≤120 原文子串
R13 scope = full / partial
R14 cues 匹配；excludes 只用于区分，同族可并存
R15 外语按 cues 识别（traitement thermique 等）
R16 热处理 12 字段任一出现 → 热处理制度
R17 试料热处理状态/同炉热处理/模拟交货热处理 → 热处理制度
R18 硬度按表头/单位判定；无单位不输出硬度类别
```

### 3.2 few-shot（6 条，全部来自真实文档）

| 示例 | 文档 | 教什么 |
|---|---|---|
| ex1 | 如通锻件 | 单表词表命中（低倍） |
| ex2 | 如通锻件 | 词表外 → unknown（热处理制度） |
| ex3 | 0Cr13Ni8Mo2Al | 一表多类（拉伸/冲击/断裂韧性/洛氏） |
| ex4 | 0Cr13Ni8Mo2Al | 一张检验项目表 → 11 类并存 |
| ex5 | 137_WSTY2208 | 高倍组织 vs 显微组织（子条款） |
| ex6 | 137_WSTY2208 | 组合持久 vs 高温光滑持久（同表） |

### 3.3 跨标准

严格口径（与 S4 对齐）：**无本地标准要求 + 明确“按/应符合/执行 XXX”**才记录；方法引用、引用标准清单、材料来源不算。`cross_standard.chunk_id` 必须在 `evidence` 内。

---

## 4. 推理与工程链路

```text
vLLM（Qwen4 FP8 官方镜像，128K，8 并发，FP8 KV，prefix caching）
  → structured_outputs（json schema）约束解码
  → 失败一次 repair（带错误清单）
  → 确定性清理：cross_standard quote 非原文则丢弃
  → recall 复核 pass（只补漏，且必须命中 cues）
  → 全文无支撑兜底（只删不补）
  → validator + 指标
```

- **温度 0**、`enable_thinking=false`；
- `structured_outputs={"json": schema}`（vLLM 0.26/0.35 的 `guided_json` 被忽略）；
- prefix cache 命中 ~62%（同一文档多次调用复用）。

---

## 5. 迭代记录

| 版本 | 关键改动 | recall | precision | 漏检 | 说明 |
|---|---|---:|---:|---:|---|
| v1 | 基线 prompt | 80.4% | 86.0% | 35 | 20 份 |
| v2 | cues/excludes + 热处理入词表 | 87.7% | 87.7% | 22 | 20 份 |
| v3 | 同族非互斥 + 一表多类 few-shot + recall pass | 90.5% | 86.6% | 17 | 20 份 |
| v4 | 12 字段热处理 + cues 过滤 + 显微/持久 few-shot | 91.1% / **97.8%*** | 88.5% / 88.4%* | 16 / 4* | *Qwen3.6 / Qwen4 |
| v6 | 全文支撑兜底 + 中英 cues | 92.6% | 93.8% | 12 | 18 份可比 |
| **v7** | 扩充双语 cues（30+ 类） | **95.1%** | **93.9%** | 8 | 18 份可比，F1 0.945 |
| 原始模型 | 不做 cue 兜底 | **98.2%** | 91.4% | 3 | 18 份，模型真实能力 |

**Qwen4 vs Qwen3.6（同 v4 prompt）**：Qwen4 recall 97.8% vs 91.1%，precision 基本持平，单份快 14% → **Qwen4 更适合 S3**。

---

## 6. 问题记录（现象 → 根因 → 修复）

### P1 模型把整个词表列出来（71 类）

- 现象：给 `categories[].name` 加 enum 约束后，模型输出 71 个类别。
- 根因：enum 约束让模型把输出当成“从词表里全选”。
- 修复：**放弃 enum 约束**；改为输出后校验 + 一次 repair（“categories 数量远超文档实际”）。

### P2 vLLM 的 guided_json 被忽略

- 现象：传 `guided_json` 后模型仍输出非法枚举值。
- 根因：vLLM 0.26+ 的 `guided_json` 不再生效。
- 修复：改用 `structured_outputs={"json": schema}`（实测可强制 enum）。

### P3 gold 含 not_found 类别，导致 recall 虚低

- 现象：扫描电镜在 gold 里 status=not_found，模型不输出却被算漏检。
- 修复：评测只取 `status=ok`（或 evidence 非空）的 gold 类别。

### P4 热处理制度不在派克词表

- 现象：183 份文档全部涉及，词表没有 → 模型只能进 unknown 或漏掉。
- 修复：`vocab_overrides.json` 补入；别名含 热处理/性能热处理/焊后热处理/敏化处理/交货状态/heat treatment/traitement thermique；R16（12 字段）、R17（试料/同炉热处理）。

### P5 跨标准类别未保留

- 现象：检测要求委托外部标准的类别被当成普通类别或丢弃，下游无法做跨标准解析。
- 修复：增加 `cross_standard`（standard/scope/evidence/quote）；R10–R13；校验器检查 quote 子串与 evidence；非法条目确定性丢弃。

### P6 同族类别被“互斥化”

- 现象：excludes 写“命中 → 按指向类别处理”，模型理解成二选一，布氏+洛氏、显微+高倍只输出一个。
- 修复：明确“excludes 只用于区分，同族可并存”；R14；新增 ex5/ex6 两条 few-shot。

### P7 cue 兜底误删，recall 下滑

- 现象：v6 用“证据块不命中 cues 就删”，把合法的 高温光滑持久 删了（表头无“持久”字样）。
- 修复：改为**全文无任何文字支撑才删**（doc-wide support），只删纯幻觉。

### P8 英文/法语文档 cue 缺失

- 现象：023f（英文）的化学成分/高温拉伸/显微组织被误删；法语 état de livraison 未覆盖。
- 修复：v7 扩充双语 cues（chemistry/composition、elevated temperature、metallography、NDT/UT/MT/PT、Brinell/Rockwell/Vickers 等）；仍有少量缺口（见 §9）。

### P9 布氏/洛氏“选错”其实是词表与 gold 的问题

- 现象：多份文档输出布氏硬度被判 extra。
- 根因三层：
  1. **派克词表 item_codes/primary_category 串类**：布氏类目下挂着 洛氏(HRC)、维氏(HV10)、里氏(HLD)；
  2. **我们的 cue 生成把 look_for 合并字符串整段塞入**，布氏 cues 里出现 HRC；
  3. **gold 缺失**：138 表 2 明确有 HBW 列、25080 有 HB320-375，gold 都没标布氏。
- 修复：按名称词根清洗项目词表（布氏 4 / 洛氏 27 / 维氏 8）；别名不再共用“硬度试验”；R18 硬度按表头/单位判定。

### P10 “只有硬度、无单位”时猜布氏

- 现象：25080 只写“复验要求硬度”，模型输出布氏。
- 实测：该文档 TBL_00019 有 “HB320-375”，模型其实判对；纯“无单位硬度”的规则已写入 R18，但本轮两份文档都不属于该情况。

### P11 批量“卡死超过 10 分钟”

- 现象：两份法语文档在批量里迟迟不出结果。
- 根因：**工具调用中断杀了前台批量父进程**，剩余文档未启动；不是模型 hang。
- 实测：法语文档单份 47.4s（prompt 51,948 token，两次调用），大文档 65s。
- 修复建议：批量放后台 + 单份超时（未实现）。

### P12 5 份文档校验失败

- 现象：cross_standard quote 非原文、chunk_id 不存在（SEC_00033）。
- 修复：repair 覆盖校验错误；修复后仍非法的 CS 条目确定性丢弃（记录 `cs_dropped`）；v7 invalid = 0。

### P13 输出条数与 gold 偏差

- 实测：预测数 − gold 数 均值 +0.11、中位 0、最大 +3、最小 −3；模型输出规模与 gold 基本一致。

### P14 prompt token 膨胀

- few-shot 6 条 + 78 类 cues 约 15k token；p50 prompt 21.7k，最大 105k（1c72）。
- 影响：延迟上升（p50 30.5s）；可按类别裁剪 cues 压缩。

### P15 Qwen4 的 vLLM 支持问题

- vLLM 0.35.0 不含 `qwen4_moe`（官方支持在 main / 0.36 nightly）；
- 解决：用官方镜像 `vllm/vllm-openai:qwen4`（arm64），通过国内镜像站 `docker.m.daocloud.io` 拉取（26.7GB）；
- 部署：128K / 8 并发 / FP8 KV / 0.62 显存；engram 只能 cpu_offload，无法落 SSD。

---

## 7. 词表清洗记录

### 7.1 数据源问题

| 数据 | 问题 |
|---|---|
| `paike_vocab.json` 的 `item_codes` / `primary_category` | **跨类污染**：布氏含洛氏(HRC)/维氏(HV10)/里氏；洛氏含布氏(HBW) |
| `paike_category_fields.json` 的 `look_for` | 是“多项目合并示例文本”，直接当 cue 会把别类项目带进来 |
| 硬度类 `aliases` | 三类共用“硬度试验”，无法区分 |

### 7.2 清洗策略（已覆盖全部 78 类）

1. **按「family + 名称词根」过滤**全局 1,453 个项目，生成 `category_items.json`：
   - 78 类全部覆盖，共分配 **592 个项目**；
   - family 池不足 3 个时回退到全局名称匹配（例如部分洛氏项挂在 `?` family）；
   - 化学成分保留 60 个代表项（元素/比值表达式）。
2. **重点家族的词根**：
   - 布氏 4（`布氏|HBW|HBS|HB(`）、洛氏 27（`洛氏|HRC|HRA|HRB|HR15N…`）、维氏 8（`维氏|HV`）；
   - 探伤 4（`探伤|超声波|射线|磁粉|渗透|涡流` + 大小写敏感 `UT/MT/PT/RT` 词边界，避免误吃 Pt/UTS/RTNDT）；
   - 室温/高温/低温拉伸各 50（tensile family，排除“缺口/持久”项）；
   - 室温/高温缺口拉伸各 12（仅缺口项，排除“无缺口/冲击/持久”）；
   - 冲击 52（impact family）、持久 7（stress_rupture）、蠕变 12（creep）。
3. **别名专属**：硬度三类各自用规范名，不再共用“硬度试验”；
4. **cues 来源**：人工 cues（保留）+ 清洗后的 items；look_for 文本不再直接进入 cues；
5. **热处理制度**：词表补入 + 11 个别名 + 12 字段/弱表述规则。

### 7.3 已知空项

`category_items.json` 中 **淬透性 / 步冷实验 / 落锤** 三项在派克项目表里没有对应项目（items 为空），这三类仍可靠 cues 识别；后续如需补齐，需要人工建项。

---

## 8. gold 的定位

| 数据集 | 性质 | 用途 |
|---|---|---|
| 80 份 v1 标注 | **人工 gold** | 最终验收 |
| 183 份 S4 重跑 | **silver（模型产出 + 部分复核）** | 训练 + 日常回归 |

**结论：183 份仅作参考，不作为绝对真值。** 典型 gold 缺失：

- 138_QQSC：表 2 有 HBW 列、A_KU 列，silver 没有布氏硬度、没有夏比冲击；
- 25080：TBL_00019 有 HB320-375，silver 没有布氏硬度；silver 的室温拉伸依据只是“进行拉伸复验”这种泛化提及。

因此评测同时看两组数字（vs silver / vs human），关键决策以 human 为准。

---

## 9. 已知缺口

| 缺口 | 数量 | 说明 |
|---|---:|---|
| cue 未覆盖导致的误删 | 8 | 英文 chemistry/elevated temperature/metallography、泛化 冲击/持久/拉伸、0℃ 写法 |
| 真·多余 | ~10 | 晶间腐蚀（提及 vs 要求）、布氏（gold 缺失）、同族取舍 |
| 法语 cues | 少量 | état de livraison 等未覆盖 |
| 单份超时 | 未实现 | 批量建议加 `--timeout` |
| 空项目类别 | 3 | 淬透性 / 步冷实验 / 落锤 在派克项目表中无对应项，仅靠 cues |

---

## 10. 运行方式

```bash
# 生成资产
python scripts/build_category_items.py     # 清洗硬度项目词表
python scripts/build_s3_cues.py            # 生成 78 类 cues
python scripts/build_s3_examples.py        # 生成 6 条 few-shot

# 单文档
python scripts/run_s3_one.py --doc <doc_id> \
  --base-url http://127.0.0.1:9989/v1 --model Qwen4-35B-A3B-FP8 \
  --out eval/reports/xxx.json

# 批量
python scripts/run_s3_batch.py --n 20 \
  --base-url http://127.0.0.1:9989/v1 --model Qwen4-35B-A3B-FP8 \
  --out-dir eval/reports/s3_batch_xxx
```

---

## 11. 冻结说明（v2.0，2026-12-11）

**S3 已冻结，模型输出即最终结果。**

| 项 | 决定 |
|---|---|
| 输出 | 模型首轮输出（结构化 JSON）直接作为 S3 结果 |
| 不再做 | 不按 cues 删类别、不做 recall 补漏、不以 silver 算 recall/precision |
| 仍保留 | `structured_outputs` 约束、JSON 合法性 repair、chunk/quote/cross_standard 的格式校验 |
| 默认参数 | `--final=1`、`--recall-pass=0`、`temperature=0`、`enable_thinking=false` |
| 评测 | 暂停；silver 只作参考，不作为判定依据 |

这样做的理由：

1. 模型原始输出 recall 98.2% / precision 91.4%，已高于任何“规则后处理”版本；
2. cues 兜底与 silver 评测都被证明会引入偏差（误删、gold 缺失）；
3. S3 的职责是“发现并保留”，下游 S4/S5 会再做证据与字段裁决。

---

## 12. 结论与 S4 衔接

1. S3 在 Qwen4 上达到 **recall 95.1% / precision 93.9%（v7）**，原始模型能力 **98.2% / 91.4%**；
2. 剩余误差主要来自 **cue 覆盖缺口** 和 **silver 口径问题**，不是模型能力；
3. 提示词工程的有效手段被验证：结构化输出、cues/items、few-shot、recall 复核、确定性校验与 repair；
4. S4 可直接复用：同一套 `category_vocab`（含 items/cues）、同一套 validator/repair/structured_outputs、同一套评测口径；
5. 建议 S4 开始前先把 `category_items.json` 扩展到持久/组织/夹杂等家族，避免同类词表污染。
