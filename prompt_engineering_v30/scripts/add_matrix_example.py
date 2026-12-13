#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Append the matrix example to s5_b1_tableplan/examples.jsonl."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "s5_b1_tableplan", "examples.jsonl")
MX = os.path.join(ROOT, "s5_b1_tableplan", "examples_matrix.json")

o = json.load(open(MX, encoding="utf-8"))
rows = [json.loads(l) for l in open(EX, encoding="utf-8") if l.strip()]
rows = [r for r in rows if r.get("id") != o["id"]]
rows.append(o)
with open(EX, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("examples now", len(rows), [r["id"] for r in rows])
