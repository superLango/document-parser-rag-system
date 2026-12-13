# 决策程序（按顺序执行，不要跳步）

1. **读表头**：输出 `header_map`（见 header_map 规则），合并表头展开到每一列。
2. **按类别过滤列**：只保留本类别需要的列；不属于本类别的列（如缺口类别里的 Rm）不得进 `record_columns`/`item_groups`。
3. **按行拆 block**：表里有“试样温度/条件”多行时，每个条件行一个 block，`column_attrs` 写 temperature。
4. **写列**：`columns[].operator`/`unit` 从 `header_map` 继承；数值必须带操作符（950 → ≥950）；
   **表头有操作符时 `columns[].value_operator` 禁止为 null/空**，必须等于 header_map 同 col 的 operator；
   `item_groups[].cols` 一对一。
5. **写条件**：热暴露条件/应力/时间/冷却 → `condition_columns`（含 col 与 name）。
6. **热处理类**：`schema=heat_treatment_v1` + 12 字段 + `field_bindings`。
7. **自检**：填 `checks` 布尔；任一为 false 时先修正再输出。

```json
"checks": {
  "operators_filled": true,
  "temperature_mapped": true,
  "conditions_filled": true,
  "columns_filtered": true,
  "heat_fields_filled": true
}
```
