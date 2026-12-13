# S3 评测口径

> 状态：骨架。

## 数据集

- 来源：`V2/data/b1_183_s4/<doc>/categories/*.json` 的类别集合（作为 gold），只取类别名。
- 规模：183 份文档 / 52 个类别。

## 指标

| 指标 | 定义 | 门槛 |
|---|---|---|
| 类别 recall | gold 类别被识别比例 | ≥0.98 |
| 类别 precision | 输出中正确类别比例 | ≥0.95 |
| unknown 命中 | 词表外但文档有的类别进入 unknown | ≥0.90 |
| 幻觉类别 | 输出中不存在于文档的类别 | =0 |
| 平均输出 token | — | 记录 |

## 流程

1. 渲染文档（`scripts/render_doc.py`）。
2. 调模型（`scripts/call_model.py`，temp=0，guided decoding）。
3. `validators/validate.py --stage s3`。
4. 汇总指标，失败样例落盘到 `eval/failures/s3/`。

## 失败处理

- schema 失败 → 修复一次。
- recall 不达标 → 补词表/规则/示例，不调 temperature。
