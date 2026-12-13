#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Move the 426 side-by-side example to the first position."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "s5_b1_tableplan", "examples.jsonl")

rows = [json.loads(l) for l in open(EX, encoding="utf-8") if l.strip()]
first = [r for r in rows if r.get("id") == "426:TBL_00044"]
rest = [r for r in rows if r.get("id") != "426:TBL_00044"]
rows = first + rest
with open(EX, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("order:", [r["id"] for r in rows])
