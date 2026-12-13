# -*- coding: utf-8 -*-
"""Operator words + single-value upper-limit default operator."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
s = io.open(B1, encoding="utf-8").read()

# 1) detect "single value = upper limit" note in table grid
HELP = '''def upper_limit_hint(grid, hn, nrows):
    """Table note: 单个数值为上限值 / 单个值均为最大值 -> default operator <=."""
    txt = " ".join(grid.get((r, c), "") for r in range(0, min(nrows, 4)) for c in range(0, 12))
    if re.search(r"单个(数值|值)?[^。；]{0,12}(上限|最大)|单个值均为(上限|最大)|表中单个数值", txt):
        return {"default_operator": "≤"}
    return None


def subrow_hint(grid, hn, nrows, ncols):'''
assert "def subrow_hint(grid, hn, nrows, ncols):" in s
s = s.replace("def subrow_hint(grid, hn, nrows, ncols):", HELP, 1)

s = s.replace('''                    "bending_hint": bending_hint(hp, ncols),''',
              '''                    "bending_hint": bending_hint(hp, ncols),
                    "upper_limit_hint": upper_limit_hint(grid, hn, nrows),''')

# enforce default operator
FN = '''def enforce_upper_limit(plan, tables):
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("upper_limit_hint")
        if not h:
            continue
        for b in t.get("blocks") or []:
            b["default_operator"] = h.get("default_operator") or "≤"
            n += 1
    return n


def dedupe_tables(plan):'''
assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""    enforce_bending(plan, tables)""",
              """    enforce_bending(plan, tables)
    enforce_upper_limit(plan, tables)""")
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

# S6: operator words + default operator
s6 = io.open(S6, encoding="utf-8").read()
old = '''        op = (row_ops.get(r) or "").strip().lower()
        op = {">=": "≥", "<=": "≤", "ge": "≥", "le": "≤", "gt": ">", "lt": "<"}.get(op, op)'''
new = '''        op = (row_ops.get(r) or "").strip().lower()
        op = {">=": "≥", "<=": "≤", "ge": "≥", "le": "≤", "gt": ">", "lt": "<",
              "not_more_than": "≤", "not_greater_than": "≤", "no_more_than": "≤",
              "at_most": "≤", "max": "≤",
              "not_less_than": "≥", "no_less_than": "≥", "at_least": "≥",
              "min": "≥"}.get(op, op)'''
assert old in s6
s6 = s6.replace(old, new, 1)

old = '''    for a, b in (("不大于", "≤"), ("不小于", "≥"), ("不超过", "≤"), ("不低于", "≥"),'''
new = '''    val = re.sub(r"^(not_more_than|not_greater_than|no_more_than|at_most|max)\\\\s*", "≤", val, flags=re.I)
    val = re.sub(r"^(not_less_than|no_less_than|at_least|min)\\\\s*", "≥", val, flags=re.I)
    _dop = str(block.get("default_operator") or "")
    if _dop and re.match(r"^\\\\s*\\\\d+(\\\\.\\\\d+)?$", val):
        val = _dop + val
    for a, b in (("不大于", "≤"), ("不小于", "≥"), ("不超过", "≤"), ("不低于", "≥"),'''
assert old in s6
s6 = s6.replace(old, new, 1)
io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)
print("patched")
