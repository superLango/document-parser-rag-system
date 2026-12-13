# S6 阶段总结（记录执行）

> 版本：v1 ｜ 日期：2026-12-11
> 实现：`scripts/run_s6_min.py`（最小执行器）；合并：`scripts/run_full_pipeline_concurrent.py`
> 状态：draft（0Cr13 / 138 验证通过）

---

## 1. 职责

**S6 = 确定性执行器**：按 B1 TablePlan 从 `table_ir` 抽记录，并把 B2 的 supplements 合并进记录，输出 12 字段结果。

```text
输入: B1 plan（tables/blocks/columns/item_groups/condition_columns/heat_treatment）
      + structure_chunks.json（table_ir）
      + B2 supplements / clause_records / heat_records
输出: records[]（材料牌号/项目名称/标准要求/单位/试验方法/试验温度/
                  取样数量/取样位置/取样方向/取样说明/尺寸厚度/试样状态）
```

**不做：** 选表、切块、列语义判断（B1 的职责）；不调模型（0 次调用）。

## 2. 能力

| 能力 | 说明 |
|---|---|
| `item_groups` 展开 | wide 表：每个 item 一行记录 |
| `matrix` 模式 | `row_axis=item` + `record_columns`，无 item_groups |
| `value_operator` | 优先 item_groups；否则读 `columns[].value_operator`；`>=`→`≥` |
| `condition_columns` | 条件值取数据行对应列（温度/时间/冷却/应力） |
| `heat field_bindings` | row_key / column_attr / record_columns 三类绑定 |
| `cell_value_replacements` | 支持 dict/list 两种格式 |
| `column_attrs` | grade/temperature/direction/level → 记录字段 |
| 项目名 | 优先 item_groups 名称，避免用行标签（“含量”） |
| sanity | 记录数 vs（行×项目），偏差 >2 倍判 false |
| 材料牌号 | 合并 B2 supplements（common 兜底） |

## 3. 关键实现点

```python
# 操作符
op = item.value_operator or columns[col].value_operator
op = op.replace(">=", "≥").replace("<=", "≤")
标准要求 = op + 单元格值（已有 ≤/≥/范围时不重复加）

# 条件列
for cd in condition_columns:
    rec[cd.name] = cell(row, cd.col)

# 项目名
rec["项目名称"] = item.name（不是 row_axis 的值）

# 矩阵模式
row_axis.role == "item" 且无 item_groups → 每行 × record_columns
```

## 4. 验证结果

### 0Cr13（29 条）

| 类别 | 条数 | 说明 |
|---|---:|---|
| 化学成分 | 10 | ≤0.05 等（B2 补 GB/T 223） |
| 室温拉伸 | 18 | ≥1515 等，6 状态 × 3 项 |
| 布氏硬度 | 1 | clause_record ≤363 HB |

### 138 Ti60（50 条）

| 类别 | 条数 |
|---|---:|
| 化学成分 | 15 |
| 热处理制度 | 2（固溶/时效 heat_records） |
| 室温拉伸 | 4 |
| 室温缺口拉伸 | 1（缺强比） |
| 高温拉伸 | 4 |
| 夏比冲击 | 1 |
| 布氏硬度 | 1（unit=HBW） |
| 断裂韧性 | 1 |
| 热稳定 | 4（温度600/时间100/空冷） |
| 高温光滑持久 | 3 |
| 蠕变 | 3（位置 D/4、方向 弦向） |
| 低倍 | 2 |
| 高倍组织 | 1 |
| 显微组织 | 1 |
| 相变点 | 1 |
| 探伤 | 4（2 直径 × 缺陷/噪声） |

操作符、条件列、材料牌号、单位均正确进入记录。

## 5. 问题记录

| # | 问题 | 修复 |
|---|---|---|
| P1 | 项目名取成行标签“含量” | 优先 item_groups 名称 |
| P2 | `columns[].value_operator` 被忽略 | S6 读取 columns 操作符 |
| P3 | 操作符输出 ASCII `>=` | 归一为 `≥/≤` |
| P4 | 条件列未进记录 | 读 `condition_columns` 写入 |
| P5 | heat_records 被每个类别重复合并 | 合并时只对“热处理制度”追加 |
| P6 | `cell_value_replacements` 为 dict 时崩溃 | 兼容 dict/list |
| P7 | matrix 表无 item_groups 时 0 条 | 增加 matrix 分支 |
| P8 | 记录数异常（576/324）无法发现 | 增加 sanity 检查 |

## 6. 已知缺口

```text
- 热处理子字段未拆数值（保温温度含“相变点以下10~80°C”整段，未拆 min/max）
- 探伤“100%”落在取样说明，应归取样位置/范围
- 取样说明偏长（整段方法描述）
- 合并结果中 heat_records 的 保温时间/冷却介质 未进入 12 字段表（仍在 heat_records JSON 中）
```

## 7. 运行

```bash
# 单类别执行
python scripts/run_s6_min.py --doc <doc> --index <index> --category 化学成分 \
  --plan <b1.json> --out <s6.json>

# 全流程（含合并）
python scripts/run_full_pipeline_concurrent.py --doc <doc> --index <index> \
  --out <out> --workers 6
```

## 8. 结论

1. S6 已能消费 B1 的新字段（value_operator / condition_columns / heat field_bindings）；
2. 0Cr13（29 条）与 138（50 条）均验证通过，操作符/温度/条件/单位/材料牌号正确；
3. S6 是纯确定性执行，不增加模型调用；
4. 待收口：热处理数值拆分、探伤 100%、取样说明限长。
