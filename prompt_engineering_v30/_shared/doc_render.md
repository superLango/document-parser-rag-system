# 文档渲染规范（prefix cache 关键）

> 状态：骨架。S3 / S4 / B1 必须使用**完全相同的渲染**，否则 prefix cache 失效、延迟翻倍。

## 渲染顺序

```text
[doc_meta]
  doc_id / title / standard_no / scope

[chunks]
 按 structure_chunks.json 原始顺序，逐块：
   #<chunk_id> <type> <section_path> <title>
   <text>
   <html>        # 仅 type=table
```

## 字段规则

| 字段 | 规则 |
|---|---|
| `chunk_id` | 原样，不重排、不改名 |
| `type` | `section` / `table` 原样 |
| `title` | 原样；空则留空行 |
| `section_path` | 原样；空则留空 |
| `text` | 全文，不截断 |
| `html` | 仅 table；原样，不截断 |

## 禁止

- 禁止在渲染中加“候选块/证据提示/类别提示”。
- 禁止按类别重排或过滤 chunks。
- 禁止改动空白与换行（prefix cache 逐字节匹配）。

## 预算

- 渲染后 token ≤ 128K（当前 183 份最大 ~80.7K，全部可单遍）。
- 超 120K 的文档才启用“分段提名 + 裁决”降级（当前无此情况）。
