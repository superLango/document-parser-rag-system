#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Add B2 heat-treatment few-shot (138 clause 3.4 -> 2 heat_records)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
EX = os.path.join(ROOT, "s5_b2_supplement", "examples.jsonl")
IDX = os.path.join(ROOT, "eval", "reports", "index_138", "138_Ti60", "structure_chunks.json")
COMMON = os.path.join(ROOT, "eval", "reports", "full_138_v2", "热处理制度", "common.json")

doc = json.load(open(IDX, encoding="utf-8"))
chunk = None
for c in doc["chunks"]:
    if c.get("chunk_type") == "section" and "推荐的热处理制度" in str(c.get("text") or ""):
        chunk = c
        break
if not chunk:
    for c in doc["chunks"]:
        if "固溶处理" in str(c.get("text") or ""):
            chunk = c
            break

common = json.load(open(COMMON, encoding="utf-8")) if os.path.exists(COMMON) else {}
example = {
    "id": "138:热处理制度",
    "input": {"category": "热处理制度",
              "document_meta": {"doc_id": "138_Ti60", "title": "Ti60 钛合金棒材技术协议"},
              "clauses": [{"chunk_id": chunk["chunk_id"], "title": chunk.get("title") or "",
                           "text": chunk.get("text") or ""}],
              "requests": [], "method_clauses": [], "support_tables": [],
              "common": common, "item_vocab": []},
    "expected": {
        "clause_records": [],
        "supplements": [],
        "heat_records": [
            {"工序名称": "固溶处理", "工艺名称": "", "项目大类": "热处理", "保温温度": "相变点以下10°C~80°C",
             "保温时间": "2h", "升温速率": "", "降温速率": "", "装炉温度": "", "出炉温度": "",
             "冷却介质": "油冷", "介质温度": "", "材料牌号": "Ti60"},
            {"工序名称": "时效处理", "工艺名称": "", "项目大类": "热处理", "保温温度": "680°C~720°C",
             "保温时间": "2h~10h", "升温速率": "", "降温速率": "", "装炉温度": "", "出炉温度": "",
             "冷却介质": "空冷", "介质温度": "", "材料牌号": "Ti60"}
        ],
        "gaps": []
    }
}

rows = [json.loads(l) for l in open(EX, encoding="utf-8") if l.strip()]
rows = [r for r in rows if r.get("id") != example["id"]]
rows.append(example)
with open(EX, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("examples", len(rows), [r["id"] for r in rows])
print("clause", chunk["chunk_id"], str(chunk.get("text"))[:80])
