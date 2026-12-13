# -*- coding: utf-8 -*-
"""Add thickness sub-row support (B1 hint/enforce + S6 condition guard)."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"

s = io.open(B1, encoding="utf-8").read()

HELPER = '''def subrow_hint(grid, hn, nrows, ncols):
    """Left column holds S<=x mm sub-row labels, right column holds values."""
    for c in range(1, ncols - 1):
        labels = [grid.get((r, c), "") for r in range(hn, nrows)]
        n = sum(1 for v in labels
                if re.match(r"^\\s*S\\s*[≤<≥>]", str(v or "")) or ("mm" in str(v or "") and "S" in str(v or "")))
        if n < 2:
            continue
        vals = [grid.get((r, c + 1), "") for r in range(hn, nrows)]
        nums = sum(1 for v in vals if re.match(r"^\\s*[≥≤<>]?\\s*\\d+(\\.\\d+)?", str(v or "")))
        if nums >= 2:
            return {"label_col": c, "value_col": c + 1}
    return None


def enforce_subrows(plan, tables):
    hints = {t.get("table_id"): t.get("subrow_hint") for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = hints.get(t.get("table_id"))
        if not h:
            continue
        lab, val = int(h["label_col"]), int(h["value_col"])
        for b in t.get("blocks") or []:
            for it in b.get("item_groups") or []:
                cols = [c for c in (it.get("cols") or []) if int(c) != lab]
                if cols and cols != it.get("cols"):
                    it["cols"] = cols
                    n += 1
            conds = b.get("condition_columns") or []
            if not any(int(c.get("col", -1)) == lab for c in conds):
                conds.append({"col": lab, "name": "尺寸厚度"})
            b["condition_columns"] = conds
    return n


def dedupe_tables(plan):'''

assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", HELPER, 1)
s = s.replace('''                    "matrix_hint": matrix_grade_hint(grid, hn, nrows, ncols, hp)
                                   or matrix_hint(grid, hn, nrows, ncols, hp),''',
              '''                    "matrix_hint": matrix_grade_hint(grid, hn, nrows, ncols, hp)
                                   or matrix_hint(grid, hn, nrows, ncols, hp),
                    "subrow_hint": subrow_hint(grid, hn, nrows, ncols),''')
s = s.replace("""    enforce_matrix(plan)
    fix_temperature_condition(plan, tables, a.category)""",
              """    enforce_matrix(plan)
    enforce_subrows(plan, tables)
    fix_temperature_condition(plan, tables, a.category)""")
s = s.replace("""        enforce_matrix(plan)
        fix_temperature_condition(plan, tables, a.category)""",
              """        enforce_matrix(plan)
        enforce_subrows(plan, tables)
        fix_temperature_condition(plan, tables, a.category)""")
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

s6 = io.open(S6, encoding="utf-8").read()
old = '''                        cval = clean_val(cell(rows, r, ccol), block)
                        if cval:'''
new = '''                        cval = clean_val(cell(rows, r, ccol), block)
                        if cname == "尺寸厚度" and cval and not re.search(r"[≤<≥>]|mm", cval):
                            cval = ""
                        if cval:'''
assert old in s6
s6 = s6.replace(old, new, 1)
io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)
print("patched")
