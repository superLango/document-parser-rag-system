#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate model table-type classifier against 30 manual labels."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from type_classify import classify_tables  # noqa: E402

EV = os.path.join(ROOT, "eval", "reports")
BASE = os.environ.get("PROBE_BASE", "http://127.0.0.1:9989/v1")
MODEL = os.environ.get("PROBE_MODEL", "Qwen4-35B-A3B-NVFP4")

grids = {}
for f in ("data30.json", "data30b.json"):
    for x in json.load(open(os.path.join(EV, f), encoding="utf-8")):
        grids[x["idx"]] = x
labels = {}
for f in ("data30_labels_part1.json", "data30_labels_part2.json",
          "data30_labels_part3.json", "data30b_labels.json"):
    for x in json.load(open(os.path.join(EV, f), encoding="utf-8"))["labels"]:
        labels[x["idx"]] = x

tables = [{"table_id": str(i), "caption": grids[i].get("caption", ""),
           "grid_text": grids[i].get("grid", "")} for i in labels if i in grids]
cls = classify_tables(BASE, MODEL, "", tables)
ok = role_ok = 0
miss = []
for i in labels:
    c = cls.get(str(i)) or {}
    if c.get("type") == labels[i]["type"]:
        ok += 1
    else:
        miss.append((i, labels[i]["type"], c.get("type")))
    if (c.get("role") or "data") == ("supplement" if labels[i].get("role") == "skip" else "data"):
        role_ok += 1
n = len(labels)
print("type_acc", ok, "/", n, round(100 * ok / n, 1))
print("role_acc", role_ok, "/", n, round(100 * role_ok / n, 1))
for m in miss[:10]:
    print("miss", m)
