#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tag few-shots by table format and add a 'wide' example (d067, annotated target)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
EX = os.path.join(ROOT, "s5_b1_tableplan", "examples.jsonl")
ANN = os.path.join(REPO, "V2", "data", "b1_manual_253_v1", "docs", "d067", "annotation", "d067.b1.json")

TAGS = {
    "426:TBL_00044": "side_by_side",
    "d026:TBL_00046": "matrix",
    "d001:热处理制度": "heat",
    "d001:化学成分": "wide",
    "d001:室温拉伸": "record",
    "d067:TBL_00017": "wide",
}


def main():
    rows = [json.loads(l) for l in open(EX, encoding="utf-8") if l.strip()]
    for r in rows:
        r["format"] = TAGS.get(r.get("id"), "record")
    if not any(r.get("id") == "d067:TBL_00017" for r in rows):
        o = json.load(open(ANN, encoding="utf-8"))
        c = [x for x in o["categories"] if x.get("category") == "化学成分"][0]
        tgt = c["target"]
        keep = {t.get("table_id") for t in tgt.get("tables") or []}
        tables = [{"table_id": t.get("table_id"), "caption": t.get("caption") or "",
                   "section_path": t.get("section_path") or "", "clause_titles": [],
                   "grid_text": str(t.get("grid_text") or "")}
                  for t in (c.get("input") or {}).get("tables") or [] if t.get("table_id") in keep]
        rows.append({"id": "d067:TBL_00017", "format": "wide",
                     "input": {"category": "化学成分",
                               "document_meta": (c.get("input") or {}).get("document_meta") or {},
                               "item_vocab": ((c.get("input") or {}).get("item_vocab") or [])[:20],
                               "s4_evidence": sorted(keep), "tables": tables},
                     "expected": tgt})
    with open(EX, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("examples:", [(r["id"], r["format"]) for r in rows])


if __name__ == "__main__":
    main()
