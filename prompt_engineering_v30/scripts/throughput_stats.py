#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Aggregate Qwen4 throughput from pipeline call logs (usage + wall window)."""
import glob
import json
import os
import sys

runs = sys.argv[1]
calls = []
for p in glob.glob(os.path.join(runs, "**", "*.json"), recursive=True):
    base = os.path.basename(p)
    if base not in ("s4.json", "b1.json", "b2.json"):
        continue
    try:
        o = json.load(open(p, encoding="utf-8"))
    except Exception:
        continue
    u = o.get("usage") or {}
    pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
    if pt or ct:
        calls.append({"path": p, "prompt": pt, "completion": ct,
                      "elapsed": float(o.get("elapsed_s") or 0),
                      "mtime": os.path.getmtime(p)})

total_p = sum(c["prompt"] for c in calls)
total_c = sum(c["completion"] for c in calls)
wall = max(c["mtime"] for c in calls) - min(c["mtime"] for c in calls)
sum_call = sum(c["elapsed"] for c in calls)
print("calls", len(calls))
print("prompt_tokens", total_p, "completion_tokens", total_c, "total", total_p + total_c)
print("wall_window_s", round(wall, 1), "sum_call_s", round(sum_call, 1))
if wall > 0:
    print("effective_tok/s (wall):", round((total_p + total_c) / wall, 1))
    print("generation_tok/s (wall):", round(total_c / wall, 1))
if sum_call > 0:
    print("avg prompt tok/s per call:", round(total_p / sum_call, 1))
    print("avg gen tok/s per call:", round(total_c / sum_call, 1))
for c in calls[:5]:
    print(os.path.basename(os.path.dirname(c["path"])), c["prompt"], c["completion"], c["elapsed"])
