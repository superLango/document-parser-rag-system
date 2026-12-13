# -*- coding: utf-8 -*-
"""Follow-up: temp scope from grid, header temp regex, name cleanup."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
s = io.open(B1, encoding="utf-8").read()

# A) temperature scope: read temps from header area of grid_text
old = '''        drop = set()
        for c, p in paths.items():
            my = re.search(r"(-?\\d+(?:\\.\\d+)?)\\s*[°℃]", p)
            room = ("室温" in p or "常温" in p)
            temp = float(my.group(1)) if my else (25.0 if room else None)'''
new = '''        drop = set()
        _grid = parse_grid(meta.get("grid_text") or "")
        _hn = max([int(x) for x in (meta.get("header_rows") or [])] or [0])
        _col_temp = {}
        for c in paths:
            for r in range(0, _hn + 1):
                v = _grid.get((r, c), "")
                mm = re.search(r"(-?\\d+(?:\\.\\d+)?)\\s*(?:°C|℃)", v)
                if mm:
                    _col_temp[c] = float(mm.group(1))
                    break
                if "室温" in v or "常温" in v:
                    _col_temp[c] = 25.0
                    break
        for c, p in paths.items():
            my = re.search(r"(-?\\d+(?:\\.\\d+)?)\\s*(?:°C|℃)", p)
            room = ("室温" in p or "常温" in p)
            temp = _col_temp.get(c)
            if temp is None:
                temp = float(my.group(1)) if my else (25.0 if room else None)'''
assert old in s
s = s.replace(old, new, 1)

# B) header temperature regex: require °C/℃ (not bare °)
s = s.replace('''m = re.search(r"(-?\\d+(?:\\.\\d+)?)\\s*[°℃]\\s*C?", label)''',
              '''m = re.search(r"(-?\\d+(?:\\.\\d+)?)\\s*(?:°C|℃)", label)''')
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

# C) S6 name cleanup
s6 = io.open(S6, encoding="utf-8").read()
HELP = '''def clean_name(v):
    s0 = str(v or "").strip()
    s0 = s0.replace("{180}^{ \\\\circ }", "180°").replace("^{\\\\circ}", "°")
    s0 = re.sub(r",\\s*(MPa|%|mm)?$", "", s0).strip()
    s0 = re.sub(r"\\s*(MPa|%)\\s*$", "", s0).strip()
    s0 = s0.replace("(0.2%偏移量)", "(Rp0.2)")
    return s0


def cell(rows, r, c):'''
assert "def cell(rows, r, c):" in s6
s6 = s6.replace("def cell(rows, r, c):", HELP, 1)
s6 = s6.replace('''        rec["_table"] = table_id''', '''        if rec.get("项目名称"):
            rec["项目名称"] = clean_name(rec.get("项目名称"))
        rec["_table"] = table_id''')
s6 = s6.replace('''                rec["_table"] = table_id''', '''                if rec.get("项目名称"):
                    rec["项目名称"] = clean_name(rec.get("项目名称"))
                rec["_table"] = table_id''')
io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)
print("patched")
