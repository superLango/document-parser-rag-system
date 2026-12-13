#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build s4_evidence/examples.jsonl from frozen S4 training samples."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
TRAIN = os.path.join(REPO, "V2", "data", "s4_sft", "train.jsonl")
ITEMS = os.path.join(ROOT, "s3_categories", "category_items.json")
CUES = os.path.join(ROOT, "s3_categories", "category_cues.json")
OUT = os.path.join(ROOT, "s4_evidence", "examples.jsonl")

PICKS = [
    "0EA.640.0615--C:低温冲击",                                  # simple: 2 evidence
    "0Cr13Ni8Mo2Al技术条件:夏比冲击",                             # field_evidence outside evidence
    "12_11AZ04101-2023_公开_无锡派克TC18钛合金锻件技术鉴定试验任务书20230610:热处理制度",  # cross_standard
]


def main():
    rows = {}
    for line in open(TRAIN, encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            rows[r["id"]] = r
    items = json.load(open(ITEMS, encoding="utf-8"))
    cues = json.load(open(CUES, encoding="utf-8"))
    out = []
    for sid in PICKS:
        r = rows[sid]
        u = json.loads(r["messages"][1]["content"])
        a = json.loads(r["messages"][2]["content"])
        cat = u["category"]
        it = items.get(cat) or {}
        cc = cues.get(cat) or {}
        entry = {"name": cat, "aliases": it.get("aliases") or cc.get("aliases") or [],
                 "items": it.get("items") or [], "units": it.get("units") or [],
                 "cues": cc.get("cues") or it.get("cues") or [],
                 "excludes": cc.get("excludes") or it.get("excludes") or []}
        keep = {e["chunk_id"] for e in a.get("evidence") or []}
        for refs in (a.get("field_evidence") or {}).values():
            keep |= {x["chunk_id"] for x in refs}
        keep |= {c["chunk_id"] for c in a.get("cross_standard") or []}
        chunk_map = {c["chunk_id"]: c for c in u["chunks"]}
        order = [c["chunk_id"] for c in u["chunks"]]
        idx = {cid: i for i, cid in enumerate(order)}
        keep |= {order[max(0, idx[cid] - 1)] for cid in list(keep) if cid in idx}
        keep |= {order[min(len(order) - 1, idx[cid] + 1)] for cid in list(keep) if cid in idx}
        chunks = []
        for c in u["chunks"]:
            if c["chunk_id"] not in keep:
                continue
            x = {"chunk_id": c["chunk_id"], "type": c.get("type"),
                 "title": c.get("title") or "", "text": c.get("text") or ""}
            if c.get("html"):
                x["html"] = str(c["html"])[:1400]
            chunks.append(x)
        out.append({"id": sid,
                    "doc_meta": {"doc_id": u.get("doc_id") or "",
                                 "title": (u.get("standard") or {}).get("name") or "",
                                 "standard_no": (u.get("standard") or {}).get("no") or "",
                                 "scope": ""},
                    "category": entry, "chunks": chunks, "expected": a})
    with open(OUT, "w", encoding="utf-8") as f:
        for e in out:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print("wrote", OUT, len(out))
    for e in out:
        print(" ", e["id"][:50], "chunks", len(e["chunks"]),
              "ev", len(e["expected"].get("evidence") or []),
              "cs", len(e["expected"].get("cross_standard") or []))


if __name__ == "__main__":
    main()
