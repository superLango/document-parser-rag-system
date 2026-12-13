#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build s5_b1_tableplan/examples.jsonl from B1 v1.5 annotations."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
SRC = os.path.join(REPO, "V2", "data", "b1_manual_v1_5", "phase1", "d001.b1.json")
OUT = os.path.join(ROOT, "s5_b1_tableplan", "examples.jsonl")
PICKS = ["化学成分", "热处理制度", "室温拉伸"]


def main():
    o = json.load(open(SRC, encoding="utf-8"))
    by_cat = {c["category"]: c for c in o.get("categories") or []}
    out = []
    for cat in PICKS:
        c = by_cat.get(cat)
        if not c:
            continue
        inp, tgt = c.get("input") or {}, c.get("target") or {}
        keep = {t.get("table_id") for t in tgt.get("tables") or []}
        tables = []
        for t in inp.get("tables") or []:
            if t.get("table_id") not in keep:
                continue
            tables.append({"table_id": t.get("table_id"), "caption": t.get("caption") or "",
                           "section_path": t.get("section_path") or "",
                           "clause_titles": t.get("clause_titles") or [],
                           "grid_text": str(t.get("grid_text") or "")[:6000]})
        payload = {"category": cat,
                   "document_meta": inp.get("document_meta") or
                   {"doc_id": o.get("doc"), "title": o.get("standard"), "standard_no": o.get("standard_no")},
                   "item_vocab": (inp.get("item_vocab") or [])[:20],
                   "s4_evidence": sorted(keep),
                   "tables": tables}
        out.append({"id": "d001:" + cat, "input": payload, "expected": tgt})
    with open(OUT, "w", encoding="utf-8") as f:
        for e in out:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print("wrote", OUT, len(out))
    for e in out:
        print(" ", e["id"], "tables", len(e["input"]["tables"]),
              "plans", len(e["expected"].get("tables") or []),
              "grid_chars", sum(len(t["grid_text"]) for t in e["input"]["tables"]))


if __name__ == "__main__":
    main()
