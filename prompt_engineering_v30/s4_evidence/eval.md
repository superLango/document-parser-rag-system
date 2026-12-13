# S4 评测口径

> 状态：骨架。

## 数据集

- 输入：`V2/data/b1_183_index/<doc>/structure_chunks.json`
- Gold：`V2/data/b1_183_s4/<doc>/categories/<类别>.json`
- 规模：183 份 / 1,483 类别（可用 1,444 条 ≤64K 子集）

## 指标

| 指标 | 定义 | 门槛 |
|---|---|---|
| evidence recall | gold 证据块被选中比例 | ≥0.95 |
| evidence precision | 选中块中 gold 比例 | 记录 |
| quote 合法率 | quote 能在 chunk 原文找到 | 100% |
| 字段准确率 | 12 字段逐字段 P/R/F1 | ≥0.90 |
| cross_standard 精确率 | 输出中正确委托比例 | ≥0.95 |
| 幻觉值 | 输出值不在原文 | =0 |
| 输出 token | p50 / p95 | 记录 |

## 分层

- 按类别（热处理制度 / 化学成分 / 力学性能 / 其他）
- 按证据位置（文档前 1/3 / 中 1/3 / 后 1/3）
- 按文档长度（<8K / 8–32K / >32K）

## 流程

1. `scripts/render_doc.py` 渲染（prefix cache 一致）。
2. 每个类别一次调用（同一文档前缀复用）。
3. `validators/validate.py --stage s4`。
4. 失败样例落 `eval/failures/s4/`，按错误类型聚类。

## 失败处理

- quote 不合法 → 修复一次；仍失败 → 该条进 not_found，记录原因。
- recall 不达标 → 先查是否“证据在上下文中但没选”（位置问题）还是“根本没看到”（上下文/渲染问题）。
