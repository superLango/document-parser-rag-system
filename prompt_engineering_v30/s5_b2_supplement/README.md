# S5-B2 条款与支持字段补充

> 状态：v2（2026-12-11）｜ 角色：ClauseSupplementAgent
> 一次调用只做两件事：**抽条款验收要求**（`clause_records`）+ **补 unresolved 字段值**（`supplements`）。
> 不负责：表结构、选表、最终记录（B1 / S6 的职责）。

## 1. 职责边界

| 做 | 不做 |
|---|---|
| 从 `clauses` 抽明确验收要求 | 切表 / 列映射（B1） |
| 从 `support_tables` 按行匹配补 6 类字段 | 生成最终记录（S6） |
| 用 `method_clauses` 解析“见X.Y” | 补类别主表已覆盖的字段 |
| 输出 `gaps` 说明缺什么 | 编造标准号/数值/单位 |

## 2. 输入

```json
{
  "category": "室温拉伸",
  "document_meta": {"doc_id","title","standard_no"},
  "clauses": [{"chunk_id","title","text"}],
  "requests": [{"table_id": "TBL_x", "fields": ["试验方法","取样数量","取样位置"]}],
  "method_clauses": [{"chunk_id","title","text"}],
  "support_tables": [{
    "table_id": "TBL_96",
    "columns": [{"col": 2, "role": "sampling_quantity"},
                {"col": 3, "role": "sampling_method"},
                {"col": 4, "role": "method"}],
    "rows": ["[R1|C1]化学成分 [R1|C2]1个/炉 [R1|C3]标准S [R1|C4]见8.2"]
  }],
  "item_vocab": [{"name","aliases","unit"}]
}
```

- `clauses`：与当前类别相关的条款；
- `requests`：B1 声明的待补字段（B2 只补这些）；
- `method_clauses`：方法条款，用于解析“见 8.2 / 按 8.3”；
- `support_tables`：支持表，`columns[].role` 表示列语义；
- `item_vocab`：项目规范名。

## 3. 输出

```json
{
  "clause_records": [{
    "record_id": "CL_SEC_x_1", "chunk_id": "SEC_x",
    "项目名称": "项目A", "标准要求": "≤100", "单位": "MPa",
    "quote": "原文", "record_type": "requirement", "confidence": "high"
  }],
  "supplements": [{
    "table_id": "TBL_x",
    "fields": {"试验方法": "标准号", "取样数量": "1个/炉", "取样位置": "部位",
               "取样方向": "纵向", "取样说明": "熔炼分析", "试验温度": "室温"},
    "source": {"chunk_id": "TBL_96", "row": 1, "col": 4, "quote": "原文"},
    "confidence": "high"
  }],
  "gaps": [{"field": "取样方向", "reason": "支持表无方向列"}]
}
```

## 4. 规则

### 4.1 clause_records

```text
R1  只抽明确验收要求：项目名 + 明确值（≤/≥/范围/数值）
R2  “见X条 / 按标准X执行”不是验收值，不生成
R3  quote 为条款原文子串，≤120 字
R4  项目名称优先 item_vocab 规范名
R5  “当…时 / 需方要求时 / 若…” → record_type=conditional
R6  无明确验收值 → 不生成
```

### 4.2 supplements

```text
R7  行匹配：role=item 列 → 匹配请求项目/类别 → 只读匹配行
R8  列语义（严格）：
      method → 试验方法
      sampling_quantity → 取样数量
      sampling_position → 取样位置
      sampling_method → 取样位置/取样方法（不是试验方法）
      sampling_direction → 取样方向
      sampling_note → 取样说明
      temperature → 试验温度
R9  “见8.2 / 按8.3”：去 method_clauses 找具体标准号；找不到 → gap
R10 字段格式：试验方法只留标准号；数量只留数量；位置只留部位；
    方向只留方向；说明只留短说明；温度只留温度
R11 每个 supplement 带 source{chunk_id,row,col,quote}
R12 找不到 → gaps；不编造、不跨行、不跨类别
R13 材料牌号：B1 表里没有牌号列/未给出时，从 common.grades 或支持表/条款补；值 ∈ common.grades
R14 试验温度：一般由 B1 表格 temperature 列给出，B2 不重复补；只有来自条款时才由 B2 补
```

## 5. 与 B1 / S6 的边界

```text
B1：选表、切块、行轴/记录列（结构），并输出 requests
B2：补 requests 的 6 类支持字段 + 抽条款验收要求
S6：按 B1 计划抽记录，B2 的 supplement 以列值形式并入记录
```

## 6. 评测口径

| 指标 | 定义 | 门槛 |
|---|---|---|
| clause_record 准确率 | 项目名/标准要求/类型正确 | ≥0.95 |
| supplement 准确率 | 字段值正确、行匹配正确 | ≥0.95 |
| 来源合法率 | quote 原文、value 来自 source | 100% |
| 补错率 | 跨行/跨类别/编造 | 0 |
| gap 召回 | 该补未补是否进 gaps | ≥95% |

## 7. 产物

| 文件 | 说明 |
|---|---|
| `README.md` | 本规格 |
| `prompt.md` | v2 提示词（角色/输入/阶段规则/输出/边界/自检/禁止） |
| `schema.json` | `{clause_records, supplements, gaps}` 严格 schema |
| `examples.jsonl` | few-shot（≥2：条款抽取 / 支持表补充） |
| `eval.md` | 评测口径（待同步 v2） |

## 8. 版本

- v0：骨架；
- v1：误把 B2 写成 common.json 补充（已废弃）；
- **v2：按正式 Route B 的 ClauseSupplementAgent 重写**（clause_records + supplements + gaps）。
