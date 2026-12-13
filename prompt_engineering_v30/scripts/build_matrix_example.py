#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Draft a real matrix-table TablePlan example (grades in columns, elements in rows).

Source: b1_manual_253_v1 / d026 / TBL_00046  (表 4-1 304/304H 化学成分（%）)
Two-level header:
  row0: 元素 | 304 | 304 | 304H | 304H
  row1: 元素 | 熔炼分析 | 成品分析 | 熔炼分析 | 成品分析
  row2..: C / Mn / Si / P / S / Ni ... with values per grade+analysis type
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(REPO, "V2", "impl", "pipeline"))
from table_render import render_table_grid  # noqa: E402

DOC = "d026"
TID = "TBL_00046"
BASE = os.path.join(REPO, "V2", "data", "b1_manual_253_v1", "docs", DOC, "input")
OUT = os.path.join(ROOT, "s5_b1_tableplan", "examples_matrix.json")
MD = os.path.join(ROOT, "s5_b1_tableplan", "MATRIX_ANNOTATION_DRAFT.md")


def main():
    doc = json.load(open(os.path.join(BASE, "structure_chunks.json"), encoding="utf-8"))
    ch = [c for c in doc["chunks"] if c["chunk_id"] == TID][0]
    grid = render_table_grid(ch["table_ir"], TID, ch.get("title") or "", max_rows=0, max_cell_chars=0)

    expected = {
        "contract_version": "b1_extended_tableplan_v1",
        "category": "化学成分",
        "tables": [{
            "table_id": TID,
            "table_type": "matrix_table",
            "content_type": "chemical",
            "table_use": "primary_data",
            "table_role": "data",
            "use": "primary",
            "orientation": "matrix",
            "blocks": [{
                "header_rows": [0, 1],
                "data_rows": {"from": 2, "to": 10},
                "row_axis": {"role": "item", "col": 0, "field": "项目名称"},
                "record_columns": [1, 2, 3, 4],
                "columns": [
                    {"col": 0, "role": "item", "field": "项目名称", "name": "元素", "unit": ""},
                    {"col": 1, "role": "value", "field": "标准要求", "name": "", "unit": "%"},
                    {"col": 2, "role": "value", "field": "标准要求", "name": "", "unit": "%"},
                    {"col": 3, "role": "value", "field": "标准要求", "name": "", "unit": "%"},
                    {"col": 4, "role": "value", "field": "标准要求", "name": "", "unit": "%"}
                ],
                "item_groups": [],
                "column_attrs": [
                    {"col": 1, "attr_kind": "grade", "attr_value": "304"},
                    {"col": 2, "attr_kind": "grade", "attr_value": "304"},
                    {"col": 3, "attr_kind": "grade", "attr_value": "304H"},
                    {"col": 4, "attr_kind": "grade", "attr_value": "304H"}
                ],
                "condition_columns": [
                    {"col": 1, "name": "分析类型"},
                    {"col": 2, "name": "分析类型"},
                    {"col": 3, "name": "分析类型"},
                    {"col": 4, "name": "分析类型"}
                ],
                "row_keys": [],
                "row_filter": None,
                "unresolved": [],
                "footnote_rows": [],
                "value_mode": "single",
                "item_name_map": {}
            }],
            "unresolved": []
        }],
        "gaps": []
    }

    payload = {
        "category": "化学成分",
        "document_meta": {"doc_id": DOC, "title": ch.get("title") or "", "standard_no": ""},
        "item_vocab": [{"name": "C", "aliases": [], "unit": "%"}, {"name": "Mn", "aliases": [], "unit": "%"},
                       {"name": "Si", "aliases": [], "unit": "%"}, {"name": "P", "aliases": [], "unit": "%"},
                       {"name": "S", "aliases": [], "unit": "%"}, {"name": "Ni", "aliases": [], "unit": "%"}],
        "s4_evidence": [TID],
        "tables": [{"table_id": TID, "caption": ch.get("title") or "",
                    "section_path": ch.get("section_path") or "",
                    "clause_titles": [], "grid_text": grid}]
    }
    json.dump({"id": "d026:TBL_00046", "input": payload, "expected": expected},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    open(MD, "w", encoding="utf-8").write(
        "# 矩阵表 TablePlan 标注草稿（待复核）\n\n"
        "- 来源：`b1_manual_253_v1` / `d026` / `TBL_00046`（表 4-1 304/304H 化学成分（%））\n"
        "- 结构：两级表头；牌号在列（304/304H），分析类型在子表头（熔炼/成品）\n"
        "- 关键点：`orientation=matrix`、`row_axis=item`、`record_columns` 为 4 个牌号列、\n"
        "  `column_attrs.grade` 标牌号、`condition_columns` 标“分析类型”（值取自第 2 行表头）\n"
        "- 待确认：条件列取值来源（子表头行）需在 S6 中按 header_rows 读取\n")
    print("wrote", OUT)
    print("grid head:\n" + "\n".join(grid.splitlines()[:4]))


if __name__ == "__main__":
    main()
