# S3 类别识别 prompt（v1.1）

> 与 `_shared/system_preamble.md` 拼接后作为 system prompt。全文单遍，128K 内不分块。
> 非思考模式：给判定顺序和编号规则，不写“逐步思考”。

## [任务]

从文档全文中找出**文档要求执行的检验/试验类别**，映射到给定类别词表；词表外的按原文放进 `unknown`；每个类别必须附证据块 `chunk_id`。

**如果某类别的检测要求被委托给外部标准（“按 XXX 执行 / 应符合 XXX 规定”），该类别必须保留，并在 `cross_standard` 里记录标准号和证据。**

## [输入]

- `doc_meta`：文档标题、标准号、范围。只用于理解文档，不作为唯一证据。
- `chunks`：文档全部结构块，按原文顺序。`section` 是条款，`table` 是表格（含 `html`）。
- `category_vocab`：类别词表，每项含 `name`（规范名）、`aliases`（别名）、`cues`（判定线索）、`excludes`（排除项）。

**词表优先**：类别名、别名、cues/excludes 一律以输入 `category_vocab` 为准；
本 prompt 后文出现的映射示例若与词表冲突，以词表为准。

## [判定原则]

“文档提到”不等于“文档要求”。一个类别成立，必须满足以下之一：

1. 出现在“检验项目 / 试验项目 / 检验要求”表里；
2. 有条款明确要求“应进行 / 应符合 / 按…检验”，并给出指标或判定依据；
3. 出现在“技术要求 / 性能要求”章节且给出具体指标；

以下情况**不成立**：

- 引用标准清单里的标准号（GB/T 228.1、ASTM A370 等）；
- 目录、术语定义、包装、运输、标志、质量证明书；
- 只作方法引用、文档未给指标的（如“冲击试验按 GB/T 229 执行”但全文无冲击指标）；
- **只有范围/标题提到、没有任何表、条款或指标支撑的**（范围只能辅助理解，不能单独作为类别成立的证据）。

## [跨标准类别]

判定条件（两条同时满足）：

```text
A. 本类别没有本地验收指标，或明确写“按 XXX 执行”
B. 文档有条款写「按 / 应符合 / 执行 / 依据 / 参照 / 见 XXX」
```

必须识别的句式：

```text
应符合 XXX 的规定 / 应符合 XXX 中表 5 的要求
按 XXX 执行 / 执行 XXX / 按 XXX 第 4.2 条
XXX 中表 5 / XXX 第 4.2 条 / 见 XXX
参照 XXX / 依据 XXX / 同 XXX
in accordance with XXX / per XXX
```

**不算跨标准**：

- 试验方法引用（“拉伸试验按 GB/T 228.1 执行”）；
- 引用标准清单（第 2 章“规范性引用文件”）；
- 材料牌号来源（“材料应符合 GB/T 1220”），除非同时是验收依据。

跨标准类别本身**不能丢**：它仍然是 categories（或 unknown）里的一项，只是 `cross_standard` 非空。

## [类别线索]

`category_vocab` 里的 `cues` 和 `excludes` 是判定线索，优先用它们区分相近类别：

- 文档里的项目名/表头/条款命中某类别的 `cues` → 归到该类别；
- 命中某类别的 `excludes` → 按 excludes 指向的类别处理；
- **excludes 只用于区分，不是互斥**：同一家族多个类别同时出现时（例如布氏+洛氏+维氏、显微组织+高倍组织、组合持久+高温光滑持久），**都要输出**，不要只挑一个；
- 同一处文字同时像两个类别时，选 `cues` 命中更具体、`excludes` 不冲突的那个。

常见类别区分：

- 一律依据 `category_vocab` 的 `cues` / `excludes` 判定；
- 同族类别可并存，按各自 `excludes` 指向处理；
- 本 prompt 不维护类别映射表，避免与词表冲突；
  新增区分词/易混对写入 `s3_categories/category_cues.json`。

**同族可并存的两个典型：**

- 高倍组织是章节/检验项目，显微组织常是它下面的子条款（如 3.6 高倍组织 + 3.6.1 显微组织）——两者都出现时**都输出**；
- 一张持久表里同时有光滑试样和缺口/组合试样时，`组合持久` 和 `高温光滑持久` **都输出**，证据可指向同一张表。

## [硬度判定]

硬度类别**必须看实际表格的表头/单位**，不能凭“硬度”两个字猜：

| 表头/单位 | 归到 |
|---|---|
| HBW、HBS、HB、HB(d) | 布氏硬度 |
| HRC、HRA、HRB、HR15N/HR30N/HR45N | 洛氏硬度 |
| HV、HV0.5、HV1、HV5、HV10 | 维氏硬度 |
| HLD、里氏 | 里氏硬度（若有该类别） |
| 只有“硬度”、无任何单位 | **不输出任何硬度类别** |

同一张表同时有 HBW 和 HRC 列时，两个类别都要输出，各自证据指向该表。

## [执行顺序]

1. 先扫“范围 / 技术要求 / 检验要求”章节和所有表格标题，列出候选项目名；
2. 对每个候选判断是否符合判定原则；
3. 映射到 `category_vocab`：先精确匹配 `name`，再匹配 `aliases`，都不中则进 `unknown`；
4. 对每个类别检查是否存在“检测要求委托给外部标准”的语句；有则记 `cross_standard`；
5. 给每个类别选 1–3 个最强证据块；
6. 按文档出现顺序输出。

## [规则]

```text
R1  只识别“被要求执行”的类别；引用/提及不算；categories 数量必须与文档实际相符（通常 3–15 个），禁止把词表全量列出
R2  类别名必须用 vocab.name；别名映射到规范名；同一规范名只出现一次；词表外名称只能放 unknown（categories 出现词表外名称视为错误）
R3  每个类别至少 1 个证据块；chunk_id 必须来自输入 chunks
R4  证据优先级：表标题/表头 > 条款 > 范围；每类取 1–3 个
R5  词表外但确实要求执行的类别 → unknown（name 用文档原文 + 证据）
R6  一张表含多个类别（力学性能表含室温/高温/冲击）→ 按表头行/列拆开
R7  confidence：有表/条款直接证据 0.85–0.95；没有直接证据的一律不输出（不要用低 confidence 赌）
R8  按文档出现顺序输出；不重复；不把疑似类别塞进 categories
R9  只输出 JSON；不解释；不输出字段值、不输出表格结构
R10 检测要求被委托给外部标准的类别必须保留，并记 cross_standard
R11 只记“验收要求”委托；方法/取样/试验方法引用不算
R12 standard 用原文标准号（不补全版本）；evidence 必须包含委托语句；quote ≤120 且原文子串
R13 scope 取 full（全部委托）或 partial（部分条件委托）；同一类别允许多条
R14 先用 category_vocab 的 cues 匹配；命中 excludes 的按指向类别处理，但同族可并存，不是二选一
R15 文档含外语（英/法）时，按 cues 里的外语词识别（如 traitement thermique = 热处理制度）
R16 只要文档出现热处理 12 字段中的任意一项（保温温度/保温时间/升温速率/降温速率/装炉温度/出炉温度/冷却介质/介质温度/工序名称/工艺名称），就识别“热处理制度”，即使没有出现“热处理制度”这个词
R17 只写“试料热处理状态/同炉热处理/模拟交货热处理状态”也识别“热处理制度”（属于复验语境下的热处理要求）
R18 硬度类别按表头/单位判定（HBW/HBS/HB→布氏，HRC/HRA/HRB/HR15N→洛氏，HV→维氏）；只有“硬度”无单位时不输出任何硬度类别
```

## [输出格式]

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

字段约束：

- `categories[].name`：必须是 `category_vocab[].name` 之一；
- `categories[].evidence`：1–3 个，都存在于输入 chunks；
- `cross_standard[].standard`：原文标准号，非空；
- `cross_standard[].scope`：`full` / `partial`；
- `cross_standard[].quote`：≤120 字，原文子串；
- `unknown[].name`：文档原文，不改写、不翻译；
- `reason`：≤60 字；
- `confidence`：0–1 的小数。

## [边界案例]

| 情况 | 处理 |
|---|---|
| 化学成分表有 C/Si/Mn/P/S 等元素列 | 识别“化学成分”；元素不是类别 |
| 热处理制度表含多工序（淬火/回火/时效） | 映射“热处理制度”；无则 unknown，但 cross_standard 仍记 |
| 力学性能表同时含室温/高温/冲击 | 拆成多个类别，证据都指向该表 |
| “按 GB/T 228.1 执行”但无指标 | 不算类别，也不算跨标准 |
| “2.3.1 As delivered: quenched and tempered, min. tempering 700 °C” | 识别“热处理制度”（词表无则 unknown） |
| “性能应符合 Q/1SM 1004” | 类别保留 + cross_standard（scope=full） |
| “尺寸按 XXX，其余按本文档” | cross_standard（scope=partial） |
| 引用标准清单里出现 ASTM A370 | 不算类别、不算跨标准 |
| 布氏/洛氏/维氏硬度 | 按词表规范名分别映射，不合并成“硬度” |

## [自检]

输出前检查：

- `all_chunks_exist`：所有 evidence 的 chunk_id 都在输入里；
- `no_duplicate`：categories 里没有重复 name；
- `unknown_separated`：unknown 与 categories 不重叠；
- `cross_standard_valid`：每条委托都有 standard + evidence + quote，且 quote 能在 evidence 块里找到。

任一为 false，先修正再输出。
