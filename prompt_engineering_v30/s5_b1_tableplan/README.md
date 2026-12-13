# S5-B1 表计划（TablePlan）

> 状态：draft v1（2026-12-11）。契约：`b1_extended_tableplan_v1`（v1.5 标注，含 condition_columns / range_pairs / row_value_operators / cell_value_*）。
> **B1 只吃 S4 category 文件（或 S4 输出）+ 表格块，不读 common.json。**

## 职责

把 S4 的类别证据落成**表计划**：

- 选哪些表、每张表怎么切块；
- 行轴/记录列/列属性/条件列；
- 项目名规范化（item_name_map）、单位、值操作符；
- 声明缺什么（`unresolved`、`gaps`）。

不做内容补充（B2）、不生成最终记录（S6）。

## 输入

```json
{
  "category": "化学成分",
  "document_meta": {"doc_id": "...", "title": "...", "standard_no": "..."},
  "item_vocab": [{"name": "C", "aliases": [], "unit": "%"}],
  "s4_evidence": ["TBL_00010"],          // S4 的表格证据（可作为选表先验）
  "tables": [
    {"table_id": "TBL_00010", "caption": "表1 化学成分", "section_path": "3.2",
     "clause_titles": ["3.2 化学成分"], "grid_text": "TABLE TBL_00010 | ...\n[R0|C0]元素 [R0|C1]C ..."}
  ]
}
```

`grid_text` 用 `V2/impl/pipeline/table_render.py` 渲染（`[R{r}|C{c}]` 坐标网格）。

## 输出（顶层）

```json
{
  "contract_version": "b1_extended_tableplan_v1",
  "category": "化学成分",
  "tables": [],
  "gaps": []
}
```

## 表级字段

```text
table_id / table_type / content_type / table_use / table_role / use / orientation
blocks[] / unresolved[]
```

热处理表额外输出：

```text
schema = "heat_treatment_v1"
fields = 12 个热处理字段
heat_treatment = {"field_bindings": [...]}
```

## block 字段

```text
header_rows        表头行号（绝对行）
data_rows          {"from": r, "to": r}（含端点）
row_axis           {"role","col","field"}         行轴：item/grade/...
record_columns     [col...]                        取值列
columns            [{"col","role","field","name","unit"}]
item_groups        [{"name","unit","value_operator",...}]  宽表列即项目
column_attrs       [{"col","attr_kind","attr_value"}]      grade/temperature/direction...
row_keys           行键列
row_filter         行过滤
condition_columns  [{"col","name"}]                影响唯一性的附加条件（v1.1）
unresolved         块级未解决项
footnote_rows      表注行
value_mode         值模式
item_name_map      项目名规范化映射
range_pairs        [{"min_col","max_col","unit_col?","unit?"}]  最小/最大合并（v1.0）
row_value_operators[{"row","operator","col?"}]     行级 ≤/≥（v1.0）
cell_value_regex   "^([0-9]+(?:\\.[0-9]+)?)"       单元格清洗（v1.0）
cell_value_replacements [["到","~"],[",","."]]      单元格文本替换（v1.0）
```

## 规则

```text
R1  只使用输入 tables 里的表；table_id 必须存在
R2  一张表一个 table 对象；blocks 覆盖所有数据行，不重叠
R3  header_rows / data_rows 用绝对行号；data_rows 含端点
R4  row_axis 指明行轴列与字段；record_columns 非空
R5  宽表（列是项目）用 item_groups + row_axis=grade/item；转置表 orientation=matrix
R6  材料牌号/温度/方向/级别等用 column_attrs 表达
R7  最小/最大拆列用 range_pairs；行轴带 ≤/≥ 用 row_value_operators
R8  单元格带温度/表注/单位残留时用 cell_value_regex / cell_value_replacements
R9  12 字段装不下的业务条件用 condition_columns
R10 热处理表必须输出 schema/fields/heat_treatment；字段绑定到列/行
R11 无法确定的写 unresolved/gaps，不猜
R12 只输出 JSON
R17 检验项目汇总表（表头含“检验项目/取样数量/取样部位/要求的章条号/检验方法”）不作数据表，不要输出 inspection_table
R18 无牌号列、只有一行数据的元素列表用 wide + item_groups；牌号在列头才用 matrix
R19 只有热处理制度类别才输出 heat_treatment_v1/fields/field_bindings
R28 表头子列为“熔炼分析/成品分析”时，必须自己输出 condition_columns（name=分析类型），不要留给下游推断
```

## 校验

- `contract_version == b1_extended_tableplan_v1`
- `category` 与输入一致
- `table_id` ∈ 输入 tables
- `blocks` 非空；`header_rows`/`data_rows` 合法、不重叠
- `record_columns` 非空（range_pairs 时填 min_col）
- 热处理表含 schema/fields/heat_treatment

## 运行

```bash
python scripts/run_s5_b1_one.py --doc <doc_id> --category 化学成分 \
  --s4 out/s4/<doc>/化学成分.json \
  --base-url http://127.0.0.1:9989/v1 --model Qwen4-35B-A3B-FP8 \
  --out out/b1/<doc>/化学成分.json
```

## 与下游

```text
S4 → evidence（表 + 条款）
B1 → 表计划（本阶段）
S6 → 按计划抽取记录
B2 → 用 common.json + 公共表补充字段（shared_supplements 由 B1 声明）
```
