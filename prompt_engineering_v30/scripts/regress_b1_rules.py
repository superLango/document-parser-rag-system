#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline regression: run validate_s5_b1 over existing B1 plans (no model calls)."""
import collections
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path.insert(0, os.path.join(ROOT, "validators"))
sys.path.insert(0, os.path.join(ROOT, "s2_index"))
from validate_s5_b1 import check_b1  # noqa: E402
from table_render import render_table_grid  # noqa: E402

ap_args = sys.argv[1:]
idx = ap_args[0]
runs = ap_args[1]

doc = json.load(open(os.path.join(idx, "structure_chunks.json"), encoding="utf-8"))
tables = [{"table_id": c["chunk_id"],
           "grid_text": render_table_grid(c.get("table_ir") or {}, c["chunk_id"], c.get("title") or "",
                                          max_rows=0, max_cell_chars=0)}
          for c in doc.get("chunks") or [] if c.get("chunk_type") == "table"]

total = collections.Counter()
for p in sorted(glob.glob(os.path.join(runs, "*", "b1.json"))):
    cat = os.path.basename(os.path.dirname(p))
    o = json.load(open(p, encoding="utf-8"))
    plan = o.get("plan") or {}
    codes = check_b1(plan, tables, cat)
    c = collections.Counter(e["code"] for e in codes)
    total.update(c)
    print("%-12s blocks=%d  %s" % (cat, sum(len(t.get("blocks") or []) for t in plan.get("tables") or []),
                                   dict(c) or "-"))

print("\nTOTAL", dict(total))
