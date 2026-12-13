# S5-B1 评测口径

> 状态：骨架。

## 数据集

- 输入：S4 category JSON + `structure_chunks.json`
- Gold：B1 人工标注的计划（`V2/data/b1_183_s4` 对应的 B1 计划，或 80 份 v1.1 标注）

## 指标

| 指标 | 定义 | 门槛 |
|---|---|---|
| 表召回 | gold 表被计划覆盖比例 | ≥0.95 |
| 列映射准确率 | 字段→列 正确比例 | ≥0.90 |
| block 覆盖率 | 数据行被 block 覆盖比例 | ≥0.98 |
| shared_supplements 召回 | 需要补充的字段被声明比例 | ≥0.95 |
| shared_supplements 精确 | 声明中真实需要的比例 | ≥0.90 |
| unresolved 一致性 | 与 gold gaps 一致 | 记录 |

## 分层

- 简单表 / 合并单元格 / 续表 / 跨页表
- 热处理制度（多工序）单独统计

## 失败处理

- table_id 不在 evidence → 修复一次。
- 列映射错 → 补 few-shot（真实表头样例）。
- 过度声明 shared_supplements → 加“仅当类别内表无该字段”的约束。
