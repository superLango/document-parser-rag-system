# -*- coding: utf-8 -*-
"""Generic matrix/continuation guards for paike_05-type tables."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''GRADE_RE = re.compile(r"^\\d{2,4}[A-Za-z]{0,3}$|^[A-Z]{2,5}[- ]?\\d")
TEMP_RE = re.compile(r"^(室温|常温|低温|-?\\d+(?:\\.\\d+)?\\s*(?:°C|℃))$")
THICK_RE = re.compile(r"(\\d+\\s*mm|^[<>≤≥].*mm|厚度)")
ANALYSIS_RE = re.compile(r"(熔炼|成品|分析)")


def matrix_column_attrs(plan, tables):
    """Derive per-column attrs (grade/temperature/thickness/analysis) from header paths."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col", -1)): str(c.get("header_path") or "")
                 for c in (meta.get("columns_meta") or [])}
        if not paths:
            continue
        for b in t.get("blocks") or []:
            cols = set(int(c) for c in (b.get("record_columns") or []))
            for it in b.get("item_groups") or []:
                cols.update(int(c) for c in (it.get("cols") or []))
            have = {(int(a.get("col", -1)), a.get("attr_kind")) for a in (b.get("column_attrs") or [])}
            for c in cols:
                levels = [x for x in paths.get(c, "").split("/") if x]
                for lv in levels:
                    lv = lv.strip()
                    if not lv:
                        continue
                    if GRADE_RE.match(lv) and not THICK_RE.search(lv) and (c, "grade") not in have:
                        b.setdefault("column_attrs", []).append(
                            {"col": c, "attr_kind": "grade", "attr_value": lv})
                        have.add((c, "grade"))
                        n += 1
                    elif TEMP_RE.match(lv) and (c, "temperature") not in have:
                        b.setdefault("column_attrs", []).append(
                            {"col": c, "attr_kind": "temperature", "attr_value": lv})
                        have.add((c, "temperature"))
                        n += 1
                    elif THICK_RE.search(lv) and lv not in ("截面厚度",) and (c, "thickness") not in have:
                        b.setdefault("column_attrs", []).append(
                            {"col": c, "attr_kind": "thickness", "attr_value": lv})
                        have.add((c, "thickness"))
                        n += 1
                    elif ANALYSIS_RE.search(lv) and (c, "analysis") not in have:
                        b.setdefault("column_attrs", []).append(
                            {"col": c, "attr_kind": "analysis", "attr_value": lv})
                        have.add((c, "analysis"))
                        n += 1
    return n


def drop_condition_overlap(plan):
    """Condition columns must not overlap record/item columns (they read row cells)."""
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            rec = set(int(c) for c in (b.get("record_columns") or []))
            for it in b.get("item_groups") or []:
                rec.update(int(c) for c in (it.get("cols") or []))
            conds = b.get("condition_columns") or []
            keep = [c for c in conds if int(c.get("col", -1)) not in rec]
            if len(keep) != len(conds):
                n += len(conds) - len(keep)
                b["condition_columns"] = keep
    return n


def fix_matrix_axis(plan, tables):
    """Row-wise performance tables: force axis=item on the leading label column."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col", -1)): str(c.get("header_path") or "")
                 for c in (meta.get("columns_meta") or [])}
        head0 = paths.get(0, "")
        if not re.search(r"(性能|元素|项目|试验项目)", head0):
            continue
        for b in t.get("blocks") or []:
            if (b.get("row_axis") or {}).get("role") in (None, "", "none"):
                b["row_axis"] = {"role": "item", "col": 0, "field": "项目名称"}
                b["item_groups"] = []
                n += 1
    return n


def fix_continuation_rows(plan, tables):
    """Header-less continuation tables: data starts at row 0."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        if int(meta.get("header_rows") or 0) != 0:
            continue
        nrows = int(meta.get("n_rows") or 0)
        for b in t.get("blocks") or []:
            b["data_rows"] = {"from": 0, "to": max(0, nrows - 1)}
            n += 1
    return n


def dedupe_tables(plan):'''
assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)

# call after bending struct in main and repair paths (8-space first)
s = s.replace("""\n        enforce_bending_struct(plan, tables, a.category)\n""",
              """\n        enforce_bending_struct(plan, tables, a.category)\n        fix_matrix_axis(plan, tables)\n        drop_condition_overlap(plan)\n        matrix_column_attrs(plan, tables)\n        fix_continuation_rows(plan, tables)\n""")
s = s.replace("""\n    enforce_bending_struct(plan, tables, a.category)\n""",
              """\n    enforce_bending_struct(plan, tables, a.category)\n    fix_matrix_axis(plan, tables)\n    drop_condition_overlap(plan)\n    matrix_column_attrs(plan, tables)\n    fix_continuation_rows(plan, tables)\n""")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
