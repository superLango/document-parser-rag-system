# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''def drop_wrong_hardness_cols(plan, tables, category):
    """布氏硬度 only HBW/HBS; 洛氏硬度 only HRC/HRB/HRA."""
    keys = {"布氏硬度": ("HRC", "HRB", "HRA", "洛氏"),
            "洛氏硬度": ("HBW", "HBS", "布氏")}.get(category)
    if not keys:
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        bad = {int(c.get("col")) for c in (meta.get("columns_meta") or [])
               if any(k in (c.get("header_path") or "") for k in keys)}
        if not bad:
            continue
        for b in t.get("blocks") or []:
            kept = []
            for it in b.get("item_groups") or []:
                cols = [c for c in (it.get("cols") or []) if int(c) not in bad]
                if not cols:
                    n += 1
                    continue
                it["cols"] = cols
                kept.append(it)
            b["item_groups"] = kept
            if b.get("record_columns"):
                b["record_columns"] = [c for c in b["record_columns"] if int(c) not in bad]
    return n


def dedupe_tables(plan):'''

assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""    enforce_subrows(plan, tables)
    fix_temperature_condition(plan, tables, a.category)""",
              """    enforce_subrows(plan, tables)
    drop_wrong_hardness_cols(plan, tables, a.category)
    fix_temperature_condition(plan, tables, a.category)""")
s = s.replace("""        enforce_subrows(plan, tables)
        fix_temperature_condition(plan, tables, a.category)""",
              """        enforce_subrows(plan, tables)
        drop_wrong_hardness_cols(plan, tables, a.category)
        fix_temperature_condition(plan, tables, a.category)""")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
