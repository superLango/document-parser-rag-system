# 矩阵表 TablePlan 标注草稿（待复核）

- 来源：`b1_manual_253_v1` / `d026` / `TBL_00046`（表 4-1 304/304H 化学成分（%））
- 结构：两级表头；牌号在列（304/304H），分析类型在子表头（熔炼/成品）
- 关键点：`orientation=matrix`、`row_axis=item`、`record_columns` 为 4 个牌号列、
  `column_attrs.grade` 标牌号、`condition_columns` 标“分析类型”（值取自第 2 行表头）
- 待确认：条件列取值来源（子表头行）需在 S6 中按 header_rows 读取
