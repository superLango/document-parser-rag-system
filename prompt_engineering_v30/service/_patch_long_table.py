# -*- coding: utf-8 -*-
"""R42: long-format table (row=performance, columns=conditions/values) support."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(B1, encoding="utf-8").read()

FN = '''PERF_RE = re.compile(r"(R_?m|R_?p|R_?e|R_?p0|A\\s*%?|Z\\s*%?|KU|KV|HRC|HBW?|\\u03c3|\\u03b4|\\u03c8)", re.I)
COND_WORDS = ("温度", "检验", "厚度", "方向", "状态", "级别", "组别")


def long_table_hint(grid, hn, nrows, ncols, hp):
    """Row = performance name, columns = conditions + value columns."""
    if ncols < 3 or ncols > 12:
        return None
    paths = ["/".join(str(x) for x in (hp[i] if i < len(hp) else [])) for i in range(ncols)]
    data_rows = list(range(hn, nrows))
    if len(data_rows) < 2:
        return None
    item_col = None
    best = 0
    for c in range(ncols):
        vals = [grid.get((r, c), "").strip() for r in data_rows]
        vals = [v for v in vals if v]
        if not vals:
            continue
        hits = sum(1 for v in vals if PERF_RE.search(v))
        if hits >= 2 and len(set(vals)) >= 2 and hits > best:
            item_col, best = c, hits
    if item_col is None:
        return None
    cond_cols, value_cols = [], []
    for c in range(ncols):
        if c == item_col:
            continue
        vals = [grid.get((r, c), "").strip() for r in data_rows]
        vals = [v for v in vals if v]
        if not vals:
            continue
        if any(w in paths[c] for w in COND_WORDS):
            cond_cols.append(c)
            continue
        nums = sum(1 for v in vals if re.match(r"^[<>\\u2264\\u2265\\u00b1]?\\s*\\d", v)
                   or re.search(r"\\d\\s*[~-]\\s*\\d", v))
        if nums >= max(1, len(vals) * 0.6):
            value_cols.append(c)
    if not value_cols:
        return None
    levels = {}
    for c in value_cols:
        leaf = (hp[c][-1] if c < len(hp) and hp[c] else "")
        levels[str(c)] = str(leaf)
    return {"item_col": item_col, "record_columns": value_cols,
            "condition_cols": cond_cols, "column_levels": levels}


def enforce_long_table(plan, tables):
    """long_table_hint: matrix orientation with row_axis=item(performance column)."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("long_table_hint")
        if not h:
            continue
        t["orientation"] = "matrix"
        for b in t.get("blocks") or []:
            b["row_axis"] = {"role": "item", "col": int(h["item_col"]), "field": "项目名称"}
            b["record_columns"] = [int(c) for c in h["record_columns"]]
            b["item_groups"] = []
            conds = b.get("condition_columns") or []
            have = {int(c.get("col", -1)) for c in conds}
            for c in h.get("condition_cols") or []:
                if int(c) not in have:
                    name = "试验温度" if "温度" in str((h.get("column_levels") or {})) else ""
                    conds.append({"col": int(c), "name": name or "条件"})
            b["condition_columns"] = conds
            attrs = b.get("column_attrs") or []
            havea = {(int(a.get("col", -1)), a.get("attr_kind")) for a in attrs}
            for col, label in (h.get("column_levels") or {}).items():
                label = str(label or "")
                if "纵向" in label and (int(col), "direction") not in havea:
                    attrs.append({"col": int(col), "attr_kind": "direction", "attr_value": "纵向"})
                elif "横向" in label and (int(col), "direction") not in havea:
                    attrs.append({"col": int(col), "attr_kind": "direction", "attr_value": "横向"})
                elif label and (int(col), "level") not in havea:
                    attrs.append({"col": int(col), "attr_kind": "level", "attr_value": label})
            b["column_attrs"] = attrs
            n += 1
    return n


def dedupe_tables(plan):'''

assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace('''                    "item_row_hint": item_row_hint(grid, hn, nrows, ncols, hp),''',
              '''                    "item_row_hint": item_row_hint(grid, hn, nrows, ncols, hp),
                    "long_table_hint": long_table_hint(grid, hn, nrows, ncols, hp),''')
s = s.replace("""    enforce_item_rows(plan, tables)""",
              """    enforce_item_rows(plan, tables)
    enforce_long_table(plan, tables)""")
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
