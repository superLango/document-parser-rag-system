#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Make repair opt-in (default off) in S4/B1/B2 runners: invalid output -> no extra call."""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ["run_s4_one.py", "run_s5_b1_one.py", "run_s5_b2_one.py"]

for name in FILES:
    p = os.path.join(ROOT, "scripts", name)
    s = io.open(p, encoding="utf-8").read()
    if "--repair" not in s:
        s = s.replace("    a = ap.parse_args()",
                      '    ap.add_argument("--repair", type=int, default=0,\n'
                      '                    help="1=validation failure triggers one repair call")\n'
                      "    a = ap.parse_args()", 1)
    # guard every repair block
    s = s.replace("    if errs:\n", '    if errs and getattr(a, "repair", 0):\n')
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("patched", name, "repair-guard", s.count('getattr(a, "repair", 0)'))
