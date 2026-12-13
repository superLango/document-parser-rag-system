# -*- coding: utf-8 -*-
"""Follow-up 2: temp scan to data start; bending temp attrs; name cleanup."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
s = io.open(B1, encoding="utf-8").read()

old = '''        _hn = max([int(x) for x in (meta.get("header_rows") or [])] or [0])
        _col_temp = {}
        for c in paths:
            for r in range(0, _hn + 1):'''
new = '''        _starts = [int((b.get("data_rows") or {}).get("from", 3))
                   for b in (t.get("blocks") or [])]
        _dstart = min(_starts) if _starts else 3
        _col_temp = {}
        for c in paths:
            for r in range(0, max(1, min(_dstart, 6))):'''
assert old in s
s = s.replace(old, new, 1)

old = '''            b["column_attrs"] = [a for a in (b.get("column_attrs") or [])
                                 if int(a.get("col", -1)) != int(h["bend_col"])]'''
new = '''            b["column_attrs"] = [a for a in (b.get("column_attrs") or [])
                                 if int(a.get("col", -1)) != int(h["bend_col"])
                                 and not (a.get("attr_kind") == "temperature"
                                          and int(a.get("col", -1)) == int(h["bend_col"]))]'''
assert old in s
s = s.replace(old, new, 1)
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

s6 = io.open(S6, encoding="utf-8").read()
old = '''    s0 = s0.replace("{180}^{ \\\\circ }", "180°").replace("^{\\\\circ}", "°")'''
new = '''    s0 = re.sub(r"\\^\\{[^}]*circ[^}]*\\}", "°", s0)
    s0 = s0.replace("{180}", "180")
    s0 = s0.replace("，", "").rstrip(" ,;；")'''
assert old in s6
s6 = s6.replace(old, new, 1)
io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)
print("patched")
