#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Repair double-encoded (UTF-8 -> GBK mojibake) Python source."""
import sys

p = sys.argv[1]
s = open(p, encoding="utf-8-sig").read()
try:
    fixed = s.encode("gbk").decode("utf-8")
except Exception as e:
    print("gbk repair failed:", e)
    fixed = s.encode("gbk", errors="replace").decode("utf-8", errors="replace")
    print("used replace fallback")
open(p, "w", encoding="utf-8", newline="\n").write(fixed)
print("repaired", len(s), "->", len(fixed))
