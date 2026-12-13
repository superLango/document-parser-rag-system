# 表头转写（第一步，强制执行）

在写 blocks 之前，先输出顶层 `header_map`，把表头逐列转写：

```json
"header_map": [
  {"col": 0, "label": "试样温度(°C)", "role": "temperature", "operator": "", "unit": "", "condition": ""},
  {"col": 1, "label": "R_m MPa", "role": "value", "operator": ">=", "unit": "MPa", "condition": ""}
]
```

规则：

- 合并表头（rowspan/colspan）要展开到每一列，每个 col 一行；
- 表头出现“不小于/不少于/不低于/≥/大于等于” → `operator=">="`；
- “不大于/不超过/不高于/≤/小于等于/最大” → `operator="<="`；
- “最小/不低于” → `operator=">="`；没有操作符写 `""`；
- 单位从列头取（MPa、%、HBW、HRC、HV、J、h、°C）；
- 温度列（试样温度/试验温度/温度）→ `role="temperature"`；
- 热暴露条件/时间/冷却/应力 → `role="condition"`，`condition` 写条件名；
- 列头是 HBW/HRC/HV → `unit` 填该词。

blocks 里的 `columns[].operator`/`unit` 必须与 `header_map` 一致，不得留空（表头有值时）。
