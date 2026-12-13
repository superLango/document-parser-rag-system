# S1 解析（MinerU）

> 状态：v1（2026-12-11）。S1 是确定性工具步骤，无模型训练点。
> 链路与正式流程 `V2/impl/pipeline/server.py` 对齐。

## 链路

```text
1) mineru parse <pdf> --tier advanced -p all --wait 1800 -o md/<doc>.md
   → 产出渲染后的 markdown（只用于 OCR 查看，不参与建索引）

2) python s1_parse/export_structured.py --pdf <pdf> --out md/<doc>.structured.json --tier advanced
   → 按 PDF sha256 定位 ~/.mineru/doclib/parsed/<sha前2>/<sha>/<tier>/*.json
   → 挑“同一次 parse、页数最多”的缓存
   → 合并页、按表 HTML/caption 去重
   → 输出 mineru.structured.v1：
      {"schema_version":"mineru.structured.v1",
       "pages":[{"page_idx":0,"blocks":[
          {"type":"table","index":3,"bbox":[...],
           "content":[{"type":"table_caption","content":"表 1 ..."},
                      {"type":"table_body","content":"<table>...</table>"}]},
          {"type":"text","index":4,"bbox":[...],"content":[{"type":"text","text":"..."}]}
       ]}]}
```

**块级索引的输入是第 2 步的 `structured.json`，不是 markdown。**
表格的 `table_body.content` 保留 MinerU 高精度解析的原始 HTML（含 rowspan/colspan）。

## 前置条件

- MinerU 本地服务：`mineru server start`
- 必须先完成 `mineru parse --tier advanced`，doclib 缓存存在；
  缓存缺失时 `export_structured.py` 返回非 0，**不回退用 md**。

## 运行

```bash
mineru server start
mineru parse <pdf> --tier advanced -p all --wait 1800 -o md/<doc>.md
python s1_parse/export_structured.py --pdf <pdf> --out md/<doc>.structured.json --tier advanced
python s2_index/build_structure_chunks.py --structured md/<doc>.structured.json \
  --out <task> --doc-id <doc>
```

或统一入口：

```bash
python scripts/run_s1_s2.py --pdf <pdf> --mineru <mineru-cli> --out <task> --doc-id <doc>
```

## 已知问题（解析层，不归 B1/S6 修）

```text
- OCR 区间粘连：12.2513.25、≥1010（原文 HTML 已丢失分隔符）
- 个别合并单元格/表头信息缺失
```
