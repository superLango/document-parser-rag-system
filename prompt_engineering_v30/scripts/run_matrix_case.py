#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run S6 on the matrix example plan and print records."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
EX = os.path.join(ROOT, "s5_b1_tableplan", "examples_matrix.json")
PLAN = os.path.join(ROOT, "eval", "reports", "matrix_plan.json")
OUT = os.path.join(ROOT, "eval", "reports", "s6_matrix_final.json")

o = json.load(open(EX, encoding="utf-8"))
json.dump({"plan": o["expected"]}, open(PLAN, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "run_s6_min.py"),
                "--doc", "d026/input", "--category", "化学成分",
                "--index", os.path.join(REPO, "V2", "data", "b1_manual_253_v1", "docs"),
                "--plan", PLAN, "--out", OUT], check=False)

r = json.load(open(OUT, encoding="utf-8"))
print("count", r["count"], "expected", r["expected_max"], "sanity", r["sanity_ok"])
for rec in r["records"][:10]:
    print({k: v for k, v in rec.items() if not k.startswith("_")})
