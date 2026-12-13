# validators

各阶段输出的确定性校验器。**原则：schema 先过，再做业务校验；失败只报错，不修改。**

## 校验项总表

| 阶段 | 校验 |
|---|---|
| s3 | categories 非空、名称不重复、evidence ⊆ chunks、unknown 与 categories 不重叠 |
| s4 | chunk 存在、quote 子串、role/kind 枚举、字段枚举、cs ⊆ evidence、refs ⊆ chunks、status 与 evidence 一致 |
| s5_b1 | contract_version、category、table_id ∈ evidence、block 范围合法不重叠、字段枚举、supplement chunk 存在 |
| s5_b2 | value ⊆ cell_text、source.chunk_id 在候选表、牌号 ∈ grades、无来源值禁止 |

## 用法

```bash
python validators/validate.py --stage s4 --pred out.json --doc-index V2/data/b1_183_index/<doc>/structure_chunks.json
```

## 通用函数

- `norm(s)`：去空白、统一破折号、小写。
- `quote_in_chunk(quote, chunk)`：title + text + html（去标签）子串。
- `chunk_ids(doc_index)`：集合。
- `field_ok(f)`：12 字段（普通 + 热处理）。

## 失败输出

```json
{"ok": false, "errors": [{"code": "QUOTE_NOT_FOUND", "path": "evidence[2].quote", "detail": "..."}]}
```
