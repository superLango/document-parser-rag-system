# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''def rename_conditions(plan, tables):
    """尺寸厚度 条件列若表头是毛坯尺寸 -> 试样毛坯尺寸（避免与厚度子行混淆）。"""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col")): (c.get("header_path") or "") for c in (meta.get("columns_meta") or [])}
        for b in t.get("blocks") or []:
            for cd in b.get("condition_columns") or []:
                try:
                    col = int(cd.get("col", -1))
                except Exception:
                    continue
                if cd.get("name") == "尺寸厚度" and "毛坯" in (paths.get(col) or ""):
                    cd["name"] = "试样毛坯尺寸"
                    n += 1
    return n


def dedupe_tables(plan):'''

assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""    drop_wrong_hardness_cols(plan, tables, a.category)""",
              """    drop_wrong_hardness_cols(plan, tables, a.category)
    rename_conditions(plan, tables)""")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
