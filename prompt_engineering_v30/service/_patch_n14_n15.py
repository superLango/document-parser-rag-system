# -*- coding: utf-8 -*-
"""N14/N15: level-column hint + rules-driven record_filters (高温拉伸 室温行)."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
RULES = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\s5_b1_tableplan\config\rules.yaml"

s = io.open(B1, encoding="utf-8").read()

# 1) level column detection inside fix_axis_conditions (needs tables)
s = s.replace("def fix_axis_conditions(plan):", "def fix_axis_conditions(plan, tables=None):")
old = '''                b["condition_columns"] = conds
                b["row_axis"] = {"role": "none", "col": -1, "field": ""}
    return n'''
new = '''                b["condition_columns"] = conds
                b["row_axis"] = {"role": "none", "col": -1, "field": ""}
    # level/grade columns present in header but not mapped -> condition
    tmap = {t.get("table_id"): t for t in (tables or [])}
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        lv = [(int(c.get("col")), str(c.get("leaf") or ""))
              for c in (meta.get("columns_meta") or [])
              if any(k in str(c.get("leaf") or "") for k in ("级别", "等级"))]
        if not lv:
            continue
        for b in t.get("blocks") or []:
            conds = b.get("condition_columns") or []
            have = {int(c.get("col", -1)) for c in conds}
            for col, leaf in lv:
                if col not in have:
                    conds.append({"col": col, "name": leaf})
            b["condition_columns"] = conds
    return n'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace("fix_axis_conditions(plan)", "fix_axis_conditions(plan, tables)")

# 2) record_filters from rules
FN = '''def apply_record_filters(plan, category):
    """rules.exclude_values -> block.record_filters (S6 drops matching records)."""
    ex = category_rules(category).get("exclude_values") or {}
    if not ex:
        return 0
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            b["record_filters"] = {str(k): [str(x) for x in (v or [])] for k, v in ex.items()}
            n += 1
    return n


def dedupe_tables(plan):'''
assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""    normalize_structure_fields(plan)""",
              """    normalize_structure_fields(plan)
    apply_record_filters(plan, a.category)""")
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

# 3) S6: record_filters check
s6 = io.open(S6, encoding="utf-8").read()
OLD = '''    def split_grade(rec):'''
NEW = '''    def passes(rec):
        for k, vals in (block.get("record_filters") or {}).items():
            if str(rec.get(k) or "") in [str(v) for v in (vals or [])]:
                return False
        return True

    def split_grade(rec):'''
assert OLD in s6
s6 = s6.replace(OLD, NEW, 1)
s6 = s6.replace("                    apply_row_op(rec, r)\n                    out.append(rec)",
                "                    apply_row_op(rec, r)\n                    if passes(rec):\n                        out.append(rec)")
s6 = s6.replace("                apply_row_op(rec, r)\n                out.append(rec)",
                "                apply_row_op(rec, r)\n                if passes(rec):\n                    out.append(rec)")
s6 = s6.replace("                apply_row_op(rec, r)\n                    out.append(rec)",
                "                apply_row_op(rec, r)\n                    if passes(rec):\n                        out.append(rec)")
io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)

# 4) rules: 高温拉伸 exclude 室温
r = io.open(RULES, encoding="utf-8").read()
old = '''    forbid: ["室温行", "把逐行变化的试验温度写成 column_attrs", "持久/蠕变列（σ/τ）", "冲击列（AK/KV）", "把持久性能的试验应力/试验时间写进 condition_columns"]'''
new = '''    forbid: ["室温行", "把逐行变化的试验温度写成 column_attrs", "持久/蠕变列（σ/τ）", "冲击列（AK/KV）", "把持久性能的试验应力/试验时间写进 condition_columns"]
    exclude_values: {试验温度: ["室温", "常温"]}'''
assert old in r
r = r.replace(old, new, 1)
io.open(RULES, "w", encoding="utf-8", newline="\n").write(r)
print("patched")
