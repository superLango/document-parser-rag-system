# S3 类别识别

> 状态：draft v1.1（2026-12-11）。输入为全文单遍（128K），输出类别 + 证据 + **跨标准标记**。

## 职责

一次调用识别文档中**被要求执行的检验/试验类别**，映射到类别词表，给出证据块；**如果该类别的检测要求被委托给外部标准，必须记录下来**，供 S4 与跨标准解析使用。

不做取证（S4）、不做字段（S5）。

## 输入

| 字段 | 说明 |
|---|---|
| `doc_meta` | `title` / `standard_no` / `scope`（范围原文） |
| `chunks` | 全文结构块：`chunk_id` / `type` / `title` / `section_path` / `text` / `html`（table） |
| `category_vocab` | 类别词表：`[{name, aliases}]`，name 为规范名 |

## 输出

```json
{
  "categories": [
    {"name": "室温拉伸", "confidence": 0.92,
     "evidence": ["TBL_00016", "SEC_00015"],
     "cross_standard": [],
     "reason": "表3 标题 + 3.4.1 条款"},
    {"name": "热处理制度", "confidence": 0.90,
     "evidence": ["TBL_00008"],
     "cross_standard": [
       {"standard": "Q/1SM 1004", "scope": "full",
        "evidence": ["SEC_00046"],
        "quote": "Ti-55531 钛合金棒材应符合 Q/1SM 1004 中 BASCA 态性能要求"}
     ],
     "reason": "表8 + 4.3 委托条款"}
  ],
  "unknown": [
    {"name": "热处理制度", "evidence": ["TBL_00008"],
     "cross_standard": [],
     "reason": "词表无此项，表8 为热处理制度表"}
  ],
  "checks": {"all_chunks_exist": true, "no_duplicate": true, "unknown_separated": true, "cross_standard_valid": true}
}
```

## 判定原则

**“文档要求执行” ≠ “文档提到”**。只有满足以下之一才算类别：

1. 出现在“检验项目/试验项目/检验要求”表里；
2. 有条款明确要求“应进行/应符合/按…检验”；
3. 出现在“技术要求/性能要求”章节且给出指标；
4. 交货状态/热处理状态（淬火+回火、正火、固溶+时效、退火、去应力；quenched and tempered / normalized / solution treated and aged）属于“热处理制度”，即使只写在“其他要求/交货状态”里。

以下**不算**：

- 引用标准清单里的标准号（GB/T 228.1 等）；
- 目录、术语定义、包装/运输/标志；
- 仅作为方法引用出现（“按 GB/T 229 进行冲击试验”里，若文档没有给出冲击指标，不算类别）；
- **只有范围/标题提到、没有任何表、条款或指标支撑的**（范围只能辅助理解）。

## 跨标准类别（必须保留）

**当某类别的检测要求不是本文档自行规定，而是委托给另一个标准时，该类别仍然要识别并保留，同时记录 `cross_standard`。**

### 判定（两条同时满足）

```text
A. 本类别没有本地「标准要求」：类别相关的表/条款里没有给出验收指标，或明确写“按 XXX 执行”
B. 文档中有条款明确写「按 / 应符合 / 执行 / 依据 / 参照 / 见 XXX」
```

### 不算跨标准

- 试验方法引用（“拉伸试验按 GB/T 228.1 执行”）——方法不是验收要求；
- 引用标准清单（第 2 章“规范性引用文件”）里的标准号；
- 材料牌号来源（“材料应符合 GB/T 1220”）——除非它同时是验收依据。

### 书写方式（识别这些句式）

```text
应符合 XXX 的规定 / 应符合 XXX 中表 5 的要求
按 XXX 执行 / 执行 XXX / 按 XXX 第 4.2 条
XXX 中表 5 / XXX 第 4.2 条 / 见 XXX
参照 XXX / 依据 XXX / 同 XXX
in accordance with XXX / per XXX
```

### scope

| 值 | 含义 |
|---|---|
| `full` | 该类别的全部验收要求都委托给外部标准 |
| `partial` | 只有部分条件委托（如尺寸、状态、试验温度、某个指标） |

### 输出约束

- `standard`：原文标准号，**不补全、不推断版本**；
- `evidence`：包含该委托语句的块，必须是输入 chunks；
- `quote`：≤120 字，原文子串，优先取包含标准号的那句；
- 同一个类别可以有多条委托（不同条件委托不同标准）。

## 规则

```text
R1  只识别“被要求执行”的类别；引用/提及不算
R2  类别名必须用 vocab.name；别名/同义词映射到规范名；同一规范名只出现一次
R3  每个类别至少 1 个证据块，chunk_id 必须存在于输入
R4  证据优先级：表标题/表头 > 条款 > 范围；每类取 1–3 个最强证据
R5  词表外但文档明确要求执行的类别 → unknown（name 用文档原文 + 证据）
R6  同一张表含多个类别（力学性能表含室温/高温/冲击）→ 按表头行/列拆开
R7  confidence：表/条款直接证据 0.85–0.95；无直接证据不输出
R8  按文档出现顺序输出；不重复；不输出词表外的“疑似类别”到 categories
R9  只输出 JSON；不解释；不输出字段值
R10 检测要求被委托给外部标准的类别，必须保留并记 cross_standard；不能因为“本文档没指标”就不识别
R11 只记“验收要求”委托；方法/取样/试验方法引用不算跨标准
R12 cross_standard.standard 用原文标准号；evidence 必须包含委托语句；quote ≤120 且原文子串
R13 scope 取 full / partial；同一类别允许多条
```

## 边界案例

| 情况 | 处理 |
|---|---|
| 化学成分表（元素列） | 识别“化学成分”；元素本身不是类别 |
| 热处理制度表（多工序） | 词表有则映射；无则 unknown，但 cross_standard 仍要记 |
| 力学性能表含室温/高温/冲击多行 | 拆成多个类别，各自证据指向同一表 |
| “按 GB/T 228.1 执行”但无指标 | 不算类别（方法引用） |
| “2.3.1 As delivered: quenched and tempered, min. tempering 700 °C” | 识别“热处理制度”（词表无则 unknown） |
| “性能应符合 Q/1SM 1004” | 类别保留 + cross_standard（scope=full） |
| 硬度（布氏/洛氏/维氏） | 按词表规范名映射，不合并成“硬度” |
| 晶粒度/非金属夹杂/低倍/显微组织 | 金相类，按词表映射 |

## 校验（validators/validate.py --stage s3）

- `categories[].name` 非空、不重复
- `evidence[]` ⊆ 输入 chunks
- `unknown[].name` 与 `categories[].name` 不重叠
- `cross_standard[].evidence ⊆ evidence ∪ chunks`；`standard` 非空；`quote` ≤120 且为原文子串
- `checks` 全为布尔

## 下游用法

```text
S4：把 S3 的 cross_standard 作为先验，确认“无本地标准要求 + 明确委托”后，写入 evidence 与 cross_standard
跨标准解析（B2/S6）：用 standard + quote 去外部标准取要求，补本类别缺失的验收值
```

## 评测（eval.md）

- 类别 recall ≥0.98、precision ≥0.95
- unknown 命中率 ≥0.90（重点：热处理制度）
- **跨标准类别召回 ≥0.95**（对 gold cross_standard）
- 幻觉类别 = 0
