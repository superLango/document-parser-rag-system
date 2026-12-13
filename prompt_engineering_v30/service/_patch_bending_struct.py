# -*- coding: utf-8 -*-
"""Bending: structural detection (degree header + D=..a value), not wording."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''def enforce_bending_struct(plan, tables, category):
    """弯曲: 角度列表头含"°"且该列值形如 D=2a/合格 -> 牌号行轴 + 角度列值。"""
    if category != "弯曲":
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        hp = meta.get("header_paths") or []
        grid = parse_grid(meta.get("grid_text") or "")
        if not grid:
            continue
        ncols = max([c for (_, c) in grid] or [0]) + 1
        grade_col = next((i for i in range(ncols)
                          if any(k in "/".join(str(x) for x in (hp[i] if i < len(hp) else []))
                                 for k in ("牌号", "钢号", "型号"))), None)
        if grade_col is None:
            grade_col = 0
        best = None
        for c in range(ncols):
            leaf = "/".join(str(x) for x in (hp[c] if c < len(hp) else []))
            if "°" not in leaf:
                continue
            vals = [grid.get((r, c), "") for r in range(0, max(r for (r, _) in grid) + 1)]
            if any(re.match(r"^D\\s*=\\s*\\d+\\s*a$", str(v).strip(), re.I) or "合格" in str(v) for v in vals):
                best = c
                break
        if best is None:
            continue
        for b in t.get("blocks") or []:
            b["row_axis"] = {"role": "grade", "col": int(grade_col), "field": "材料牌号"}
            b["record_columns"] = [int(best)]
            b["item_groups"] = [{"name": str((hp[best] or [""])[-1] if best < len(hp) else "弯曲"),
                                 "cols": [int(best)]}]
            b["column_attrs"] = [a for a in (b.get("column_attrs") or [])
                                 if int(a.get("col", -1)) != int(best)]
        n += 1
    return n


def dedupe_tables(plan):'''
assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""        enforce_long_table(plan, tables)\n""",
              """        enforce_long_table(plan, tables)\n        enforce_bending_struct(plan, tables, a.category)\n""")
s = s.replace("""    enforce_long_table(plan, tables)\n""",
              """    enforce_long_table(plan, tables)\n    enforce_bending_struct(plan, tables, a.category)\n""")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
