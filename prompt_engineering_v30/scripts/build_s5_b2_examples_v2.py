#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build S5-B2 v2 few-shots (clause_record / supplement / gap) from 0Cr13."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(REPO, "V2", "impl", "pipeline"))
from table_render import render_table_grid  # noqa: E402

DOC = "0Cr13Ni8Mo2Al技术条件"
IDX = os.path.join(REPO, "V2", "data", "b1_183_index", DOC, "structure_chunks.json")
OUT = os.path.join(ROOT, "s5_b2_supplement", "examples.jsonl")


def cell(rows, r, c):
    try:
        x = rows[r][c]
    except Exception:
        return ""
    return str((x.get("text") if isinstance(x, dict) else x) or "").strip()


def main():
    doc = json.load(open(IDX, encoding="utf-8"))
    ch = {c["chunk_id"]: c for c in doc["chunks"]}
    meta = doc.get("doc_meta") or {}
    tbl = ch["TBL_00051"]
    rows = tbl["table_ir"]["rows"]
    grid = render_table_grid(tbl["table_ir"], "TBL_00051", tbl.get("title") or "",
                             max_rows=20, max_cell_chars=0)
    doc_meta = {"doc_id": DOC, "title": meta.get("title") or "", "standard_no": ""}

    sec13 = ch["SEC_00013"]["text"]
    q13 = "1/2 半径或 1/4 厚度处的硬度应不大于 363HB 或等效硬度值"
    assert q13 in sec13, "clause quote mismatch"

    sec57 = ch["SEC_00057"]["text"]
    q57 = "拉伸试验方法按 GB/T228 的规定执行"
    assert q57 in sec57, "method quote mismatch"

    # 1) 条款抽取
    ex1 = {
        "id": "0Cr13:条款抽取",
        "input": {"category": "布氏硬度", "document_meta": doc_meta,
                  "clauses": [{"chunk_id": "SEC_00013", "title": "3.3 硬度", "text": sec13}],
                  "requests": [], "method_clauses": [], "support_tables": [],
                  "item_vocab": [{"name": "布氏硬度", "aliases": [], "unit": "HB"}]},
        "expected": {
            "clause_records": [{"record_id": "CL_SEC_00013_1", "chunk_id": "SEC_00013",
                                "项目名称": "布氏硬度", "标准要求": "≤363", "单位": "HB",
                                "quote": q13, "record_type": "requirement",
                                "confidence": "high"}],
            "supplements": [], "gaps": []
        }
    }

    # 2) 支持表补充（含“见 4.4.4”解析）
    item_row = 4  # 拉伸性能
    ex2 = {
        "id": "0Cr13:支持表补充",
        "input": {"category": "室温拉伸", "document_meta": doc_meta, "clauses": [],
                  "requests": [{"table_id": "TBL_00016",
                                "fields": ["取样数量", "取样位置", "试验方法"]}],
                  "method_clauses": [{"chunk_id": "SEC_00057", "title": "4.4.4 拉伸", "text": sec57}],
                  "support_tables": [{"table_id": "TBL_00051", "caption": tbl.get("title") or "",
                                      "columns": [{"col": 1, "role": "item"},
                                                  {"col": 2, "role": "sampling_position"},
                                                  {"col": 3, "role": "sampling_quantity"},
                                                  {"col": 5, "role": "method"}],
                                      "rows": grid.splitlines()}],
                  "item_vocab": [{"name": "室温拉伸", "aliases": [], "unit": ""}]},
        "expected": {
            "clause_records": [],
            "supplements": [
                {"table_id": "TBL_00016",
                 "fields": {"取样数量": cell(rows, item_row, 3)},
                 "source": {"chunk_id": "TBL_00051", "row": item_row, "col": 3,
                            "quote": cell(rows, item_row, 3)},
                 "confidence": "high"},
                {"table_id": "TBL_00016",
                 "fields": {"取样位置": cell(rows, item_row, 2)},
                 "source": {"chunk_id": "TBL_00051", "row": item_row, "col": 2,
                            "quote": cell(rows, item_row, 2)},
                 "confidence": "high"},
                {"table_id": "TBL_00016",
                 "fields": {"试验方法": "GB/T 228"},
                 "source": {"chunk_id": "SEC_00057", "row": 0, "col": 0, "quote": q57},
                 "confidence": "high"}
            ],
            "gaps": []
        }
    }

    # 3) gap：支持表无方向列
    ex3 = {
        "id": "0Cr13:gap",
        "input": {"category": "室温拉伸", "document_meta": doc_meta, "clauses": [],
                  "requests": [{"table_id": "TBL_00016", "fields": ["取样方向"]}],
                  "method_clauses": [], "support_tables": ex2["input"]["support_tables"],
                  "item_vocab": []},
        "expected": {"clause_records": [], "supplements": [],
                     "gaps": [{"field": "取样方向", "reason": "支持表无取样方向列"}]}
    }

    with open(OUT, "w", encoding="utf-8") as f:
        for e in (ex1, ex2, ex3):
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print("wrote", OUT, 3)
    for e in (ex1, ex2, ex3):
        print(e["id"], "clauses", len(e["expected"]["clause_records"]),
              "sups", len(e["expected"]["supplements"]), "gaps", len(e["expected"]["gaps"]))


if __name__ == "__main__":
    main()
