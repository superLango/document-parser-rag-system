# 提示词工程维护手册（v1）

> 适用范围：`prompt_engineering_v30/` 全部阶段（S3/S4/S5-B1/S5-B2/S6）与相关配置。
> 目标：任何维护动作都能定位到唯一层级，不重复、不冲突、不越界。

---

## 1. 分层架构（单一职责）

| 层 | 文件 | 只负责 | 不允许出现 |
|---|---|---|---|
| L0 公共前缀 | `_shared/system_preamble.md` | 身份、JSON 纪律、禁止编造、按 schema 输出 | 输入结构、字段清单、类别名、示例 |
| L1 阶段任务 | `s3_categories/prompt.md`、`s4_evidence/prompt.md`、`s5_b1_tableplan/prompt.md`、`s5_b2_supplement/prompt.md` | 任务、输入、输出、自检 | 结构细则（归 plan_fields）、类别口径（归 rules.yaml） |
| L2 结构规则 | `s5_b1_tableplan/config/plan_fields.md` | 表型、字段、行轴、列属性、条件列、算子、边界（R 编号） | 具体类别要求 |
| L2b 核心不变量 | `s5_b1_tableplan/config/prompt_core.md` | 跨类别、跨结构都成立的 ≤12 条硬规则 | 细则、类别 |
| L3 类别规则 | `s5_b1_tableplan/config/rules.yaml` | `table_types` + `category_requirements`（take/need/forbid + 结构化字段） | 结构通用规则 |
| L4 契约 | `s5_b1_tableplan/schema.json` 等各阶段 schema | 字段名、必填、枚举 | 业务规则 |
| L5 示例 | `examples.jsonl`、`examples_bank/*.jsonl`、`config/variants.yaml` | 通用 few-shot、表型 few-shot、类别变体 | 新增规则（规则必须进 L2/L3） |
| L6 执行器 | `scripts/run_s6_min.py` | 只执行契约字段：行轴/项目/条件/属性/行算子/矩阵/范围/正则 | 任何类别判断 |

```text
判定口诀：
  结构问题 → plan_fields（+ B1 输入事实）
  类别问题 → rules.yaml
  词表问题 → s3_categories/*.json（+ vocab_service）
  证据选择 → s4_evidence/prompt.md + exclude_management
  契约字段 → schema + S6 同步实现
  示例问题 → examples_bank / variants
```

---

## 2. 各层维护说明

### 2.1 L0 `system_preamble.md`

- 只保留与阶段无关的约束；输入字段、quote 长度、checks 项等一律写在各阶段 prompt / schema。
- 修改后必须确认所有阶段（S3/S4/B1/B2）都不依赖被删内容。

### 2.2 L1 阶段 prompt

- `s3_categories/prompt.md`
  - 任务：类别识别；判定线索以输入 `category_vocab` 为准（词表优先）。
  - **不在这里维护类别映射表**；易混对、别名、英文词一律写 `category_cues.json`。
- `s5_b2_supplement/prompt.md`
  - 任务：字段补充、条款记录、热处理记录。
  - 方法号优先 `method_vocab`；vocab 未命中时才用 `config/method_overrides.json`
    （由 runner 注入 `method_fallbacks`，属数据层兜底），prompt 内不写具体标准号。
- `s4_evidence/prompt.md`
  - 任务：选 data/supplement 证据。
  - 管理/检验计划/复验/偏差表排除规则在此；确定性兜底在 `run_s4_one.exclude_management`（只按表题+表头关键词剔除，可审计 `management_dropped`）。
- `s5_b1_tableplan/prompt.md`
  - 只写任务、输入（含 `columns_meta` / `matrix_hint` / `subrow_hint`）、输出示例（含 `header_map` / `checks`）、自检。
  - 边界表只引用 plan_fields 的 R 编号，不重复细则。
- `s5_b2_supplement/prompt.md`
  - 任务：字段补充、条款记录、热处理记录。
  - 方法号与兜底规则见 2.2 上文；prompt 内不写具体标准号。

### 2.3 L2 `plan_fields.md`（结构规则唯一来源）

- 只写“任何类别都成立”的结构规则：
  - 表型（P1–P13）、`row_axis`、`record_columns`、`columns`、`item_groups`、`column_attrs`、`condition_columns`
  - 重复列（duplicate_of）、矩阵（matrix_hint）、厚度子行（subrow_hint）、行级算子、范围列、单元格正则
- 新增结构规则：在文末追加 `R37、R38…`，并在 `prompt.md` 边界表引用，不复制正文。
- 历史编号 R5–R36 保留，不重排；以本手册与 `prompt.md` 引用为准。

### 2.4 L3 `rules.yaml`（类别口径唯一来源）

```yaml
category_requirements:
  <类别>:
    take: 只取什么
    need: [必须做到的事]
    forbid: [禁止的事]
    # 结构化字段（B1 代码直接读取，不要写死在代码里）
    columns_deny: [列头/项目名关键词黑名单]
    heat_table: true            # 允许 heat_treatment_v1 表
    inspection_keep: [检验表保留列关键词]
    condition_group_prefer: 组名 # 多组温度时优先取哪组
```

维护规则：

- 任何“某类别才成立”的要求，只写这里。
- 新增结构化字段时，必须同步在 `run_s5_b1_one.py` 的读取逻辑和本手册登记。
- 当前结构化字段：`columns_deny`、`heat_table`、`inspection_keep`、`condition_group_prefer`。

### 2.5 L4 schema 契约

- 每个字段必须满足其一：
  - **执行字段**：S6（或对应执行器）会读取；
  - **诊断字段**：只用于审计/回放，S6 忽略，但 schema 描述中必须标注“diagnostic”。
- 当前执行字段（S6）：
  `header_rows`、`data_rows`、`row_axis`、`record_columns`、`item_groups`、
  `column_attrs`、`condition_columns`、`row_value_operators`、
  `range_pairs`、`cell_value_regex`、`cell_value_replacements`、
  `row_filter`、`record_filters`、`schema/heat_treatment`（热处理表）。
- 当前诊断字段（S6 忽略）：
  `footnote_rows`、`row_keys`、`unresolved`、`value_mode`。
- 新增 schema 字段前先决定归属：执行 → 同时改 S6；诊断 → 在 schema 描述标注。

### 2.6 L5 示例

- `examples.jsonl`：通用 few-shot，只放跨类别通用结构。
- `examples_bank/<table_type>.jsonl`：按表型（P1/P2/P3/P5…），结构示例。
- `examples_bank/matrix_element_rows.jsonl`：矩阵表专项示例。
- `config/variants.yaml`：类别变体；新增类别变体只改这里 + 对应示例文件。
- 示例与规则冲突时：以规则为准，并修示例。

### 2.7 L6 S6 执行器

- 只执行契约字段，不写类别判断、不做“业务兜底”。
- 当前支持：行轴（grade/item/temperature/direction）、item_groups、column_attrs（grade/temperature/direction/level）、condition_columns（含“热处理制度”拼接、尺寸厚度守卫）、row_value_operators（le/ge 归一）、矩阵分支（role=item）、range_pairs（min~max）。
- 修改 S6 前先确认：该行为是否应由 L2/L3 表达；能由规则表达的不写进代码。

---

## 3. 问题类型 → 修改位置（决策表）

| 问题现象 | 首先检查 | 修改位置 | 不要改 |
|---|---|---|---|
| 类别漏/多、类别名不对 | S3 输出、`category_vocab` | `vocab_overrides.json`、`category_cues.json`、`category_items.json` | S3 prompt 硬编码 |
| 选错表/漏表（含管理表污染） | S4 evidence | `s4_evidence/prompt.md` + `exclude_management` | B1/S6 |
| 行轴错、矩阵/宽表判断错 | plan 的 row_axis/orientation | `plan_fields` R34/R35 + `matrix_hint` | S6 |
| 方向写成数值、方向丢失 | column_attrs | `plan_fields` R31/R32 | S6 |
| 厚度子行丢值/重复 | subrow_hint | `plan_fields` R36 + `enforce_subrows` | 通用 prompt |
| 同值重复列 | duplicate_of | `plan_fields` R33 + `drop_duplicate_columns` | S6 去重 |
| 行属性丢（品种/状态/厚度） | condition_columns | `plan_fields` R29 + rules `need` | 通用 prompt |
| 类别特有字段/列（硬度、低倍、夹杂…） | rules.yaml 对应类别 | `rules.yaml`（含 columns_deny 等） | plan_fields、S6 |
| 项目名不统一 | `item_vocab` | `category_items.json` + `vocab_service` | prompt 里写死 |
| 方法号旧/缺 | `method_vocab` | `vocab_service.methods_for` + B2 R34 | prompt 硬编码 |
| 温度缺失/取错组 | condition_columns / attrs | rules `condition_group_prefer` + `plan_fields` | S6 类别分支 |
| 契约字段要求了但没生效 | schema vs S6 | 要么实现 S6，要么标 diagnostic | 只改 prompt |
| 输出格式/必填字段错 | schema | schema + prompt 示例同步 | 只改示例 |

---

## 4. 维护流程（每次改动按顺序）

```text
1. 复现：明确文档、类别、现象（记录 doc/类别/表 id/字段）
2. 定层：用第 3 节决策表判断属于 结构 / 类别 / 词表 / 证据 / 契约 / 示例
3. 最小改：只改对应层的一个位置；禁止“顺手”改其他层
4. 契约检查：新增字段是否执行？示例是否同步？规则是否重复？
5. 单类别验证：只跑出问题的类别（S4/B1/S6 按需），不整文档重跑；
   若改的是 S2/table_ir（表头、切块、表格结构），必须先重建该文档索引再跑。
6. 回归：至少 3 个 golden 样本（同类 1 + 相邻类 1 + 反例 1）
7. 记录：在本手册“变更记录”追加一行（日期/问题/层/文件/验证）
```

---

## 5. 冲突判定优先级

```text
结构：plan_fields（R 规则） > prompt_core（不变量） > prompt.md（示例性说明）
类别：rules.yaml > 阶段 prompt 里的类别示例
词表：category_vocab / item_vocab / method_vocab > prompt 内硬编码
契约：schema 决定字段是否存在；S6 决定字段是否生效
示例：与规则冲突时，规则优先，示例必须修
```

```text
发现同一规则出现在两处：保留“归属层”的那一处，另一处改为引用（R 编号/文件名）。
```

---

## 6. 验证规范

- 只跑问题类别：`run_s4_one` / `run_s5_b1_one` / `run_s6_min` 单类别调用。
- Golden 样本（结构）：
  `GJB2351A 室温拉伸`、`GBT14976 室温拉伸`、`YST656 化学成分`、
  `paike_02 化学成分`、`GBT3077 室温拉伸`、`SEL_078 高温光滑持久`、
  `HB20079 布氏硬度`、`GBT2054 晶粒度/洛氏硬度`、`SEL_013 低温冲击`。
- 验收项：
  - 行数≈源表数据行（不丢行、不膨胀）
  - 方向/温度/状态/厚度/锻件类型等条件非空且正确
  - 范围/算子/单位正确
  - 无管理表、偏差表、跨类别列混入
  - 重复记录只允许“业务上确实不同但字段未覆盖”的情况

---

## 7. 禁止事项

```text
1. 不在 S6 写任何类别名或类别判断
2. 不在通用 prompt（preamble / plan_fields / prompt.md）写类别口径
3. 不新增 schema 字段却不实现或标注 diagnostic
4. 不用“后处理去重”掩盖行属性丢失（先修行属性）
5. 不在 prompt 里硬编码方法号/类别映射（词表优先）
6. 不同时修改两层以上而不做分层回归
```

---

## 8. 变更记录

| 日期 | 问题 | 层 | 文件 | 验证 |
|---|---|---|---|---|
| 2026-12-13 | 契约字段 range_pairs/cell_value_regex 未执行 | L4/L6 | run_s6_min.py | paike_02 合成计划 min~max、regex 提取通过 |
| 2026-12-13 | 矩阵/牌号入轴冲突 | L2/L2b | prompt_core、prompt.md | paike_02 化学成分 20 条正确 |
| 2026-12-13 | 类别口径散落在代码 | L3/L6 | rules.yaml + run_s5_b1_one.py | HB 8 条无 HRC、持久 T=400 |
| 2026-12-13 | 管理/检验计划表污染 | L1 | s4 prompt + run_s4_one.py | SEL_052 证据空、SEL_030 表被排除 |
| 2026-12-13 | S3 类别映射表硬编码 | L1/L5 | s3 prompt + category_cues.json | liaoxin7/GBT14976 类别集合不变 |
| 2026-12-13 | B2 方法号硬编码 | L1/L5 | b2 prompt + method_overrides.json + runner | 化学成分/冲击 试验方法仍可补 |
| 2026-12-13 | 磁性能边界类别漏检 | L5 | category_cues.json | 需人工确认是否要求指标（当前按判定原则排除） |
| 2026-12-13 | 等级行轴占用材料牌号 | L3/L2 | rules.yaml（探伤）+ plan_fields R37 + B1 guard | SEL_047 探伤：质量等级=AA，材料牌号空 |
| 2026-12-13 | 行轴列/等级/尺寸轴处理 | L2/L6 | plan_fields R37 + fix_axis_conditions | SEL_046 尺寸厚度=e<50mm |
| 2026-12-13 | 条件名重复覆盖 | L2/L6 | plan_fields R38 + S6 同名拼接 | 熔炼/成品 记录正确；重复条件保留为诊断 |
| 2026-12-13 | 条件名“状态”未归一 | L2 | normalize_structure_fields（状态→试样状态） | SEL_070 输出“供应状态”（规范名） |
| 2026-12-13 | 说明/汇总行入数据 | L2/L6 | plan_fields R40 + S6 row_filter | SEL_012 12→4 条，说明行不产记录 |
| 2026-12-13 | 表头分组成项目名 | L2/L6 | S6 split_grade + R38 | SEL_066：牌号=Z2CND17-12、分析类型=成品和熔炼分析 |
| 2026-12-13 | 多 item 共用同列 | L2/L6 | item_row_hint + enforce_item_rows + R39 | SEL_017：item=抗拉强度，T=室温，值正确 |
| 2026-12-13 | 转置单列项目名错误 | L2/L6 | drop_generic_items（axis=item 时清空 items） | SEL_026：NO7718 × C/Mn/Si 正确 |
| 2026-12-13 | 文本技术条件表字段错位 | L2/L6 | R41 + S6 record_columns 文本模式 | SEL_022：项目名=补充要求、标准要求=文本 |
| 2026-12-13 | S2 表头行误判（数据行当表头） | S2 事实层 | `s2_index/table_ir.py` `_guess_header_rows` | SEL_017 重建索引：header_rows=1，记录 T=室温/350°C |
| 2026-12-13 | 级别/等级列未进条件 | L2/L6 | fix_axis_conditions 级别列扫描 | SEL_023：级别=AA，15 条 |
| 2026-12-13 | 高温拉伸混入室温行 | L3/L6 | rules `exclude_values` + record_filters | SEL_067：18 条，仅 400/500/600°C |
| 2026-12-13 | 条件列重复（试验温度×2） | L2 | normalize_structure_fields 去重 | SEL_067 T 不再“室温；室温” |
| 2026-12-13 | S2 修复后全量生效 | S2 | 重建 100 份索引 + 61 个类别重跑（6 并发） | 61/61 ok，final_records 重算 7745 条 |
| 2026-12-13 | 长表被当宽表（行=性能） | L2/L6 | plan_fields R42 + long_table_hint + enforce_long_table | SEL_041/046/062：T/方向/厚度落位 |
| 2026-12-13 | 矩阵条件只读表头 | L6 | S6 矩阵分支改为“行数据优先，表头兜底” | SEL_041 T=300、SEL_046 T=350±5°C |
| 2026-12-13 | 长表值列阈值过严 | L2 | 数值列占比 0.6→0.4 | SEL_046 纵向/横向两列都进入 record_columns |
| 2026-12-13 | 长表只覆盖一个温度段 | L2 | enforce_long_table 扩 data_rows 至整表 | SEL_046 由 8→16 条（室温+350） |
| 2026-12-13 | 矩阵分支未应用 row_filter | L6 | S6 矩阵循环加行过滤 | SEL_046 脚注行不再成记录 |
| 2026-12-13 | level/direction 属性冲突 | L2 | enforce_long_table 清理 level 后缀 | SEL_046 项目名不再带“（规定值(横向)）” |
| 2026-12-13 | B1 输入超上下文（24 张表） | L2/L6 | run_s5_b1_one 分批：B1_BATCH_CHARS=50000 / B1_BATCH_TABLES=8，合并多次 plan（不截断） | gbt-5231 化学成分：3 次调用、24 张表、2727 条、validation 空 |
| 2026-12-13 | B1 输出 8192 截断（宽表多） | L2/L6 | 分批增加列数维度 B1_BATCH_COLS=40 | gbt-3620 化学成分：6 组、7 张表、1126 条、validation 空 |
| 2026-12-13 | SEL_042/020 多类别无记录 | 内容层 | 全链重跑 S4→B1→S6→B2（15 类） | 均为 5–6 页技术协议，S4 无 data 表；探伤各 1 条条款，属内容少 |
| 2026-12-13 | 冲击温度跨类别 / 类别串表 | L3/L2 | rules `temperature_scope`+`required_column_keywords`，B1 列/表过滤（温度扫描到数据行前） | GBT713.7 夏比 42→28，-196°C 消失；NPS 低温冲击 0（RT 表被剔除） |
| 2026-12-13 | 弯曲表列映射错 | L2/L3 | plan_fields R43 + bending_hint/enforce_bending + 弯曲 `no_temperature_attrs` | GBT713.7 弯曲 7 条：牌号 / 180° / D=2a，无温度 |
| 2026-12-13 | 指针/文本值成记录 | L2/L6 | S6 `PTR_RE` 跳过指针文本 | NPS 夹杂“按第4章”消失；2502368 夏比仅 1 条 |
| 2026-12-13 | 状态表无区分 | L2 | plan_fields R44 + state_column_conditions | 2502368 布氏：状态=A |
| 2026-12-13 | 文本值被加算子 | L6 | 仅数值型才加 ≤/≥ | “提供数据”不再变“≥提供数据” |
| 2026-12-13 | 项目名脏（逗号/单位/LaTeX） | L2/L6 | clean_item_name + clean_name | SEL_029 室温拉伸名称干净 |
| 2026-12-13 | 无证据类别无 gap | L2 | B1 无 S4 证据时补 gap | SEL_029 晶间腐蚀 gaps 非空 |
| 2026-12-13 | 英文化学算子（not_more_than0.005） | L6 | S6 算子词表：not_more_than/not_less_than/at_most/at_least→≤/≥ | yst-656 化学成分 112 条不再出现 not_more_than |
| 2026-12-13 | 化学单值为上限值 | L3/L6 | **已撤销写死规则**：仅当表注/补充条款明确“单个值…上限/下限”才设 default_operator；无表注则原值 + gap | xx454 表注未进入 OCR，保持 0.12 + gap，不再猜测 ≤ |
| 2026-12-13 | S4 未附取样表 | L1/L2 | S4 自动把“检验项目/取样”表挂为 supplement（标题或表头判定） | xx454 表4 进入低倍/显微组织证据 |
| 2026-12-13 | 条款记录缺取样字段 | L6 | B2 R33：clause_records 也按 support_tables 填取样位置/数量/方向 | xx454 低倍/显微组织 取样位置、数量已填 |
| 2026-12-13 | B1 漏规划 S4 data 表 | L2 | 未规划表写入 gaps（table_id/reason） | 2502368 布氏漏表可见 gap |
| 2026-12-13 | 弯曲表只能靠写死词 | L2/L3 | 删除按“弯曲/180°”词的强改写；改为结构判定：列头含 °/LaTeX circ 且值形如 D=..a/合格 → 牌号行轴+角度列值；仅弯曲类别生效 | GBT713.7 弯曲 6 条（牌号/180°/D=2a），脚注行不产记录 |
| 2026-12-13 | 冲击写法差异导致删表 | L3 | 冲击候选词扩为 冲击/KU/KV/AK/冲击韧性/U型/V型/吸收能量；无匹配列时写 gap 而非静默删表 | NPS 低温冲击 0 条 + gap“未识别到低温冲击列” |
| 2026-12-13 | 表注未参与结构 | L1/L2 | 表注只作 table_note 元数据，不进入 grid_text/rows/header_paths；仅用于 default_operator | 约束已落实（xx454 表注缺失，保持 gap） |
| 2026-12-13 | 多级表头漏检（≤130mm 子表头） | L1 | `_guess_header_rows`：重复首列 + 下一行是性能名 → 子表头；首行即数据（无表头续表）→ hn=0 | paike_05 表5-1 hn=3，表5-3 hn=0 |
| 2026-12-13 | 矩阵列属性缺失（牌号/温度/厚度/分析） | L2 | `matrix_column_attrs`：从 header_path 层级派生 grade/temperature/thickness/analysis；S6 支持 thickness→尺寸厚度、analysis→取样说明 | paike_05 化学成分 304/304H+熔炼/成品；拉伸 厚度/T 正确 |
| 2026-12-13 | 条件列与值列重叠/条件列是数值列 | L2 | `drop_condition_overlap` + `drop_value_like_conditions` | paike_05 室温/高温拉伸 厚度不再取到 ≥205 |
| 2026-12-13 | 续表无表头导致列属性丢失 | L2 | `inherit_continuation_attrs`：同宽度前一表继承列属性；`fix_data_rows` 数据行不落在表头区 | 表5-3 继承 室温/厚度 |
| 2026-12-13 | 重复 block | L2 | `dedupe_blocks` | 室温拉伸重复 block 去除 |
| 2026-12-13 | 项目名带 (MPa)/MPa 后缀 | L6 | clean_name 去 `(MPa)`/`（MPa）` | “规定塑性延伸强度Rp0.2(MPa)” → 去后缀 |
| 2026-12-13 | 方法词表为空 | L5 | 词表基座迁入 v30：`s3_categories/paike_vocab.json`；v30_config 与 vocab_service 以其为真源 | 方法词表 541 条、项目 594 条 |
| 2026-12-13 | 表题有牌号、表内无牌号列 | L2/L6 | `caption_grade`：表题提取 304/304H；无牌号列时 block.default_grade → 材料牌号 | paike_05 拉伸 材料牌号=304/304H |
| 2026-12-13 | 新上传文档审核页无 OCR | L1/L6 | 服务 `/tasks/{tid}/ocr-review` 由 doc.structured.json 生成；网关/编排在无 MinIO payload 时回退该接口 | 新上传 run 可显示 MD+坐标；100 份回填仍走已上传 payload |
| 2026-12-13 | 表题无牌号列的文档缺牌号 | L6/B2 | B2 R34：材料牌号仅补空，优先级 表题 > 条款 > 支持表；不覆盖、不臆造，缺失写 gap | SEL_029 室温拉伸补 F304；paike_05 保持 304/304H 不被覆盖 |
| 2026-12-13 | HT 词表接入 | L4/L3 | 从 HT 对照表清理出 34 类/191 项/792 方法；`V30_VOCAB_PROFILE=ht` 切换词表；新增类别复用/补齐特殊要求 overlay | GBT713.7 HT 跑通：室温 173、夏比 28、布氏 74、洛氏 72、维氏 63 条 |
