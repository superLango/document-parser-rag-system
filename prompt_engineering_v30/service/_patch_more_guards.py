# -*- coding: utf-8 -*-
"""More generic guards: duplicate blocks, value-like conditions, continuation attrs."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''def dedupe_blocks(plan):
    n = 0
    for t in (plan or {}).get("tables") or []:
        seen, keep = set(), []
        for b in t.get("blocks") or []:
            sig = json.dumps({k: b.get(k) for k in
                              ("row_axis", "record_columns", "item_groups",
                               "condition_columns", "data_rows")},
                             ensure_ascii=False, sort_keys=True)
            if sig in seen:
                n += 1
                continue
            seen.add(sig)
            keep.append(b)
        t["blocks"] = keep
    return n


def drop_value_like_conditions(plan, tables):
    """Conditions read row cells; a condition column whose cells are values is a record column."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        grid = parse_grid(meta.get("grid_text") or "")
        if not grid:
            continue
        for b in t.get("blocks") or []:
            dr = b.get("data_rows") or {}
            try:
                frm = int(dr.get("from", 0))
                to = int(dr.get("to", 0))
            except Exception:
                continue
            rows = range(frm, to + 1)
            keep = []
            for cd in b.get("condition_columns") or []:
                c = int(cd.get("col", -1))
                vals = [grid.get((r, c), "") for r in rows]
                vals = [v for v in vals if str(v).strip()]
                nums = sum(1 for v in vals if re.match(r"^[<>≤≥±~～]?\\s*\\d", str(v).strip()))
                if vals and nums >= max(1, len(vals) // 2):
                    n += 1
                    continue
                keep.append(cd)
            b["condition_columns"] = keep
    return n


def inherit_continuation_attrs(plan, tables):
    """Header-less continuation table inherits column attrs from the previous same-width table."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    prev = None
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        hn = int(meta.get("header_rows") or 0)
        ncols = int(meta.get("n_cols") or 0)
        if hn > 0:
            prev = (ncols, t)
            continue
        if not prev or prev[0] != ncols:
            continue
        src = {}
        for b in prev[1].get("blocks") or []:
            for a in b.get("column_attrs") or []:
                src[(int(a.get("col", -1)), a.get("attr_kind"))] = a.get("attr_value")
        for b in t.get("blocks") or []:
            have = {(int(a.get("col", -1)), a.get("attr_kind")) for a in (b.get("column_attrs") or [])}
            for (c, kind), val in src.items():
                if (c, kind) not in have:
                    b.setdefault("column_attrs", []).append(
                        {"col": c, "attr_kind": kind, "attr_value": val})
                    n += 1
    return n


def dedupe_tables(plan):'''
assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)

s = s.replace("""\n        fix_data_rows(plan, tables)\n""",
              """\n        fix_data_rows(plan, tables)\n        dedupe_blocks(plan)\n        drop_value_like_conditions(plan, tables)\n        inherit_continuation_attrs(plan, tables)\n""")
s = s.replace("""\n    fix_data_rows(plan, tables)\n""",
              """\n    fix_data_rows(plan, tables)\n    dedupe_blocks(plan)\n    drop_value_like_conditions(plan, tables)\n    inherit_continuation_attrs(plan, tables)\n""")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
