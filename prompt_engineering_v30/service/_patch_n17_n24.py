# -*- coding: utf-8 -*-
"""N17/N17b/N18/N22/N24/N25 fixes in B1."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

FN = '''def bending_hint(hp, ncols):
    paths = ["/".join(str(x) for x in (hp[i] if i < len(hp) else [])) for i in range(ncols)]
    grade_col = next((i for i, p in enumerate(paths) if any(k in p for k in ("牌号", "钢号", "型号"))), None)
    bend_col = next((i for i, p in enumerate(paths) if any(k in p for k in ("弯曲", "180°", "角度"))), None)
    if grade_col is None or bend_col is None or grade_col == bend_col:
        return None
    leaf = (hp[bend_col][-1] if bend_col < len(hp) and hp[bend_col] else "")
    return {"grade_col": grade_col, "bend_col": bend_col, "name": str(leaf)}


def enforce_bending(plan, tables):
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        h = (tmap.get(t.get("table_id")) or {}).get("bending_hint")
        if not h:
            continue
        for b in t.get("blocks") or []:
            b["row_axis"] = {"role": "grade", "col": int(h["grade_col"]), "field": "材料牌号"}
            b["record_columns"] = [int(h["bend_col"])]
            b["item_groups"] = [{"name": h["name"] or "弯曲", "cols": [int(h["bend_col"])]}]
            b["column_attrs"] = [a for a in (b.get("column_attrs") or [])
                                 if int(a.get("col", -1)) != int(h["bend_col"])]
            conds = b.get("condition_columns") or []
            for cd in conds:
                cd["name"] = cd.get("name") or "条件"
            b["condition_columns"] = conds
            n += 1
    return n


def filter_category_columns(plan, tables, category):
    """N17/N17b: temperature scope + required column keywords (rules-driven)."""
    cr = category_rules(category)
    scope = cr.get("temperature_scope") or {}
    req = tuple(cr.get("required_column_keywords") or [])
    if not scope and not req:
        return 0
    tmap = {t.get("table_id"): t for t in (tables or [])}
    dropped_tables = []
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        paths = {int(c.get("col")): (c.get("header_path") or "") for c in (meta.get("columns_meta") or [])}
        drop = set()
        for c, p in paths.items():
            my = re.search(r"(-?\\d+(?:\\.\\d+)?)\\s*[°℃]", p)
            room = ("室温" in p or "常温" in p)
            temp = float(my.group(1)) if my else (25.0 if room else None)
            if temp is None:
                continue
            if scope.get("min") is not None and temp < float(scope["min"]):
                drop.add(c)
            if scope.get("max") is not None and temp > float(scope["max"]):
                drop.add(c)
        keep = False
        for b in t.get("blocks") or []:
            items = []
            for it in b.get("item_groups") or []:
                cols = [c for c in (it.get("cols") or []) if int(c) not in drop]
                if cols:
                    it["cols"] = cols
                    items.append(it)
            b["item_groups"] = items
            b["record_columns"] = [c for c in (b.get("record_columns") or []) if int(c) not in drop]
            b["column_attrs"] = [a for a in (b.get("column_attrs") or [])
                                 if int(a.get("col", -1)) not in drop]
            for it in items:
                for c in it.get("cols") or []:
                    label = paths.get(int(c), "") + " " + str(it.get("name") or "")
                    if not req or any(k in label for k in req):
                        keep = True
            if b.get("record_columns") and not req:
                keep = True
            if drop:
                n += 1
        if req and not keep:
            dropped_tables.append(t.get("table_id"))
    if dropped_tables:
        plan["tables"] = [t for t in (plan or {}).get("tables") or []
                          if t.get("table_id") not in set(dropped_tables)]
        n += len(dropped_tables)
    return n


def state_column_conditions(plan, tables):
    """N22: 状态/供应状态列 -> condition（区分不同热处理状态表）."""
    tmap = {t.get("table_id"): t for t in (tables or [])}
    n = 0
    for t in (plan or {}).get("tables") or []:
        meta = tmap.get(t.get("table_id")) or {}
        scols = [int(c.get("col")) for c in (meta.get("columns_meta") or [])
                 if any(k in (c.get("leaf") or "") for k in ("状态", "供应状态", "热处理状态"))]
        if not scols:
            continue
        for b in t.get("blocks") or []:
            conds = b.get("condition_columns") or []
            have = {int(c.get("col", -1)) for c in conds}
            for c in scols:
                if c not in have:
                    conds.append({"col": c, "name": "试样状态"})
            b["condition_columns"] = conds
            n += 1
    return n


def dedupe_tables(plan):'''

assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)

s = s.replace('''                    "long_table_hint": long_table_hint(grid, hn, nrows, ncols, hp),''',
              '''                    "long_table_hint": long_table_hint(grid, hn, nrows, ncols, hp),
                    "bending_hint": bending_hint(hp, ncols),''')

s = s.replace("""    enforce_long_table(plan, tables)""",
              """    enforce_long_table(plan, tables)
    enforce_bending(plan, tables)
    filter_category_columns(plan, tables, a.category)
    state_column_conditions(plan, tables)""")

# N24: clean item names before normalization
s = s.replace('''def normalize_plan(plan, category):
    vocab = load_vocab(category)''','''def clean_item_name(name):
    s0 = str(name or "").strip()
    s0 = re.sub(r",\\s*(MPa|%)?$", "", s0).strip()
    s0 = re.sub(r"\\s*(MPa|%)\\s*$", "", s0).strip()
    s0 = s0.replace("(0.2%偏移量)", "(Rp0.2)")
    return s0


def normalize_plan(plan, category):
    vocab = load_vocab(category)''')
s = s.replace('''                orig = it.get("name")
                new = normalize_name(orig, vocab)''','''                orig = it.get("name")
                new = normalize_name(clean_item_name(orig), vocab)''')

io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
