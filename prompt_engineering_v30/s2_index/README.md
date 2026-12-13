# S2 块级索引（structure_chunks）

> 状态：v1（2026-12-11）。确定性代码，无模型训练点。
> 实现：`build_structure_chunks.py`（来自 `V2/impl/pipeline/build_structure_chunks_v2.py`）+ `table_ir.py` + `table_render.py`。

## 职责

`md/<doc>.structured.json`（`mineru.structured.v1`，pages[].blocks[]，table_body HTML）→ `structure_chunks.json`：

```json
{"chunks": [
  {"chunk_id": "SEC_00013", "chunk_type": "section", "title": "...", "section_path": "...",
   "text": "...", "source_refs": [{"page","block_index","bbox"}]},
  {"chunk_id": "TBL_00016", "chunk_type": "table", "title": "表 3",
   "text": "...", "html": "<table>...</table>",
   "table_ir": {"rows": [[{"text","row","col","rowspan","colspan","anchor"}]], "n_rows", "n_cols"},
   "table_model": {...}}
]}
```

要点：

- **表格保留原始 HTML**（来自 MinerU `content[].html`）；
- `table_ir` 把合并单元格展开成网格（rowspan/colspan 复制文本），B1/S4 都用它；
- 条款按标题/条款号切块，超长按段落边界切；
- 表格一块一表，不按行切；续表（表N（续））是独立块；
- `chunk_id`：`SEC_xxxxx`（条款）/ `TBL_xxxxx`（表格）。

## 输入 / 输出

```text
输入:  md/<doc>.structured.json（mineru.structured.v1）
输出:  <task>/structure_chunks.json + chunk_index.jsonl + chunk_provenance.json
```

## 运行

```bash
python s2_index/build_structure_chunks.py \
  --structured <task>/mineru/content.json \
  --out <task> --doc-id <doc_id>

# 或统一入口
python scripts/run_s1_s2.py --structured <content.json> --out <task> --doc-id <doc_id>
```

## 表格网格渲染

`table_render.render_table_grid(table_ir, table_id, title)` → `[R{r}|C{c}]text` 坐标网格，
S4/B1 的表格输入都用这一份渲染（逐字节一致，保证 prefix cache）。

## 校验

- 每个 table chunk 必须有 `html` 与 `table_ir.rows`；
- `table_ir.rows` 非空、`n_rows == len(rows)`；
- section chunk 的 `text` 非空；
- `chunk_id` 唯一。

## 与下游

```text
S3 用 chunks（全文）
S4 用 chunks（table_ir/html 做证据与字段）
B1 用 table_ir 渲染的 grid_text
```
