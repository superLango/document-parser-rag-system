#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Draft a side-by-side split-table example (two element blocks side by side)."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(REPO, "V2", "impl", "pipeline"))
from table_render import render_table_grid  # noqa: E402

DOC = "426_F4PS101H296A0_Rev.C_宁德二期项目6号机组蒸汽发生器蒸汽发生器_备_管板用18MND5锻件采购规程"
TID = "TBL_00044"
BASE = os.path.join(REPO, "V2", "data", "b1_manual_253_v1", "docs", DOC, "input")
EX = os.path.join(ROOT, "s5_b1_tableplan", "examples.jsonl")

doc = json.load(open(os.path.join(BASE, "structure_chunks.json"), encoding="utf-8"))
ch = [c for c in doc["chunks"] if c["chunk_id"] == TID][0]
grid = render_table_grid(ch["table_ir"], TID, ch.get("title") or "", max_rows=0, max_cell_chars=0)


def block(axis_col, rec_cols):
    return {
        "header_rows": [0],
        "data_rows": {"from": 1, "to": 13},
        "row_axis": {"role": "item", "col": axis_col, "field": "项目名称"},
        "record_columns": rec_cols,
        "columns": [
            {"col": axis_col, "role": "item", "field": "项目名称", "name": "元素", "unit": ""},
            {"col": rec_cols[0], "role": "value", "field": "标准要求", "name": "", "unit": "%"},
            {"col": rec_cols[1], "role": "value", "field": "标准要求", "name": "", "unit": "%"}
        ],
        "item_groups": [],
        "column_attrs": [],
        "condition_columns": [{"col": c, "name": "分析类型"} for c in rec_cols],
        "row_keys": [],
        "row_filter": None,
        "unresolved": [],
        "footnote_rows": [],
        "value_mode": "single",
        "item_name_map": {}
    }


expected = {
    "contract_version": "b1_extended_tableplan_v1",
    "category": "化学成分",
    "tables": [{
        "table_id": TID, "table_type": "record_table", "content_type": "chemical",
        "table_use": "primary_data", "table_role": "data", "use": "primary",
        "orientation": "wide",
        "blocks": [block(0, [1, 2]), block(3, [4, 5])],
        "unresolved": []
    }],
    "gaps": []
}

payload = {
    "category": "化学成分",
    "document_meta": {"doc_id": DOC, "title": ch.get("title") or "", "standard_no": ""},
    "item_vocab": [{"name": x, "aliases": [], "unit": "%"} for x in ("C", "Mn", "P", "S", "Si", "V")],
    "s4_evidence": [TID],
    "tables": [{"table_id": TID, "caption": ch.get("title") or "",
                "section_path": ch.get("section_path") or "", "clause_titles": [],
                "grid_text": grid}]
}

rows = [json.loads(l) for l in open(EX, encoding="utf-8") if l.strip()]
rows = [r for r in rows if r.get("id") != "426:TBL_00044"]
rows.append({"id": "426:TBL_00044", "input": payload, "expected": expected})
with open(EX, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("examples now", len(rows), [r["id"] for r in rows])
print("\n".join(grid.splitlines()[:3]))
