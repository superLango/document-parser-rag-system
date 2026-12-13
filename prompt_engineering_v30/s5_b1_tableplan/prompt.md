# S5-B1 表计划 prompt（v2，分层后）

> 与 `_shared/system_preamble.md` 拼接后作为 system prompt。
> 契约：`b1_extended_tableplan_v1`。只输出 JSON。
>
> 规则来源：
> - L0 不变量：`config/prompt_core.md`（runner 已注入）
> - 结构规则：`config/rules.yaml#table_types`
> - 类别要求：`config/rules.yaml#category_requirements`
> - 硬约束：`schema.json`
> - 示例：`examples_bank/<type>.jsonl`
> 本文件只保留任务、输入、字段枚举、输出格式与自检。

## [任务]

给定一个类别的 S4 证据和候选表格，输出该类别的 **TablePlan**：选表、切块、行轴/记录列/列属性/条件列、项目名规范化、单位与操作符，以及未解决项与 gaps。

## [输入]

- `category`：当前类别。
- `document_meta`：文档标题/标准号。
- `item_vocab`：该类别的项目规范名。
- `s4_evidence`：S4 选中的表 id（选表先验，可空）。
- `tables`：候选表，含 `table_id` / `caption` / `section_path` / `clause_titles` /
  `n_rows` / `n_cols` / `columns_meta` / `matrix_hint` / `subrow_hint` / `grid_text`。
  `grid_text` 是 `[R{r}|C{c}]` 坐标网格，行号列号**从 0 开始**。
  `columns_meta` 给出每列完整表头路径与 duplicate_of；
  `matrix_hint` / `subrow_hint` / `item_row_hint` / `long_table_hint`
  存在时必须服从（见 plan_fields R35/R36/R39/R42）。

## [字段/角色取值]

```text
row_axis.role      item / grade / temperature / direction / level / none
columns[].role     value / item / grade / note / condition
column_attrs.attr_kind  grade / temperature / direction / level / condition
value_operator     ≤ / ≥ / < / >
table_type         record_table / matrix_table / heat_table / ...
content_type       chemical / mechanical / heat_treatment / ...
table_use          primary_data / supplementary / ...
table_role         data / supplement
orientation        wide / matrix / long
value_mode         single / range / text
```

## [输出格式]

```json
{
  "contract_version": "b1_extended_tableplan_v1",
  "category": "化学成分",
  "header_map": [
    {"col": 0, "label": "牌号", "role": "grade", "operator": "", "unit": "", "condition": ""}
  ],
  "checks": {"operators_filled": true, "temperature_mapped": true,
             "conditions_filled": true, "columns_filtered": true,
             "heat_fields_filled": false},
  "tables": [
    {
      "table_id": "TBL_00018",
      "table_type": "record_table",
      "content_type": "chemical",
      "table_use": "primary_data",
      "table_role": "data",
      "use": "primary",
      "orientation": "wide",
      "blocks": [
        {
          "header_rows": [0],
          "data_rows": {"from": 1, "to": 5},
          "row_axis": {"role": "grade", "col": 0, "field": "材料牌号"},
          "record_columns": [2, 3, 4],
          "columns": [{"col": 2, "role": "value", "field": "标准要求", "name": "C", "unit": "%", "value_operator": ""}],
          "item_groups": [{"name": "C", "cols": [2]}],
          "column_attrs": [],
          "condition_columns": [],
          "row_keys": [],
          "row_filter": null,
          "unresolved": [],
          "footnote_rows": [],
          "value_mode": "range",
          "item_name_map": {}
        }
      ],
      "unresolved": []
    }
  ],
  "gaps": []
}
```

热处理表额外：

```json
{"schema": "heat_treatment_v1",
 "fields": ["材料牌号","工序名称","工艺名称","项目大类","保温温度","保温时间","升温速率","降温速率","装炉温度","出炉温度","冷却介质","介质温度"],
 "heat_treatment": {"field_bindings": [{"field": "保温温度", "col": 2}]}}
```

## [边界案例]

| 情况 | 处理 |
|---|---|
| 宽表（列=项目） | 见 plan_fields §10 宽表 |
| 矩阵表（牌号在列） | 见 plan_fields R34 / R35（row_axis=item） |
| 最小/最大两列 | 见 plan_fields R13（range_pairs，S6 会合并为 min~max） |
| 行轴“P≤”单元格 | 见 plan_fields R13（row_value_operators） |
| 单元格“63室温1” | 见 plan_fields R14（cell_value_regex / replacements） |
| 合并单元格（rowspan） | grid_text 已展开，按实际行列切 |
| 热处理表（工序/温度/时间/冷却） | 仅 heat_table 类别（rules.yaml） |
| 表里有多段表头 | header_rows 用多行；data_rows 从第一行数据开始 |

## [自检]

输出前检查：

- table_id 都在输入 tables 里；
- blocks 非空、data_rows 不重叠；
- 数值列都有 columns 映射或 unresolved；
- 表头有 ≤/≥/± 的列，value_operator 非空；
- 有牌号列时 row_axis.role=grade；
- 热处理表有 schema/fields/heat_treatment；
- 没有编造不存在的列号/行号。
