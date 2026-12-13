# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
s = io.open(P, encoding="utf-8").read()
old = '''        elif axis.get("role") == "direction":
            base["取样方向"] = cell(rows, r, int(axis.get("col", 0)))'''
new = '''        elif axis.get("role") == "direction":
            base["取样方向"] = cell(rows, r, int(axis.get("col", 0)))
        _gv = str(base.get("材料牌号") or "")
        if _gv and (len(_gv) > 28 or any(p in _gv for p in ("。", "；"))):
            continue'''
assert old in s
s = s.replace(old, new, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
