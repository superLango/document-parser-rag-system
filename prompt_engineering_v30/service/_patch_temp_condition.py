# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''def fix_temperature_condition(plan, tables, category):
    if not any(k in category for k in ("持久", "蠕变")):
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        tcols = [int(c.get("col")) for c in (meta.get("columns_meta") or [])
                 if "试验温度" in (c.get("header_path") or "")]
        if not tcols:
            continue
        for b in t.get("blocks") or []:
            items = b.get("item_groups") or []
            kept = [it for it in items if "试验温度" not in (it.get("name") or "")]
            if len(kept) != len(items):
                b["item_groups"] = kept
                n += 1
            conds = b.get("condition_columns") or []
            have = {int(c.get("col", -1)) for c in conds}
            for c in tcols:
                if c not in have:
                    conds.append({"col": c, "name": "试验温度"})
            b["condition_columns"] = conds
    return n


def dedupe_tables(plan):'''

assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""    dedupe_tables(plan)
    enforce_matrix(plan)""", """    dedupe_tables(plan)
    enforce_matrix(plan)
    fix_temperature_condition(plan, tables, a.category)""")
s = s.replace("""        dedupe_tables(plan)
        enforce_matrix(plan)""", """        dedupe_tables(plan)
        enforce_matrix(plan)
        fix_temperature_condition(plan, tables, a.category)""")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
