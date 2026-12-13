#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Add B1 operator-header/temperature few-shot (138 表2) to examples.jsonl."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(ROOT, "s2_index"))
from table_render import render_table_grid  # noqa: E402

IDX = os.path.join(ROOT, "eval", "reports", "index_138", "138_Ti60", "structure_chunks.json")
EX = os.path.join(ROOT, "s5_b1_tableplan", "examples.jsonl")

doc = json.load(open(IDX, encoding="utf-8"))
ch = [c for c in doc["chunks"] if c["chunk_id"] == "TBL_00014"][0]
grid = render_table_grid(ch["table_ir"], "TBL_00014", ch.get("title") or "", max_rows=0, max_cell_chars=0)


def block(row, temp):
    return {
        "header_rows": [0, 1, 2],
        "data_rows": {"from": row, "to": row},
        "row_axis": {"role": "temperature", "col": 0, "field": "试样温度"},
        "record_columns": [1, 2, 3, 4, 5],
        "columns": [
            {"col": 1, "role": "value", "field": "标准要求", "name": "R_m", "unit": "MPa", "value_operator": ">="},
            {"col": 2, "role": "value", "field": "标准要求", "name": "R_P0.2", "unit": "MPa", "value_operator": ">="},
            {"col": 3, "role": "value", "field": "标准要求", "name": "A", "unit": "%", "value_operator": ">="},
            {"col": 4, "role": "value", "field": "标准要求", "name": "Z", "unit": "%", "value_operator": ">="},
            {"col": 5, "role": "value", "field": "标准要求", "name": "缺强比", "unit": "", "value_operator": "<="}
        ],
        "item_groups": [],
        "column_attrs": [{"col": 0, "attr_kind": "temperature", "attr_value": temp}],
        "condition_columns": [],
        "row_keys": [], "row_filter": None, "unresolved": [], "footnote_rows": [],
        "value_mode": "single", "item_name_map": {}
    }


expected = {"contract_version": "b1_extended_tableplan_v1", "category": "室温拉伸",
            "tables": [{"table_id": "TBL_00014", "table_type": "record_table", "content_type": "mechanical",
                        "table_use": "primary_data", "table_role": "data", "use": "primary",
                        "orientation": "wide", "blocks": [block(3, "室温"), block(4, "600")],
                        "unresolved": []}],
            "gaps": []}

payload = {"category": "室温拉伸",
           "document_meta": {"doc_id": "138_Ti60", "title": "Ti60 钛合金棒材技术协议", "standard_no": "Q/QSC-004-2023"},
           "item_vocab": [{"name": x, "aliases": [], "unit": ""} for x in ("抗拉强度", "规定塑性延伸强度", "断后伸长率", "断面收缩率")],
           "s4_evidence": ["TBL_00014"],
           "tables": [{"table_id": "TBL_00014", "caption": ch.get("title") or "",
                       "section_path": ch.get("section_path") or "", "clause_titles": [],
                       "grid_text": grid}]}

rows = [json.loads(l) for l in open(EX, encoding="utf-8") if l.strip()]
rows = [r for r in rows if r.get("id") != "138:操作符/温度"]
rows.append({"id": "138:操作符/温度", "format": "operator-header", "input": payload, "expected": expected})
with open(EX, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("examples", len(rows), [r["id"] for r in rows])
