#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Switch matrix draft from columns[].item_type to condition_columns."""
import json

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\s5_b1_tableplan\examples_matrix.json"
o = json.load(open(P, encoding="utf-8"))
b = o["expected"]["tables"][0]["blocks"][0]
for c in b.get("columns") or []:
    c.pop("item_type", None)
b["condition_columns"] = [{"col": c, "name": "分析类型"} for c in (1, 2, 3, 4)]
json.dump(o, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("condition_columns", b["condition_columns"])
print("item_type left", any(c.get("item_type") for c in b["columns"]))
