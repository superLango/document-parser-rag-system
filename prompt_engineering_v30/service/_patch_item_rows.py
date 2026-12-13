# -*- coding: utf-8 -*-
"""N11: enforce item_row_hint (item rows x condition columns)."""
import io
import re

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(B1, encoding="utf-8").read()

FN = '''def enforce_item_rows(plan, tables):
    """item_row_hint: first column = item labels, other columns = conditions."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("item_row_hint")
        if not h:
            continue
        for b in t.get("blocks") or []:
            b["row_axis"] = {"role": "item", "col": int(h["row_axis_col"]), "field": "项目名称"}
            b["record_columns"] = [int(c) for c in h["record_columns"]]
            b["item_groups"] = []
            attrs = b.get("column_attrs") or []
            have = {(int(a.get("col", -1)), a.get("attr_kind")) for a in attrs}
            for col, label in (h.get("column_levels") or {}).items():
                m = re.search(r"(-?\\d+(?:\\.\\d+)?)\\s*[°℃]", str(label or ""))
                if m and (int(col), "temperature") not in have:
                    attrs.append({"col": int(col), "attr_kind": "temperature",
                                  "attr_value": m.group(1) + "°C"})
                elif "室温" in str(label or "") and (int(col), "temperature") not in have:
                    attrs.append({"col": int(col), "attr_kind": "temperature", "attr_value": "室温"})
                elif label and (int(col), "level") not in have:
                    attrs.append({"col": int(col), "attr_kind": "level", "attr_value": str(label)})
            b["column_attrs"] = attrs
            n += 1
    return n


def dedupe_tables(plan):'''

assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""    dedupe_tables(plan)
    enforce_matrix(plan)""",
              """    dedupe_tables(plan)
    enforce_matrix(plan)
    enforce_item_rows(plan, tables)""")
s = s.replace("""        dedupe_tables(plan)
        enforce_matrix(plan)""",
              """        dedupe_tables(plan)
        enforce_matrix(plan)
        enforce_item_rows(plan, tables)""")
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
