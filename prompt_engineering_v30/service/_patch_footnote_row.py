# -*- coding: utf-8 -*-
"""Skip footnote rows in matrix branch (long/non-grade axis label)."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
s = io.open(P, encoding="utf-8").read()
old = '''                name = cell(rows, r, int(axis.get("col", 0)))'''
new = '''                name = cell(rows, r, int(axis.get("col", 0)))
                if len(str(name)) > 28 or any(p in str(name) for p in ("。", "；", "，,")):
                    continue'''
assert old in s
s = s.replace(old, new, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
