#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build S5-B2 few-shot examples from 0Cr13 common.json + 检验项目表."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(REPO, "V2", "impl", "pipeline"))
from table_render import render_table_grid  # noqa: E402

DOC = "0Cr13Ni8Mo2Al技术条件"
IDX = os.path.join(REPO, "V2", "data", "b1_183_index", DOC, "structure_chunks.json")
COMMON = os.path.join(REPO, "V2", "data", "b1_183_s4", DOC, "common.json")
OUT = os.path.join(ROOT, "s5_b2_supplement", "examples.jsonl")


def cell(rows, r, c):
    try:
        x = rows[r][c]
    except Exception:
        return ""
    return str((x.get("text") if isinstance(x, dict) else x) or "").strip()


def main():
    doc = json.load(open(IDX, encoding="utf-8"))
    common = json.load(open(COMMON, encoding="utf-8"))
    tbl = [c for c in doc["chunks"] if c["chunk_id"] == "TBL_00051"][0]
    rows = tbl["table_ir"]["rows"]
    grid = render_table_grid(tbl["table_ir"], "TBL_00051", tbl.get("title") or "",
                             max_rows=20, max_cell_chars=0)

    header = [cell(rows, 0, c) for c in range(len(rows[0]))]
    col = {name: i for i, name in enumerate(header) if name}
    item_col = col.get("检验项目", 1)
    row_idx = None
    for r in range(1, len(rows)):
        if "拉伸" in cell(rows, r, item_col):
            row_idx = r
            break

    examples = []
    # 1) 材料牌号：来自 common_evidence（quote 形式）
    g1 = next(e for e in common["common_evidence"] if "材料牌号" in (e.get("used_for_fields") or []))
    examples.append({
        "id": "0Cr13:材料牌号",
        "input": {"category": "室温拉伸", "missing_fields": ["材料牌号"],
                  "b1_plan": {"tables": [], "gaps": ["材料牌号"]},
                  "common": common, "candidate_tables": []},
        "expected": {"supplements": [{"field": "材料牌号",
                                      "value": "0Cr13Ni8Mo2Al（PH13-8Mo）",
                                      "source": {"chunk_id": g1["block_id"], "quote": g1["quote"]},
                                      "confidence": 0.98}],
                     "unresolved": [],
                     "checks": {"source_in_text": True, "grade_in_list": True, "no_cross_category": True}}
    })
    # 2) 取样数量/位置：来自检验项目表（单元格形式）
    if row_idx is not None:
        sups, unres = [], []
        for field, name in (("取样数量", "取样数量"), ("取样位置", "取样位置")):
            c = col.get(name)
            if c is None:
                unres.append({"field": field, "reason": "检验项目表无该列"})
                continue
            v = cell(rows, row_idx, c)
            if not v:
                unres.append({"field": field, "reason": "对应单元格为空"})
                continue
            sups.append({"field": field, "value": v,
                         "source": {"chunk_id": "TBL_00051", "row": row_idx, "col": c, "cell_text": v},
                         "confidence": 0.95})
        examples.append({
            "id": "0Cr13:取样数量",
            "input": {"category": "室温拉伸", "missing_fields": ["取样数量", "取样位置", "取样方向"],
                      "b1_plan": {"tables": [], "gaps": ["取样数量", "取样位置"]},
                      "common": common,
                      "candidate_tables": [{"table_id": "TBL_00051", "caption": tbl.get("title") or "",
                                            "grid_text": grid}]},
            "expected": {"supplements": sups, "unresolved": unres,
                         "checks": {"source_in_text": True, "grade_in_list": True, "no_cross_category": True}}
        })
    with open(OUT, "w", encoding="utf-8") as f:
        for e in examples:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print("wrote", OUT, len(examples), [e["id"] for e in examples])
    for e in examples:
        print(e["id"], "sups", len(e["expected"]["supplements"]), "unres", len(e["expected"]["unresolved"]))


if __name__ == "__main__":
    main()
