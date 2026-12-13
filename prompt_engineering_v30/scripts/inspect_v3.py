#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inspect new B1 outputs (header_map / operators / temperature / conditions / heat)."""
import glob
import json
import os

D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "eval", "reports", "prompt_v3")
for p in sorted(glob.glob(os.path.join(D, "*.json"))):
    o = json.load(open(p, encoding="utf-8"))
    plan = o.get("plan") or {}
    print("##", os.path.basename(p)[:-5], "| checks", plan.get("checks"))
    hm = plan.get("header_map") or []
    print("   header_map", len(hm), [(x.get("col"), x.get("operator"), x.get("unit")) for x in hm[:8]])
    for t in plan.get("tables") or []:
        print("   table", t.get("table_id"), "schema", t.get("schema"), "heat", bool(t.get("heat_treatment")))
        for b in t.get("blocks") or []:
            cols = b.get("columns") or []
            print("    block rec", b.get("record_columns"), "axis", b.get("row_axis"),
                  "ops", [c.get("value_operator") for c in cols][:6],
                  "attrs", b.get("column_attrs"), "conds", b.get("condition_columns"),
                  "items", [g.get("name") for g in (b.get("item_groups") or [])][:6])
