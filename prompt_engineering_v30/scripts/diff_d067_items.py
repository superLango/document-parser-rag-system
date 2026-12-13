#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compare d067 B1 plan items against the annotated target."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
PLAN = os.path.join(ROOT, "eval", "reports", "b1_5cases", "d067_TBL_00017.b1.json")
ANN = os.path.join(REPO, "V2", "data", "b1_manual_253_v1", "docs", "d067", "annotation", "d067.b1.json")

plan = json.load(open(PLAN, encoding="utf-8"))["plan"]
ann = json.load(open(ANN, encoding="utf-8"))
cat = [c for c in ann["categories"] if c.get("category") == "化学成分"][0]
tgt = [t for t in cat["target"]["tables"] if t.get("table_id") == "TBL_00017"][0]

plan_items = []
for t in plan.get("tables") or []:
    for b in t.get("blocks") or []:
        for g in b.get("item_groups") or []:
            plan_items.append((g.get("name"), g.get("cols")))
ann_items = []
for b in tgt.get("blocks") or []:
    for g in b.get("item_groups") or []:
        ann_items.append((g.get("name"), g.get("cols")))
    for c in b.get("columns") or []:
        if c.get("name"):
            ann_items.append((c.get("name"), [c.get("col")]))

pn = [x[0] for x in plan_items]
an = [x[0] for x in ann_items]
print("plan", len(pn), pn)
print("ann ", len(an), an)
print("missing", [x for x in an if x not in pn])
print("extra  ", [x for x in pn if x not in an])
for b_plan, b_ann in zip(plan["tables"][0]["blocks"], tgt["blocks"]):
    print("block", b_plan.get("data_rows"), "plan", [g.get("name") for g in b_plan.get("item_groups") or []])
    print("      ann ", [g.get("name") for g in b_ann.get("item_groups") or []])
