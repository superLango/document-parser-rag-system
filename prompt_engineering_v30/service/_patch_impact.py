# -*- coding: utf-8 -*-
"""Header-embedded temperature for impact categories + impact item vocab."""
import io
import json
import re

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
ITEMS = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\s3_categories\category_items.json"

s = io.open(B1, encoding="utf-8").read()
FN = '''def enrich_header_temperature(plan, tables, category):
    """KV2 (0°C) 这类表头内嵌温度 -> column_attrs(temperature)，冲击类专用。"""
    if "冲击" not in category:
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col")): (c.get("header_path") or "") for c in (meta.get("columns_meta") or [])}
        for b in t.get("blocks") or []:
            attrs = b.get("column_attrs") or []
            have = {(int(a.get("col", -1)), a.get("attr_kind")) for a in attrs}
            for it in b.get("item_groups") or []:
                for c in it.get("cols") or []:
                    c = int(c)
                    if (c, "temperature") in have:
                        continue
                    m = re.search(r"(-?\\d+(?:\\.\\d+)?)\\s*[°℃]\\s*C?", paths.get(c) or "")
                    if not m:
                        continue
                    attrs.append({"col": c, "attr_kind": "temperature",
                                  "attr_value": m.group(1) + "°C"})
                    have.add((c, "temperature"))
                    n += 1
            if attrs:
                b["column_attrs"] = attrs
    return n


def dedupe_tables(plan):'''
assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""    enforce_subrows(plan, tables)""",
              """    enforce_subrows(plan, tables)
    enrich_header_temperature(plan, tables, a.category)""")
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

items = json.load(io.open(ITEMS, encoding="utf-8"))
changed = []
for cat in ("夏比冲击", "低温冲击"):
    e = items.get(cat)
    if not e:
        continue
    have = set(e.get("items") or [])
    for name in ("冲击吸收能量(KU2)", "冲击吸收功(AK)"):
        if name not in have:
            e.setdefault("items", []).append(name)
            changed.append(cat + ":" + name)
json.dump(items, io.open(ITEMS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("patched", changed)
