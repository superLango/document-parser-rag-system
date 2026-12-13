# S5-B1 阶段总结（表计划 TablePlan）

> 版本：v1.2 ｜ 日期：2026-12-11 ｜ 模型：Qwen4-35B-A3B-FP8（非思考，128K）
> 目录：`prompt_engineering_v30/s5_b1_tableplan/`
> 契约：`b1_extended_tableplan_v1`（与 `V2/data/b1_manual_v1_5` 标注一致）
> 状态：draft（5 个复杂表回归通过，未做全量）

---

## 1. 阶段定位与边界

**B1 做什么：** 把 S4 的类别证据落成**表计划**——选表、切块、行轴/记录列/列属性/条件列、项目名规范化、单位与操作符，并声明未解决项。

**B1 不做什么：** 不补公共证据（S5-B2）、不生成最终记录（S6）。

**输入：**

```json
{
  "category": "化学成分",
  "document_meta": {"doc_id","title","standard_no"},
  "item_vocab": [{"name","aliases","unit"}],
  "s4_evidence": ["TBL_00044"],
  "tables": [{"table_id","caption","section_path","clause_titles","grid_text"}]
}
```

`grid_text` 为 `[R{r}|C{c}]` 坐标网格（`V2/impl/pipeline/table_render.py` 渲染），**整表不截断**。

**输出：**

```json
{
  "contract_version": "b1_extended_tableplan_v1",
  "category": "化学成分",
  "tables": [{"table_id","table_type","content_type","table_use","table_role",
              "use","orientation","blocks":[],"unresolved":[]}],
  "gaps": []
}
```

block 字段：

```text
header_rows / data_rows / row_axis / record_columns / columns / item_groups
column_attrs / condition_columns / row_keys / row_filter / unresolved
footnote_rows / value_mode / item_name_map
可选: range_pairs / row_value_operators / cell_value_regex / cell_value_replacements
```

---

## 2. 产物清单

| 文件 | 作用 |
|---|---|
| `s5_b1_tableplan/README.md` | 规格：契约字段、R1–R30、校验、运行 |
| `s5_b1_tableplan/prompt.md` | prompt 正文（选表/切块/矩阵/并列子表/条件列/项目名） |
| `s5_b1_tableplan/schema.json` | 契约 schema（`condition_columns` 为 required） |
| `s5_b1_tableplan/examples.jsonl` | 6 条 few-shot，按格式标注 |
| `s5_b1_tableplan/examples_matrix.json` | 矩阵表标注草稿（d026） |
| `s5_b1_tableplan/MATRIX_ANNOTATION_DRAFT.md` | 矩阵标注说明 |
| `scripts/build_s5_b1_examples.py` | 从 v1.5 标注生成 few-shot |
| `scripts/build_matrix_example.py` | 矩阵表示例（d026 TBL_00046） |
| `scripts/build_sbs_example.py` | 并列子表示例（426 TBL_00044） |
| `scripts/build_examples_by_format.py` | few-shot 格式标注 + d067 宽表示例 |
| `scripts/run_s5_b1_one.py` | 单 (文档, 类别) 运行器 |
| `scripts/run_s6_min.py` | 最小 S6 执行器（matrix / condition / heat / sanity） |
| `scripts/run_b1_s6_5cases.py` | 5 个复杂表回归脚本 |

---

## 3. Prompt 设计要点

### 3.1 规则（R1–R30 摘要）

```text
R1  只用输入 tables；table_id 必须存在
R2  一张表一个 table 对象
R3  优先 s4_evidence；S4 没给表时按 caption/表头命中选
R4  跨类别表不要选进本类别
R5  header_rows / R6 data_rows 含端点、blocks 不重叠
R7  row_axis 指明行轴列与字段
R8  record_columns 非空
R9  宽表：row_axis=grade + item_groups
R10 转置表：orientation=matrix
R11 牌号/温度/方向/级别 → column_attrs
R12 12 字段装不下 → condition_columns
R13 最小/最大拆列 → range_pairs；行轴 ≤/≥ → row_value_operators
R14 单元格残留 → cell_value_regex / cell_value_replacements
R15 热处理表 → schema=heat_treatment_v1 + field_bindings
R16 不确定写 unresolved/gaps
R17 检验项目汇总表不作数据表（不输出 inspection_table）
R18 无牌号列、单行元素表用 wide + item_groups；牌号在列头才用 matrix
R19 只有热处理制度类别才输出 heat 字段
R20 宽表无行轴 → row_axis.role="none"
R21 record_columns 只取本类别列
R22 单元格清洗规则显式写进 plan
R23 item_groups 名称优先用 item_vocab，并写 item_name_map
R24 矩阵表判定：牌号在列头 → orientation=matrix，禁止每列写 item_groups
R25 item_groups[].cols 一对一
R26 空 item_groups 且非热处理 → 必须写 unresolved
R27 并列子表：表头重复“元素/项目”+ 相同子列 → 按列分组拆多个 block
R28 表头含“熔炼分析/成品分析” → 必须自己输出 condition_columns
R29 一次调用内看完整表格判格式，只参考同格式示例，不输出格式判断
R30 Fe/余量/Bal 列也必须作为项目输出，值保留原文
```

### 3.2 few-shot（6 条，按格式分类）

| 格式 | 来源 | 教什么 |
|---|---|---|
| `side_by_side` | 426 : TBL_00044 | 左右并列两个“元素+熔炼+成品”子表 → 2 block + condition_columns |
| `wide` | d001 : 化学成分 | 多列宽表 + 多行 |
| `heat` | d001 : 热处理制度 | heat_treatment_v1 + field_bindings |
| `record` | d001 : 室温拉伸 | 普通记录表 |
| `matrix` | d026 : TBL_00046 | 牌号在列（304/304H）+ 分析类型 condition |
| `wide` | d067 : TBL_00017 | 上下堆叠 4 个子表、27 元素（含 Fe 余量） |

**示例选择策略（v1.2）：** 不再做单独的格式分类调用，改为**一次 B1 调用**传入完整表格 + 全部 6 条示例（每条标格式），由模型按 R29 自己判断参考哪条。避免“分类调用看不到全表”的问题。

---

## 4. 工程链路

```text
加载结构块 → table_render 生成完整 grid_text
→ S4 evidence 过滤候选表
→ prompt + 6 条 few-shot + schema（condition_columns required）
→ structured_outputs 调用
→ clean / sanitize（丢 inspection、剥离非 heat schema）
→ normalize_plan（项目名归一）
→ normalize_columns_to_items（columns[].name → item_groups）
→ fix_side_by_side（仅重复/重叠时按列分组拆 block）
→ dedupe_tables / dedupe_blocks
→ add_analysis_conditions（兜底）
→ check（EMPTY_ITEM_GROUPS / DUPLICATE_ITEM / ITEM_COLS_OVERLAP 等）
→ 失败一次 repair → 保存
```

S6（最小执行器）支持：

```text
item_groups 展开（wide）
matrix 模式（row_axis=item + record_columns）
condition_columns 条件值（取表头行）
heat field_bindings（row_key / column_attr / record_columns）
cell_value_replacements（dict / list 兼容）
sanity：记录数 vs 行×项目（偏差 >2 倍判 false）
```

---

## 5. 回归结果（5 个复杂表）

从 `b1_manual_253_v1`（253 份标注、1,144 个标注表）按复杂度选出 5 个（均化学成分）：

| # | 文档 | 表 | 结构 | blocks | S6 记录 | 校验 |
|---|---|---|---|---:|---:|---|
| 1 | 426_F4PS101…18MND5 | TBL_00044 | 左右并列 2 子表 | 2 | **48** | 0 |
| 2 | 373-F4PS104H28BA0 | TBL_00047 | 左右并列 | 2 | **36** | 0 |
| 3 | 2410041--采购规程 | TBL_00040 | 左右并列 | 2 | **36** | 0 |
| 4 | d067 | TBL_00017 | 上下堆叠 4 子表 / 27 元素 | 4 | **27** | 0 |
| 5 | PKZZDG-2410041-01 | TBL_00031 | 3 列记录表（元素/熔炼/成品） | 1 | **37** | 0 |

结果示例（426）：

| 项目名称 | 标准要求 | 分析类型 |
|---|---|---|
| 碳C | ≤0.20 | 熔炼分析 |
| 碳C | ≤0.22 | 成品分析 |
| 锰Mn | 1.15~1.60 | 熔炼分析 |

结果示例（d067，含 Fe）：

| 项目名称 | 标准要求 |
|---|---|
| C | 0.015-0.060 |
| Ti | 0.75-1.15 |
| **Fe** | **余量** |
| P | ≤0.015 |

---

## 6. 问题记录（现象 → 根因 → 修复）

### P1 检验项目表被当作数据表

- 现象：化学成分类别把“检验项目表”（14 行项目清单）当数据表，抽出 14 条假记录。
- 修复：R17 + runner `sanitize` 丢弃 `inspection_table`。

### P2 宽表 row_axis 误标 item

- 现象：元素作列的宽表被标 `row_axis.role=item`，S6 用行标签“含量%”当项目名。
- 修复：R20 + `sanitize` 把 `role=item` 且有 item_groups 的块改为 `none`。

### P3 record_columns 超出类别

- 现象：室温拉伸把 Aku/K1C/HRC 列也列进 record_columns。
- 修复：R21（只取本类别列）。

### P4 单元格 LaTeX / HTML 残留

- 现象：`\leqslant0.05`、`<eq>δ</eq>5%` 直接进入记录/quote。
- 修复：R22（plan 写 cell_value_replacements）+ S6 `clean_val` 去 LaTeX；S4 侧已有 clean_pred。

### P5 非热处理类别误带 heat schema

- 现象：室温拉伸的力学表被标 `heat_treatment_v1`。
- 修复：R19 + `sanitize` 剥离非热处理类别的 schema/fields/heat_treatment。

### P6 并列子表未拆（426/373/2410041）

- 现象：表头 `元素|熔炼|成品|元素|熔炼|成品`，模型把 6 列都当 item，576 条、列重叠。
- 修复：R27 + `fix_side_by_side`（仅在重复 item/列重叠时触发）+ 426 few-shot。

### P7 分析类型未表达（condition_columns）

- 现象：PKZZDG 每个元素两条记录（熔炼/成品）无法区分。
- 修复：R28 + schema `condition_columns` required + runner 兜底 `add_analysis_conditions`。
- 关键发现：字段可选时模型直接省略；改为 required 后才稳定输出。

### P8 矩阵表（d026）

- 现象：牌号在列（304/304H）、分析类型在子表头，模型按 wide 处理会重复项目名。
- 修复：matrix few-shot（d026）+ S6 matrix 模式 + condition_columns 取值。

### P9 Fe/余量 漏项（d067 26/27）

- 现象：模型跳过 Fe（值为“余量”），且改用 `columns[].name` 表达项目。
- 修复：R30（基体元素必须输出）+ `normalize_columns_to_items`（columns → item_groups）。

### P10 模型重复输出同一张表

- 现象：d067 出现 `plan.tables` 里 TBL_00044 两次，记录翻倍（96）。
- 修复：`dedupe_tables` 按 table_id 去重。

### P11 S6 项目名取错

- 现象：d067 记录项目名全是“含量”（行标签），不是元素名。
- 修复：S6 优先取 item_groups 名称。

### P12 示例格式与表格不匹配

- 现象：示例顺序变化导致 d067 回归（1 block/156 条）。
- 修复：few-shot 按格式标注；R29 一次调用内模型自判格式并参考对应示例。

### P13 两次调用分类的方案被否决

- 现象：单独分类调用只看“标题+前 16 行”，无法保证看清全表。
- 决策：**不做两次调用**；B1 主调用直接传完整 grid_text，模型自己判格式。

---

## 7. 已知缺口

| 缺口 | 说明 |
|---|---|
| 全量回归 | 仅 5 个复杂表，未跑 253 份 |
| 热处理字段拆分 | 温度/时间/介质同格时 S6 未拆分子值 |
| OCR 区间 | `12.2513.25` 等由解析层处理，B1/S6 不做启发式 |
| schema required 副作用 | `condition_columns` 必填后，其他表可能输出空数组（当前无害） |
| 检验项目表 | 只做丢弃，未利用其“取样数量/部位”信息 |

---

## 8. 运行方式

```bash
# 生成 few-shot（含格式标注）
python scripts/build_s5_b1_examples.py
python scripts/build_matrix_example.py
python scripts/build_sbs_example.py
python scripts/build_examples_by_format.py

# 单 (文档, 类别)
python scripts/run_s5_b1_one.py --doc <doc>/input --category 化学成分 \
  --index V2/data/b1_manual_253_v1/docs \
  --s4 <s4_hint>.json \
  --base-url http://127.0.0.1:9989/v1 --model Qwen4-35B-A3B-FP8 \
  --out out/b1.json

# S6 执行
python scripts/run_s6_min.py --doc <doc>/input --category 化学成分 \
  --index V2/data/b1_manual_253_v1/docs --plan out/b1.json --out out/s6.json

# 5 案例回归
python scripts/run_b1_s6_5cases.py
```

---

## 9. 结论

1. B1 已能按契约 `b1_extended_tableplan_v1` 输出表计划，覆盖 wide / matrix / side_by_side / heat / record 五类格式；
2. 5 个复杂表回归全部结构合法（48/36/36/27/37），关键难点（并列子表、矩阵、分析类型、Fe 余量）均已修复；
3. 格式判断改为**模型单次调用内自判**，避免分类调用看不到全表的问题；
4. S6 最小执行器可验证 plan 的可执行性（matrix / condition / heat / sanity）；
5. 当前为 draft，待全量回归与 S5-B2 衔接。
