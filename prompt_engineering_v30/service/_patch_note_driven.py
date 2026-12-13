# -*- coding: utf-8 -*-
"""Remove document-specific single-value assumption; note-driven only."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(B1, encoding="utf-8").read()

# 1) drop enforce_single_value_operator (function + calls)
old_fn = '''def enforce_single_value_operator(plan, category):
    """Chemistry: bare single values are upper limits (rules.single_value_operator)."""
    op = category_rules(category).get("single_value_operator")
    if not op:
        return 0
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            b.setdefault("default_operator", op)
            n += 1
    return n


'''
assert old_fn in s
s = s.replace(old_fn, "", 1)
s = s.replace("    enforce_single_value_operator(plan, a.category)\n", "")
s = s.replace("        enforce_single_value_operator(plan, a.category)\n", "")

# 2) upper_limit_hint: explicit note only, parse direction, scan whole grid
old = '''def upper_limit_hint(grid, hn, nrows):
    """Table note: 单个数值为上限值 / 单个值均为最大值 -> default operator <=."""
    txt = " ".join(grid.get((r, c), "") for r in range(0, min(nrows, 4)) for c in range(0, 12))
    if re.search(r"单个(数值|值)?[^。；]{0,12}(上限|最大)|单个值均为(上限|最大)|表中单个数值", txt):
        return {"default_operator": "≤"}
    return None'''
new = '''def upper_limit_hint(grid, hn, nrows):
    """Explicit table note: single values are upper/lower limits."""
    txt = " ".join(grid.get((r, c), "") for r in range(0, nrows) for c in range(0, 20))
    if not re.search(r"单个(数值|值)", txt):
        return None
    if re.search(r"单个(数值|值)[^。；]{0,20}(上限|最大)|单个值均为(上限|最大)", txt):
        return {"default_operator": "≤"}
    if re.search(r"单个(数值|值)[^。；]{0,20}(下限|最小)|单个值均为(下限|最小)", txt):
        return {"default_operator": "≥"}
    return None'''
assert old in s
s = s.replace(old, new, 1)

# 3) global op from s4_notes: parse direction, do not assume <=
old = '''    _glob_op = "≤" if (a.category == "化学成分" and re.search(
            r"单个(数值|值)?[^。；]{0,16}(上限|最大)|单个值均为(上限|最大)", s4_notes)) else ""'''
new = '''    _glob_op = ""
    if a.category == "化学成分" and re.search(r"单个(数值|值)", s4_notes):
        if re.search(r"单个(数值|值)[^。；]{0,20}(上限|最大)", s4_notes):
            _glob_op = "≤"
        elif re.search(r"单个(数值|值)[^。；]{0,20}(下限|最小)", s4_notes):
            _glob_op = "≥"'''
assert old in s
s = s.replace(old, new, 1)

# 4) gap when single numeric values exist but note is absent
old = '''    _planned = {t.get("table_id") for t in (plan.get("tables") or [])}'''
new = '''    for _t in (plan.get("tables") or []):
        _meta = next((x for x in tables if x.get("table_id") == _t.get("table_id")), None)
        if not _meta or any(b.get("default_operator") for b in (_t.get("blocks") or [])):
            continue
        _g = parse_grid(_meta.get("grid_text") or "")
        _bare = any(re.match(r"^\\d+(\\.\\d+)?$", v) for v in _g.values())
        if _bare:
            plan.setdefault("gaps", []).append(
                {"table_id": _t.get("table_id"),
                 "reason": "单值语义未标注（上限/下限/精确），按原值保留"})
    _planned = {t.get("table_id") for t in (plan.get("tables") or [])}'''
assert old in s
s = s.replace(old, new, 1)
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

# 5) rules.yaml: remove single_value_operator
R = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\s5_b1_tableplan\config\rules.yaml"
r = io.open(R, encoding="utf-8").read()
r = r.replace('    single_value_operator: "≤"\n', "")
io.open(R, "w", encoding="utf-8", newline="\n").write(r)

# 6) S6 clean_name: generic latex cleanup
S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
s6 = io.open(S6, encoding="utf-8").read()
old = '''    s0 = re.sub(r"\\^\\{[^}]*circ[^}]*\\}", "°", s0)
    s0 = s0.replace("{180}", "180")'''
new = '''    s0 = re.sub(r"\\^\\{\\s*\\\\?circ\\s*\\}", "°", s0)
    s0 = re.sub(r"\\^\\{([^{}]*)\\}", r"\\1", s0)
    s0 = re.sub(r"\\{([^{}]*)\\}", r"\\1", s0)'''
assert old in s6
s6 = s6.replace(old, new, 1)
io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)
print("patched")
