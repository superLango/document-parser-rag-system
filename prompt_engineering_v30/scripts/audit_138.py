#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit 138 Ti60 tables vs S6 records (print table headers/rows for comparison)."""
import json
import sys

IDX = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\eval\reports\index_138\138_Ti60\structure_chunks.json"
doc = json.load(open(IDX, encoding="utf-8"))
for c in doc["chunks"]:
    if c.get("chunk_type") != "table":
        continue
    ti = c.get("table_ir") or {}
    rows = ti.get("rows") or []
    if not rows:
        continue
    head = " ".join(str((x.get("text") if isinstance(x, dict) else x) or "") for x in rows[0])
    title = str(c.get("title") or "")
    if not any(k in (title + head) for k in ("化学", "拉伸", "硬度", "热处理", "热稳定", "持久", "冲击", "弯曲")):
        continue
    print("##", c["chunk_id"], "|", title[:50], "| rows", len(rows), "cols", ti.get("n_cols"))
    for r in range(min(4, len(rows))):
        cells = [str((x.get("text") if isinstance(x, dict) else x) or "")[:14] for x in rows[r]][:10]
        print("  R%d" % r, cells)
    print()
