# -*- coding: utf-8 -*-
"""N8/N9-part/N10/N11/N12: item-row hint, item-name guard, row_filter, grade split."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
S6 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"

s = io.open(B1, encoding="utf-8").read()

HINT = '''ITEM_WORDS = ("抗拉强度", "屈服", "伸长率", "收缩率", "弯曲", "硬度",
              "冲击", "延伸率", "断面", "持久", "蠕变")


def item_row_hint(grid, hn, nrows, ncols, hp):
    """First column holds item labels (强度/伸长率/…), other columns are conditions."""
    if ncols < 2 or ncols > 8:
        return None
    vals = [grid.get((r, 0), "").strip() for r in range(hn, nrows)]
    vals = [v for v in vals if v]
    if len(vals) < 2:
        return None
    hits = sum(1 for v in vals if any(w in v for w in ITEM_WORDS))
    if hits < 2:
        return None
    levels = {}
    for i in range(1, ncols):
        p = hp[i] if i < len(hp) else []
        levels[str(i)] = str(p[-1]) if p else ""
    return {"row_axis_col": 0, "record_columns": list(range(1, ncols)),
            "column_levels": levels}


def drop_generic_items(plan):
    """Axis is item but model named the item after the column (标准要求/数值/含量)."""
    generic = ("标准要求", "数值", "含量", "value", "项目")
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            ax = b.get("row_axis") or {}
            if ax.get("role") != "item":
                continue
            items = b.get("item_groups") or []
            if items and all((it.get("name") or "") in generic for it in items):
                b["item_groups"] = []
                n += 1
    return n


def dedupe_tables(plan):'''

assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", HINT, 1)
s = s.replace('''                    "subrow_hint": subrow_hint(grid, hn, nrows, ncols),''',
              '''                    "subrow_hint": subrow_hint(grid, hn, nrows, ncols),
                    "item_row_hint": item_row_hint(grid, hn, nrows, ncols, hp),''')
s = s.replace("""    fix_axis_conditions(plan)
    normalize_structure_fields(plan)""",
              """    fix_axis_conditions(plan)
    drop_generic_items(plan)
    normalize_structure_fields(plan)""")
s = s.replace("""        fix_axis_conditions(plan)
        normalize_structure_fields(plan)""",
              """        fix_axis_conditions(plan)
        drop_generic_items(plan)
        normalize_structure_fields(plan)""")
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

# S6: row_filter + note rows + grade split
s6 = io.open(S6, encoding="utf-8").read()
OLD = '''    for r in range(r0, r1 + 1):
        base = {}'''
NEW = '''    filters = block.get("row_filter") or []
    if isinstance(filters, str):
        filters = [filters]
    filters = [str(f) for f in filters if f] + ["^按.*比例", "^(注|说明|备注|合计|小计)"]
    for r in range(r0, r1 + 1):
        _label = " ".join(cell(rows, r, c) for c in range(0, min(2, len(rows[r]))))
        if any(re.search(f, _label) for f in filters):
            continue
        base = {}'''
assert OLD in s6
s6 = s6.replace(OLD, NEW, 1)

# grade split: "Z2CND17-12 成品和熔炼分析" -> grade + 分析类型
OLD = '''        rec["_table"] = table_id
        rec["_row"] = r
        rec["_col"] = int(col)'''
NEW = '''        _g = str(rec.get("材料牌号") or "")
        if " " in _g:
            _head, _tail = _g.split(" ", 1)
            if any(k in _tail for k in ("分析", "状态", "退火", "固溶", "淬火", "回火", "正火")):
                rec["材料牌号"] = _head
                rec.setdefault("分析类型" if "分析" in _tail else "试样状态", _tail.strip())
        rec["_table"] = table_id
        rec["_row"] = r
        rec["_col"] = int(col)'''
assert OLD in s6
s6 = s6.replace(OLD, NEW, 1)
io.open(S6, "w", encoding="utf-8", newline="\n").write(s6)
print("patched")
